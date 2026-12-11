from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone
from django.http import Http404, HttpResponseForbidden
from django.views.decorators.clickjacking import xframe_options_sameorigin

from atendimentos.models import RegistroAtendimento, motivos_da_unidade
from cras.atualizacao import resposta_atualizavel, versao_de
from pessoas.servicos import cpf_limpo, pessoa_do_cpf
from dsf.models import Dsf, pode_preencher_dsf
from certidoes.models import Certidao
from dmae.models import IsencaoDmae
from propao.models import RequerimentoProPao

FORMULARIOS = (
    ('dsf', 'DSF'), ('certidoes', 'Certidões'), ('dmae', 'Isenção DMAE'),
    ('propao', 'Pró-Pão'), ('cad_atualizacao', 'Cad-único (Atualização)'),
    ('cad_novo', 'Cad-único (Novo Cadastro)'),
)

MODELOS_DE_FORMULARIOS = {'dsf': Dsf, 'certidoes': Certidao, 'dmae': IsencaoDmae, 'propao': RequerimentoProPao}


def formularios_salvos(atendimento):
    return {chave for chave, modelo in MODELOS_DE_FORMULARIOS.items()
            if modelo.objects.filter(unidade=atendimento.unidade, atendimento_origem=atendimento).exists()}

from .forms import AtendimentoForm, CpfTriagemForm
from .models import (
    STATUS_FILA, STATUS_PSICOSSOCIAL, Atendimento, TipoFila, listas_de_chamada, pode_atender, pode_liberar,
)


@login_required
def registrar(request):
    if request.method == 'POST':
        form = AtendimentoForm(request.POST)
        if form.is_valid():
            atendimento = form.save(commit=False)
            atendimento.unidade = request.unidade
            atendimento.servidor_triagem = request.user
            atendimento.pessoa = pessoa_do_cpf(request.unidade, atendimento.cpf, atendimento.nome)
            atendimento.save()
            if atendimento.status in STATUS_FILA:
                fila = TipoFila(form.cleaned_data['tipo_fila']).label.lower()
                prioridade = f' ({atendimento.etiqueta})' if atendimento.etiqueta else ''
                messages.success(
                    request,
                    f'Senha Nº {atendimento.numero}: {atendimento.nome} entrou na fila de {fila}{prioridade}.',
                    extra_tags='toast',
                )
            else:
                messages.success(
                    request,
                    f'{atendimento.nome} registrado(a) como resolvido(a) na triagem.',
                    extra_tags='toast',
                )
            return redirect('triagem:registrar')
    else:
        form = AtendimentoForm()
    return render(request, 'triagem/registrar.html', {'form': form})


def _contexto_das_filas(request, hoje):
    listas = listas_de_chamada(request.unidade, hoje)
    for lista in listas:
        for item in lista['itens']:
            item.pode = pode_atender(request.user, item.status)
            item.minha = item.atendente_id == request.user.pk
            item.precisa_cpf = not cpf_limpo(item.cpf)
            item.pode_informar_cpf = (item.precisa_cpf and item.pode and
                                       (not item.em_atendimento or item.minha or request.user.is_superuser))
        lista['sem_permissao'] = bool(lista['itens']) and not any(i.pode for i in lista['itens'])
    itens = [item for lista in listas for item in lista['itens']]
    # Quem está em atendimento mostra "há X min": a tela se renova a cada minuto enquanto houver alguém.
    minuto = timezone.localtime().strftime('%H%M') if any(i.em_atendimento for i in itens) else ''
    versao = versao_de(
        request.user.pk, minuto, [[(i.pk, i.status, i.atendente_id, i.precisa_cpf) for i in lista['itens']] for lista in listas],
    )
    return {'listas': listas, 'versao': versao, 'pode_liberar': pode_liberar(request.user)}


@login_required
def filas(request):
    hoje = timezone.localdate()
    return render(request, 'triagem/filas.html', {**_contexto_das_filas(request, hoje), 'hoje': hoje})


@login_required
def filas_atualizar(request):
    """Respondida a cada poucos segundos pela tela Filas (cras/static/cras/js/atualizar.js)."""
    contexto = _contexto_das_filas(request, timezone.localdate())
    return resposta_atualizavel(
        request, contexto['versao'], lambda: render_to_string('triagem/_filas.html', contexto, request=request),
    )


