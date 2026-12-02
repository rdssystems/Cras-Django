"""Atualização automática de partes da página (ver cras/static/cras/js/atualizar.js).

A página guarda a `versao` do que está mostrando e a unidade; a cada poucos segundos o script pergunta
ao servidor se algo mudou. Sem mudança, a resposta é minúscula e o HTML nem é montado.
"""
from hashlib import md5

from django.http import JsonResponse


def versao_de(*partes):
    """Resumo curto do que a parte da página mostra: muda quando o conteúdo muda."""
    return md5(repr(partes).encode()).hexdigest()[:16]


def resposta_atualizavel(request, versao, montar_html):
    """JSON para o atualizar.js. `montar_html` só é chamado se a página estiver desatualizada."""
    # Administrador que trocou de unidade em outra aba: esta página mostra a unidade antiga.
    if request.GET.get('unidade') != str(request.unidade.pk):
        resposta = {'recarregar': True}
    else:
        resposta = {'versao': versao}
        if request.GET.get('versao') != versao:
            resposta['html'] = montar_html()
    retorno = JsonResponse(resposta)
    retorno['Cache-Control'] = 'no-store'
    return retorno
