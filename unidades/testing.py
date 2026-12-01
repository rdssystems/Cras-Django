"""Apoio aos testes: quase tudo no sistema precisa de uma unidade."""
from .models import Unidade


def unidade_de_teste(nome='CRAS Teste'):
    return Unidade.objects.get_or_create(nome=nome)[0]
