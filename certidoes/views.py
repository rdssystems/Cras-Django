from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .forms import CertidaoForm
from .models import Certidao


@login_required
def lista(request):
    certidoes = Certidao.objects.da_unidade(request.unidade).select_related('servidor')
    pendentes = certidoes.filter(data_entrega__isnull=True).count()
    return render(request, 'certidoes/lista.html', {'certidoes': certidoes, 'pendentes': pendentes})


@login_required
def criar(request):
    if request.method == 'POST':
        form = CertidaoForm(request.POST)
        if form.is_valid():
            certidao = form.save(commit=False)
            certidao.unidade = request.unidade
            certidao.servidor = request.user
            certidao.atendimento_origem = getattr(request, 'atendimento_modal', None)
            if certidao.atendimento_origem:
                certidao.pessoa = certidao.atendimento_origem.pessoa
            certidao.ficha_preenchida = True
            certidao.save()
            if getattr(request, "atendimento_modal", None):
                return render(request, "triagem/_ficha_salva.html")
            messages.success(request, 'Certidão registrada.')
            return redirect('certidoes:lista')
    else:
        form = CertidaoForm(initial={
            'data_solicitacao': timezone.localdate(), 'cidade': request.unidade.cidade,
            'quem_solicitou': request.atendimento_modal.nome if getattr(request, 'atendimento_modal', None) else '',
        })
    modal = getattr(request, 'atendimento_modal', None)
    return render(request, 'certidoes/form.html', {'form': form, 'atendimento_modal': modal, 'base_template': 'triagem/_base_modal.html' if modal else 'base.html', 'titulo': 'Nova Certidão'})


@login_required
def editar(request, pk):
    certidao = get_object_or_404(Certidao.objects.da_unidade(request.unidade), pk=pk)
    if request.method == 'POST':
        form = CertidaoForm(request.POST, instance=certidao)
        if form.is_valid():
            form.save()
            messages.success(request, 'Certidão atualizada.')
            return redirect('certidoes:lista')
    else:
        form = CertidaoForm(instance=certidao)
    return render(request, 'certidoes/form.html', {
        'form': form, 'titulo': 'Editar Certidão',
        'acompanhamento': True,  # recebimento e entrega só existem depois da solicitação
    })
