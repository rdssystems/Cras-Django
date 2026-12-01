from .models import Unidade


def unidades(request):
    """Opções do seletor de unidade, que só o administrador do sistema tem."""
    usuario = getattr(request, 'user', None)
    if not usuario or not usuario.is_superuser:
        return {}
    return {'unidades_ativas': Unidade.objects.filter(ativa=True)}
