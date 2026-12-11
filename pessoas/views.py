from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Max, Q
from django.http import HttpResponseNotAllowed, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET

from .historico import historico_da_pessoa
from .models import Pessoa
from .servicos import cpf_limpo, somente_digitos


@login_required
@require_GET
def buscar(request):
    """Nome de quem já foi atendido na unidade com esse CPF (usado pela triagem, visitas e entrevistas)."""
    cpf = cpf_limpo(request.GET.get('cpf', ''))
    pessoa = Pessoa.objects.da_unidade(request.unidade).filter(cpf=cpf).first() if cpf else None
    resposta = JsonResponse({'encontrado': bool(pessoa), 'nome': pessoa.nome if pessoa else ''})
    resposta['Cache-Control'] = 'no-store'
    return resposta


POR_PAGINA = 25


@login_required
def lista(request):
    """Os atendidos da unidade, com busca por nome ou CPF."""
    busca = request.GET.get('q', '').strip()
    pessoas = Pessoa.objects.da_unidade(request.unidade).annotate(
        idas=Count('atendimento', distinct=True),
        atendimentos=Count('registroatendimento', distinct=True),
        ultima_ida=Max('atendimento__data'),
    )
    if busca:
        filtro = Q(nome__icontains=busca)
        digitos = somente_digitos(busca)
        if digitos:
            filtro |= Q(cpf__contains=digitos)
        pessoas = pessoas.filter(filtro)
    page = Paginator(pessoas.order_by('nome', 'id'), POR_PAGINA)
    parametros = request.GET.copy()
    parametros.pop('page', None)
    return render(request, 'pessoas/lista.html', {
        'page': page.get_page(request.GET.get('page')), 'busca': busca, 'consulta': parametros.urlencode(),
    })


@login_required
def detalhe(request, pk):
    """Tudo o que a pessoa já recebeu na unidade, do mais recente para o mais antigo."""
    pessoa = get_object_or_404(Pessoa.objects.da_unidade(request.unidade), pk=pk)
    if request.method != 'GET':
        return HttpResponseNotAllowed(['GET'])
    historico = historico_da_pessoa(pessoa)
    return render(request, 'pessoas/detalhe.html', {'pessoa': pessoa, **historico})
