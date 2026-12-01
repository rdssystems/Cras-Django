from django.contrib import messages
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from usuarios.views import somente_administrador

from .forms import UnidadeForm
from .middleware import CHAVE_DA_SESSAO
from .models import Unidade


@somente_administrador
def lista(request):
    unidades = Unidade.objects.annotate(contas=Count('usuarios', filter=Q(usuarios__is_active=True)))
    return render(request, 'unidades/lista.html', {'unidades': unidades.order_by('nome')})


@somente_administrador
def criar(request):
    return _formulario(request, Unidade(), 'Nova unidade', 'Unidade {} cadastrada.')


@somente_administrador
def editar(request, pk):
    unidade = get_object_or_404(Unidade, pk=pk)
    return _formulario(request, unidade, f'Editar {unidade}', 'Unidade {} atualizada.')


def _formulario(request, unidade, titulo, sucesso):
    form = UnidadeForm(request.POST or None, instance=unidade)
    if form.is_valid():
        form.save()
        messages.success(request, sucesso.format(unidade))
        return redirect('unidades:lista')
    return render(request, 'unidades/form.html', {'form': form, 'titulo': titulo})


@somente_administrador
@require_POST
def trocar(request):
    """O administrador do sistema escolhe em qual unidade vai trabalhar."""
    escolhida = request.POST.get('unidade', '')
    unidade = get_object_or_404(Unidade, pk=escolhida if escolhida.isdigit() else None, ativa=True)
    request.session[CHAVE_DA_SESSAO] = unidade.pk
    messages.success(request, f'Agora você está em {unidade}.', extra_tags='toast')
    return redirect('inicio')
