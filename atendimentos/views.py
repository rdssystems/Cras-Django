from datetime import date

from django.contrib import messages
from django.contrib.admin.models import DELETION, LogEntry
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from usuarios.views import somente_administrador

from .forms import MotivoForm
from .models import MotivoDoAtendimento, RegistroAtendimento

POR_PAGINA = 25
POR_PAGINA_ADMINISTRADOR = 50


@login_required
def lista(request):
    """Um dia por vez, 25 por página. Só o administrador do sistema vê todas as datas, 50 por página."""
    administrador = request.user.is_superuser
    todas = administrador and request.GET.get('todas') == '1'
    dia = timezone.localdate()
    if request.GET.get('data') and not todas:
        try:
            dia = date.fromisoformat(request.GET['data'])
        except ValueError:
            messages.error(request, 'Data inválida.')
    registros = RegistroAtendimento.objects.da_unidade(request.unidade).select_related('responsavel')
    if not todas:
        registros = registros.filter(data=dia)
    page = Paginator(registros, POR_PAGINA_ADMINISTRADOR if administrador else POR_PAGINA)
    parametros = request.GET.copy()
    parametros.pop('page', None)
    return render(request, 'atendimentos/lista.html', {
        'page': page.get_page(request.GET.get('page')), 'dia': dia, 'todas': todas,
        'pode_ver_todas': administrador, 'consulta': parametros.urlencode(),
        'volta': request.get_full_path(),
    })


@somente_administrador
@require_POST
def excluir(request, pk):
    """Apaga um registro de atendimento da unidade em uso. Só o administrador do sistema.

    A triagem da pessoa continua como estava (Controle diário e TAP não mudam); o /admin/ guarda quem apagou.
    """
    registro = get_object_or_404(RegistroAtendimento.objects.da_unidade(request.unidade), pk=pk)
    descricao = f'{registro.nome} em {registro.data:%d/%m/%Y}'
    LogEntry.objects.log_actions(
        request.user.pk, [registro], DELETION, change_message=f'Atendimento excluído em {request.unidade}.',
    )
    registro.delete()
    messages.success(request, f'Atendimento de {descricao} excluído.', extra_tags='toast')
    volta = request.POST.get('volta', '')
    if volta and url_has_allowed_host_and_scheme(volta, allowed_hosts={request.get_host()}):
        return redirect(volta)
    return redirect('atendimentos:lista')


@somente_administrador
def motivos(request):
    """Lista de motivos da unidade em uso: o administrador do sistema cria e remove."""
    form = MotivoForm(request.POST or None, unidade=request.unidade)
    if form.is_valid():
        MotivoDoAtendimento.objects.create(unidade=request.unidade, nome=form.cleaned_data['nome'])
        messages.success(request, f'Motivo {form.cleaned_data["nome"]} adicionado.', extra_tags='toast')
        return redirect('atendimentos:motivos')
    lista_de_motivos = MotivoDoAtendimento.objects.da_unidade(request.unidade)
    return render(request, 'atendimentos/motivos.html', {'form': form, 'motivos': lista_de_motivos})


@somente_administrador
@require_POST
def motivo_remover(request, pk):
    motivo = get_object_or_404(MotivoDoAtendimento.objects.da_unidade(request.unidade), pk=pk)
    motivo.delete()  # os atendimentos guardam o texto do motivo: o histórico não muda
    messages.success(request, f'Motivo {motivo.nome} removido.', extra_tags='toast')
    return redirect('atendimentos:motivos')
