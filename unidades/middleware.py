"""Define em qual unidade cada pedido está trabalhando (`request.unidade`).

- Servidor: a unidade da própria conta. Sem unidade ativa, não usa o sistema.
- Administrador do sistema: a unidade escolhida na barra superior.
"""
from django.contrib import messages
from django.shortcuts import redirect, render

from .models import Unidade

CHAVE_DA_SESSAO = 'unidade_id'
# Campo que o base.html coloca nos formulários com a unidade em que a página foi aberta.
CAMPO_DA_PAGINA = 'unidade_da_pagina'
# Sem nenhuma unidade ativa, o administrador só alcança as telas que permitem cadastrar uma.
LIVRES_DO_ADMINISTRADOR = {'unidades', 'usuarios', 'admin'}


def unidade_atual(request):
    usuario = request.user
    if not usuario.is_authenticated:
        return None
    if not usuario.is_superuser:
        unidade = usuario.unidade
        return unidade if unidade and unidade.ativa else None
    ativas = Unidade.objects.filter(ativa=True)
    escolhida = request.session.get(CHAVE_DA_SESSAO)
    return (
        (ativas.filter(pk=escolhida).first() if escolhida else None)
        or ativas.filter(pk=usuario.unidade_id).first()
        or ativas.first()
    )


class UnidadeMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.unidade = unidade_atual(request)
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        if not request.user.is_authenticated or request.resolver_match.view_name in ('login', 'logout'):
            return None
        if request.unidade is None:
            if not request.user.is_superuser:
                return render(request, 'unidades/sem_unidade.html', status=403)
            if request.resolver_match.namespace in LIVRES_DO_ADMINISTRADOR:
                return None
            messages.info(request, 'Cadastre uma unidade ativa para começar.')
            return redirect('unidades:criar')
        # O administrador pode trocar de unidade em outra aba: um formulário aberto antes
        # não pode ser gravado na unidade errada.
        pagina = request.POST.get(CAMPO_DA_PAGINA) if request.method == 'POST' else None
        if pagina and pagina != str(request.unidade.pk):
            messages.error(
                request,
                f'Nada foi salvo: a unidade mudou para {request.unidade} depois que a página foi aberta.',
            )
            return redirect('inicio')
        return None
