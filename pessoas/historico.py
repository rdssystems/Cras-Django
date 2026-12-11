"""Junta tudo o que uma pessoa já recebeu na unidade: atendimentos, triagens e as fichas."""
from datetime import date

from django.urls import reverse

from atendimentos.models import RegistroAtendimento
from certidoes.models import Certidao
from dmae.models import IsencaoDmae
from dsf.models import Dsf
from propao.models import RequerimentoProPao
from triagem.models import Atendimento

CONTAGENS = (
    ('atendimentos', 'Atendimentos'), ('dsf', 'DSF'), ('certidoes', 'Certidões'),
    ('dmae', 'Isenção DMAE'), ('propao', 'PRÓ-PÃO'), ('cadunico', 'Cad-único'),
)


def _situacao(ficha):
    if ficha.resultado:
        return ficha.get_resultado_display()
    return 'PENDENTE' if ficha.pendente else ''


def historico_da_pessoa(pessoa):
    """{'eventos': [...mais recente primeiro], 'totais': [(rótulo, n)], 'idas': n, 'primeira_ida': data}."""
    unidade = pessoa.unidade
    eventos = []

    registros = list(RegistroAtendimento.objects.da_unidade(unidade).filter(pessoa=pessoa))
    cadunico = 0
    for r in registros:
        cad = [f for f in (r.formularios_preenchidos or []) if f.startswith('Cad-único')]
        cadunico += len(cad)
        detalhes = [r.get_tipo_atendimento_display()]
        if r.motivos:
            detalhes.append('Motivos: ' + ', '.join(r.motivos))
        if cad:
            detalhes.append('Formulários: ' + ', '.join(cad))
        if r.responsavel_nome:
            detalhes.append('Atendido por ' + r.responsavel_nome)
        eventos.append({
            'data': r.data, 'tipo': 'Atendimento', 'icone': 'support_agent', 'detalhes': detalhes,
            'observacoes': r.observacoes, 'situacao': '',
            'url': f"{reverse('atendimentos:lista')}?data={r.data:%Y-%m-%d}",
        })

    # Triagens que não geraram registro de atendimento (orientação na triagem, quem foi embora, quem ainda aguarda).
    com_registro = {r.atendimento_origem_id for r in registros if r.atendimento_origem_id}
    triagens = list(Atendimento.objects.da_unidade(unidade).filter(pessoa=pessoa))
    for t in triagens:
        if t.pk in com_registro:
            continue
        eventos.append({
            'data': t.data, 'tipo': 'Triagem', 'icone': 'confirmation_number',
            'detalhes': [t.get_status_display().capitalize()], 'observacoes': '', 'situacao': '',
            'url': f"{reverse('triagem:controle')}?data={t.data:%Y-%m-%d}",
        })

    dsfs = list(Dsf.objects.da_unidade(unidade).filter(pessoa=pessoa))
    for d in dsfs:
        eventos.append({
            'data': d.data, 'tipo': 'DSF', 'icone': 'task', 'detalhes': [d.get_beneficio_solicitado_display()],
            'observacoes': '', 'situacao': _situacao(d),
            'url': reverse('dsf:editar', args=[d.pk]) if d.pendente else reverse('dsf:lista'),
        })
    certidoes = list(Certidao.objects.da_unidade(unidade).filter(pessoa=pessoa))
    for c in certidoes:
        eventos.append({
            'data': c.data_solicitacao, 'tipo': 'Certidão', 'icone': 'contract',
            'detalhes': [c.tipos or 'Certidão', f'Registrado(a): {c.de_quem}'],
            'observacoes': '',
            'situacao': f'ENTREGUE EM {c.data_entrega:%d/%m/%Y}' if c.data_entrega else 'AGUARDANDO ENTREGA',
            'url': reverse('certidoes:editar', args=[c.pk]),
        })
    dmaes = list(IsencaoDmae.objects.da_unidade(unidade).filter(pessoa=pessoa))
    for d in dmaes:
        eventos.append({
            'data': d.data, 'tipo': 'Isenção DMAE', 'icone': 'water_drop', 'detalhes': [d.get_solicitacao_display()],
            'observacoes': '', 'situacao': _situacao(d),
            'url': reverse('dmae:editar', args=[d.pk]) if d.pendente else reverse('dmae:lista'),
        })
    propaos = list(RequerimentoProPao.objects.da_unidade(unidade).filter(pessoa=pessoa))
    for p in propaos:
        eventos.append({
            'data': p.data, 'tipo': 'PRÓ-PÃO', 'icone': 'bakery_dining', 'detalhes': [p.get_solicitacao_display()],
            'observacoes': '', 'situacao': _situacao(p),
            'url': reverse('propao:editar', args=[p.pk]) if p.pendente else reverse('propao:lista'),
        })

    eventos.sort(key=lambda e: e['data'] or date.min, reverse=True)
    contagens = {
        'atendimentos': len(registros), 'dsf': len(dsfs), 'certidoes': len(certidoes),
        'dmae': len(dmaes), 'propao': len(propaos), 'cadunico': cadunico,
    }
    datas = [t.data for t in triagens if t.data]
    return {
        'eventos': eventos,
        'totais': [(rotulo, contagens[chave]) for chave, rotulo in CONTAGENS],
        'idas': len(triagens),
        'primeira_ida': min(datas) if datas else None,
    }
