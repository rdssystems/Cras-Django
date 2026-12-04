from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from .models import Pessoa
from .servicos import cpf_limpo


@login_required
@require_GET
def buscar(request):
    """Nome de quem já foi atendido na unidade com esse CPF (usado pela triagem, visitas e entrevistas)."""
    cpf = cpf_limpo(request.GET.get('cpf', ''))
    pessoa = Pessoa.objects.da_unidade(request.unidade).filter(cpf=cpf).first() if cpf else None
    resposta = JsonResponse({'encontrado': bool(pessoa), 'nome': pessoa.nome if pessoa else ''})
    resposta['Cache-Control'] = 'no-store'
    return resposta
