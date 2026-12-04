from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend

from .limite import bloqueado_ate


class ModelBackendComLimite(ModelBackend):
    """Igual ao padrão do Django, mas não confere a senha de quem está bloqueado por excesso de tentativas."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None:
            username = kwargs.get(get_user_model().USERNAME_FIELD)
        if username and bloqueado_ate(username):
            return None
        return super().authenticate(request, username=username, password=password, **kwargs)
