from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone

from atendimentos.models import RegistroAtendimento
from cras.atualizacao import resposta_atualizavel, versao_de

from .forms import AtendimentoForm
from .models import STATUS_FILA, Atendimento, TipoFila, listas_de_chamada, pode_atender


@login_required
def registrar(request):
    if request.method == 'POST':
        form = AtendimentoForm(request.POST)
        if form.is_valid():
            atendimento = form.save(commit=False)
            atendimento.unidade = request.unidade
            atendimento.servidor_triagem = request.user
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
        # No "Atender", o tipo já vem marcado conforme a fila de onde a pessoa foi chamada.
        tipo_padrao = (RegistroAtendimento.Tipo.PSICOSSOCIAL if lista['chave'] == 'psicossocial'
                       else RegistroAtendimento.Tipo.ADMINISTRATIVO)
        for item in lista['itens']:
            item.pode = pode_atender(request.user, item.status)
            item.tipo_padrao = tipo_padrao
        lista['sem_permissao'] = bool(lista['itens']) and not any(i.pode for i in lista['itens'])
    versao = versao_de(request.user.pk, [[(i.pk, i.status) for i in lista['itens']] for lista in listas])
    return {
        'listas': listas, 'versao': versao,
        'tipos_atendimento': RegistroAtendimento.Tipo.choices,
        'motivos': RegistroAtendimento.MOTIVOS,
    }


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


@login_required
def atender(request, pk):
    if request.method != 'POST':
        return redirect('triagem:filas')
    da_unidade = Atendimento.objects.da_unidade(request.unidade)
    atendimento = get_object_or_404(da_unidade.select_related('servidor1'), pk=pk)

    if atendimento.status not in STATUS_FILA:
        quem = f' por {atendimento.servidor1}' if atendimento.servidor1_id else ''
        messages.warning(request, f'{atendimento.nome} já foi atendido(a){quem}.')
        return redirect('triagem:filas')

    if not pode_atender(request.user, atendimento.status):
        messages.error(request, 'Seu cargo não pode atender esta fila.')
        return redirect('triagem:filas')

    tipo = request.POST.get('tipo_atendimento', '')
    if tipo not in RegistroAtendimento.Tipo.values:
        tipo = RegistroAtendimento.Tipo.ADMINISTRATIVO

    agora = timezone.localtime()
    with transaction.atomic():
        # UPDATE condicional: só um servidor consegue tirar a pessoa da fila.
        # Duplo clique, F5 ou dois servidores ao mesmo tempo -> o segundo atualiza 0 linhas.
        tirou_da_fila = da_unidade.filter(pk=pk, status=atendimento.status).update(
            status=Atendimento.Status.ATENDIDO,
            hora_atendimento=agora.time(),
            servidor1=request.user,
        )
        if not tirou_da_fila:
            messages.warning(request, f'{atendimento.nome} acabou de ser atendido(a) por outro servidor.')
            return redirect('triagem:filas')

        RegistroAtendimento.objects.create(
            unidade=atendimento.unidade,
            data=agora.date(),
            nome=atendimento.nome,
            cpf=atendimento.cpf,
            hora_entrada=atendimento.hora_entrada,
            hora_atendimento=agora.time(),
            tipo_atendimento=tipo,
            motivo=RegistroAtendimento.juntar_motivos(request.POST.getlist('motivo')),
            responsavel=request.user,
            observacoes=request.POST.get('observacoes', ''),
            atendimento_origem=atendimento,
        )

    messages.success(request, f'{atendimento.nome} atendido(a) por {request.user}.')
    return redirect('triagem:filas')


def _dia_do_controle(request):
    try:
        return date.fromisoformat(request.GET['data'])
    except (KeyError, ValueError):
        return timezone.localdate()


def _contexto_do_controle(request, dia):
    atendimentos = list(
        Atendimento.objects.da_unidade(request.unidade).filter(data=dia)
        .select_related('servidor_triagem', 'servidor1', 'servidor2')
    )
    contexto = {
        'atendimentos': atendimentos,
        'dia': dia,
        'total': len(atendimentos),
        'atendidos': sum(1 for a in atendimentos if a.status == Atendimento.Status.ATENDIDO),
        'aguardando': sum(1 for a in atendimentos if a.status in STATUS_FILA),
    }
    contexto['versao'] = versao_de(
        [(a.pk, a.status, a.hora_atendimento, a.servidor1_id, a.servidor2_id) for a in atendimentos]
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
