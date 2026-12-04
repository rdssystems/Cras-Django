"""Limite de tentativas de senha.

Cinco senhas erradas em 15 minutos para o mesmo usuário (maiúsculas e minúsculas contam como o mesmo) bloqueiam o
login dele por 15 minutos a partir da primeira que sai da janela. Vale também para usuário que não existe, para não
revelar quais contas existem. Enquanto bloqueado, nem a senha certa entra, e novas tentativas não estendem o bloqueio.

O bloqueio é por usuário, e não por endereço: pelo Tailscale Funnel o servidor não tem um endereço confiável de quem
acessa (ver CLAUDE.md, seção 7.2). O endereço é guardado só para consulta.
"""
import ipaddress
import math
from datetime import timedelta

from django.utils import timezone

from .models import FalhaDeLogin

LIMITE = 5
JANELA = timedelta(minutes=15)
GUARDAR_POR = timedelta(days=1)


def normalizar(usuario):
    return (usuario or '').strip().lower()[:150]


def falhas_recentes(usuario):
    desde = timezone.now() - JANELA
    return list(
        FalhaDeLogin.objects.filter(usuario=normalizar(usuario), quando__gte=desde)
        .order_by('quando').values_list('quando', flat=True)
    )


def bloqueado_ate(usuario):
    """Quando o login volta a funcionar, ou None se não está bloqueado."""
    falhas = falhas_recentes(usuario)
    if len(falhas) < LIMITE:
        return None
    return falhas[len(falhas) - LIMITE] + JANELA


def minutos_restantes(ate):
    return max(1, math.ceil((ate - timezone.now()).total_seconds() / 60))


def endereco_do_pedido(request):
    """Só para consulta: o primeiro endereço de X-Forwarded-For (se houver) ou o da conexão."""
    if request is None:
        return None
    bruto = request.META.get('HTTP_X_FORWARDED_FOR', '').split(',')[0].strip() or request.META.get('REMOTE_ADDR', '')
    try:
        return str(ipaddress.ip_address(bruto))
    except ValueError:
        return None


def registrar_falha(usuario, request=None):
    FalhaDeLogin.objects.create(usuario=normalizar(usuario), ip=endereco_do_pedido(request))
    FalhaDeLogin.objects.filter(quando__lt=timezone.now() - GUARDAR_POR).delete()


def limpar_falhas(usuario):
    return FalhaDeLogin.objects.filter(usuario=normalizar(usuario)).delete()[0]
