from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.dispatch import receiver

from .limite import bloqueado_ate, limpar_falhas, registrar_falha


@receiver(user_login_failed)
def contar_senha_errada(sender, credentials, request=None, **kwargs):
    usuario = credentials.get('username')
    # Já bloqueado: a tentativa não conta de novo, senão quem insiste empurraria o desbloqueio para sempre.
    if usuario and not bloqueado_ate(usuario):
        registrar_falha(usuario, request)


@receiver(user_logged_in)
def entrou_com_sucesso(sender, user, request=None, **kwargs):
    limpar_falhas(user.get_username())