def _atendimento_da_unidade(request, pk):
    return get_object_or_404(
        Atendimento.objects.da_unidade(request.unidade).select_related('servidor1', 'atendente'), pk=pk,
    )


def _ja_atendido(request, atendimento):
    quem = f' por {atendimento.servidor1}' if atendimento.servidor1_id else ''
    messages.warning(request, f'{atendimento.nome} já foi atendido(a){quem}.')
    return redirect('triagem:filas')


def _vincular_cpf_do_atendimento(atendimento):
    """Vincula um atendimento ainda sem pessoa quando já há CPF válido, dentro da transação da ação."""
    atendimento.refresh_from_db(fields=['cpf', 'pessoa'])
    if not atendimento.pessoa_id:
        pessoa = pessoa_do_cpf(atendimento.unidade, atendimento.cpf, atendimento.nome)
        if pessoa:
            Atendimento.objects.da_unidade(atendimento.unidade).filter(pk=atendimento.pk, pessoa__isnull=True).update(
                pessoa=pessoa,
            )
            atendimento.refresh_from_db(fields=['pessoa'])


@login_required
def atender(request, pk):
    """Clicar em *Atender* reserva a pessoa e abre a página do atendimento."""
    if request.method != 'POST':
        return redirect('triagem:filas')
    da_unidade = Atendimento.objects.da_unidade(request.unidade)
    atendimento = _atendimento_da_unidade(request, pk)

    if atendimento.status not in STATUS_FILA:
        return _ja_atendido(request, atendimento)
    if not pode_atender(request.user, atendimento.status):
        messages.error(request, 'Seu cargo não pode atender esta fila.')
        return redirect('triagem:filas')
    if not cpf_limpo(atendimento.cpf):
        return redirect('triagem:completar_cpf', pk=pk)
    if atendimento.atendente_id == request.user.pk:
        return redirect('triagem:atendimento', pk=pk)  # já era seu: continuar

    # UPDATE condicional: só um servidor consegue reservar. Dois cliques ao mesmo tempo -> o segundo atualiza 0 linhas.
    with transaction.atomic():
        reservou = da_unidade.filter(pk=pk, status=atendimento.status, atendente__isnull=True).update(
            atendente=request.user, iniciado_em=timezone.now(),
        )
        if reservou:
            _vincular_cpf_do_atendimento(atendimento)
    if reservou:
        return redirect('triagem:atendimento', pk=pk)

    atual = _atendimento_da_unidade(request, pk)
    if atual.status not in STATUS_FILA:
        return _ja_atendido(request, atual)
    if atual.atendente_id == request.user.pk:
        return redirect('triagem:atendimento', pk=pk)
    messages.warning(request, f'{atual.atendente or "Outro servidor"} já está atendendo {atual.nome}.')
    return redirect('triagem:filas')


@login_required
def atendimento(request, pk):
    """Página do atendimento: dados da pessoa, tipo, motivos e observações. Só de quem reservou (e do administrador)."""
    atendimento = _atendimento_da_unidade(request, pk)
    if atendimento.status not in STATUS_FILA:
        return _ja_atendido(request, atendimento)
    if not atendimento.em_atendimento:
        messages.warning(request, f'Clique em Atender para começar o atendimento de {atendimento.nome}.')
        return redirect('triagem:filas')
    if atendimento.atendente_id != request.user.pk and not request.user.is_superuser:
        messages.warning(request, f'{atendimento.atendente} está atendendo {atendimento.nome}.')
        return redirect('triagem:filas')
    if not cpf_limpo(atendimento.cpf):
        return redirect('triagem:completar_cpf', pk=pk)
    psicossocial = atendimento.status in STATUS_PSICOSSOCIAL
    salvos = formularios_salvos(atendimento)
    return render(request, 'triagem/atendimento.html', {
        'atendimento': atendimento,
        'tipos_atendimento': [(tipo.value, tipo.label) for tipo in RegistroAtendimento.TIPOS_OFERECIDOS],
        'tipo_padrao': RegistroAtendimento.Tipo.PSICOSSOCIAL if psicossocial else RegistroAtendimento.Tipo.ADMINISTRATIVO,
        'fila': TipoFila.PSICOSSOCIAL.label if psicossocial else TipoFila.ADMINISTRATIVO.label,
        'motivos': motivos_da_unidade(request.unidade),
        'hoje_consulta': timezone.localdate(),
        'formularios': [(chave, rotulo, chave in salvos) for chave, rotulo in FORMULARIOS
                        if chave != 'dsf' or pode_preencher_dsf(request.user)],
    })


@login_required
@xframe_options_sameorigin
def formulario_atendimento(request, pk, tipo):
    atendimento = _atendimento_da_unidade(request, pk)
    if atendimento.status not in STATUS_FILA or not atendimento.em_atendimento or (
        atendimento.atendente_id != request.user.pk and not request.user.is_superuser
    ):
        return HttpResponseForbidden('Este atendimento não está com você.')
    if not cpf_limpo(atendimento.cpf):
        return HttpResponseForbidden('Informe o CPF na triagem antes de abrir o formulário.')
    if tipo not in dict(FORMULARIOS):
        raise Http404
    if tipo == 'dsf' and not pode_preencher_dsf(request.user):
        return HttpResponseForbidden('Você não pode preencher o DSF.')
    if tipo in ('cad_atualizacao', 'cad_novo'):
        return render(request, 'triagem/consulta_modal.html', {
            'atendimento': atendimento, 'hoje_consulta': timezone.localdate(),
            'titulo_consulta': dict(FORMULARIOS)[tipo], 'tipo_consulta': tipo,
        })
    from dsf import views as dsf_views
    from certidoes import views as certidoes_views
    from dmae import views as dmae_views
    from propao import views as propao_views
    request.atendimento_modal = atendimento
    return {'dsf': dsf_views.criar, 'certidoes': certidoes_views.criar,
            'dmae': dmae_views.criar, 'propao': propao_views.criar}[tipo](request)


@login_required
def completar_cpf(request, pk):
    """Completa a triagem antiga sem CPF antes de permitir o atendimento."""
    with transaction.atomic():
        atendimento = get_object_or_404(Atendimento.objects.da_unidade(request.unidade).select_for_update(), pk=pk)
        if not pode_atender(request.user, atendimento.status) or (
            atendimento.em_atendimento and atendimento.atendente_id != request.user.pk and not request.user.is_superuser
        ):
            return HttpResponseForbidden('Você não pode alterar esta triagem.')
        destino = 'triagem:atendimento' if atendimento.em_atendimento else 'triagem:filas'
        kwargs = {'pk': pk} if atendimento.em_atendimento else {}
        if cpf_limpo(atendimento.cpf):
            return redirect(destino, **kwargs)
        form = CpfTriagemForm(request.POST if request.method == 'POST' else None)
        if request.method == 'POST' and form.is_valid():
            atendimento.cpf = form.cleaned_data['cpf']
            atendimento.pessoa = pessoa_do_cpf(request.unidade, atendimento.cpf, atendimento.nome)
            atendimento.save(update_fields=['cpf', 'pessoa'])
            messages.success(request, 'CPF registrado na triagem.')
            return redirect(destino, **kwargs)
    return render(request, 'triagem/completar_cpf.html', {'atendimento': atendimento, 'form': form})


@login_required
def concluir(request, pk):
    """Grava o atendimento (tipo, motivos, observações) e tira a pessoa da fila."""
    if request.method != 'POST':
        return redirect('triagem:filas')
    da_unidade = Atendimento.objects.da_unidade(request.unidade)
    atendimento = _atendimento_da_unidade(request, pk)

    if atendimento.status not in STATUS_FILA:
        return _ja_atendido(request, atendimento)
    if not pode_atender(request.user, atendimento.status):
        messages.error(request, 'Seu cargo não pode atender esta fila.')
        return redirect('triagem:filas')
    if not cpf_limpo(atendimento.cpf):
        return redirect('triagem:completar_cpf', pk=pk)

    tipos_oferecidos = {tipo.value for tipo in RegistroAtendimento.TIPOS_OFERECIDOS}
    tipo = request.POST.get('tipo_atendimento', '')
    if tipo not in tipos_oferecidos:
        tipo = RegistroAtendimento.Tipo.ADMINISTRATIVO

    agora = timezone.localtime()
    com_o_servidor = da_unidade.filter(pk=pk, status=atendimento.status)
    if not request.user.is_superuser:
        com_o_servidor = com_o_servidor.filter(atendente=request.user)  # só quem reservou conclui
    with transaction.atomic():
        # UPDATE condicional: duplo clique, F5 ou reserva perdida -> atualiza 0 linhas e nada é gravado.
        concluiu = com_o_servidor.update(
            status=Atendimento.Status.ATENDIDO,
            hora_atendimento=agora.time(),
            servidor1=request.user,
        )
        if not concluiu:
            messages.warning(request, f'O atendimento de {atendimento.nome} não está mais com você.')
            return redirect('triagem:filas')

        _vincular_cpf_do_atendimento(atendimento)
        salvos = formularios_salvos(atendimento)
        RegistroAtendimento.objects.create(
            unidade=atendimento.unidade,
            data=agora.date(),
            nome=atendimento.nome,
            cpf=atendimento.cpf,
            hora_entrada=atendimento.hora_entrada,
            hora_atendimento=agora.time(),
            pessoa=atendimento.pessoa,
            tipo_atendimento=tipo,
            motivo=RegistroAtendimento.juntar_motivos(
                request.POST.getlist('motivo'), motivos_da_unidade(request.unidade),
            ),
            responsavel=request.user,
            observacoes=request.POST.get('observacoes', ''),
            formularios_preenchidos=[rotulo for chave, rotulo in FORMULARIOS
                                      if chave in salvos or (
                                          chave in ('cad_atualizacao', 'cad_novo') and
                                          chave in request.POST.getlist('formularios_preenchidos'))],
            atendimento_origem=atendimento,
        )

    messages.success(request, f'{atendimento.nome} atendido(a) por {request.user}.')
    return redirect('triagem:filas')


@login_required
def devolver(request, pk):
    """Devolve a pessoa à fila (com a mesma prioridade). Quem atende, o Coordenador e o administrador."""
    if request.method != 'POST':
        return redirect('triagem:filas')
    atendimento = _atendimento_da_unidade(request, pk)
    if atendimento.status not in STATUS_FILA:
        return _ja_atendido(request, atendimento)
    minha = atendimento.atendente_id == request.user.pk
    if not (minha or pode_liberar(request.user)):
        messages.error(request, 'Só quem está atendendo, o Coordenador ou o administrador podem devolver à fila.')
        return redirect('triagem:filas')
    Atendimento.objects.da_unidade(request.unidade).filter(pk=pk, status=atendimento.status).update(
        atendente=None, iniciado_em=None,
    )
    if minha or not atendimento.atendente_id:
        messages.success(request, f'{atendimento.nome} voltou para a fila.', extra_tags='toast')
    else:
        messages.success(request, f'{atendimento.nome} foi liberado(a): estava com {atendimento.atendente}.', extra_tags='toast')
    return redirect('triagem:filas')


def _dia_do_controle(request):
    try:
        return date.fromisoformat(request.GET['data'])
    except (KeyError, ValueError):
        return timezone.localdate()


def _contexto_do_controle(request, dia):
    atendimentos = list(
        Atendimento.objects.da_unidade(request.unidade).filter(data=dia)
        .select_related('servidor_triagem', 'servidor1', 'servidor2', 'atendente')
    )
    contexto = {
        'atendimentos': atendimentos,
        'dia': dia,
        'total': len(atendimentos),
        'atendidos': sum(1 for a in atendimentos if a.status == Atendimento.Status.ATENDIDO),
        'aguardando': sum(1 for a in atendimentos if a.status in STATUS_FILA),
    }
    contexto['versao'] = versao_de(
        [(a.pk, a.status, a.hora_atendimento, a.servidor1_id, a.servidor2_id, a.atendente_id) for a in atendimentos]
    )
    return contexto


@login_required
def controle(request):
    dia = _dia_do_controle(request)
    # Só o dia de hoje muda sozinho; datas passadas ficam como estão.
    return render(request, 'triagem/controle.html', {
        **_contexto_do_controle(request, dia), 'atualiza': dia == timezone.localdate(),
    })


@login_required
def controle_atualizar(request):
    contexto = _contexto_do_controle(request, _dia_do_controle(request))
    return resposta_atualizavel(
        request, contexto['versao'], lambda: render_to_string('triagem/_controle.html', contexto, request=request),
    )
