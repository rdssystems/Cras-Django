from django.core.management.base import CommandError

from .models import Unidade


def unidade_do_comando(nome):
    """A unidade informada em --unidade; sem nome, vale a única cadastrada (se for uma só)."""
    nomes = ', '.join(Unidade.objects.values_list('nome', flat=True)) or 'nenhuma'
    if nome:
        unidade = Unidade.objects.filter(nome__iexact=nome.strip()).first()
        if unidade:
            return unidade
        raise CommandError(f'Unidade "{nome}" não encontrada. Cadastradas: {nomes}.')
    if Unidade.objects.count() == 1:
        return Unidade.objects.get()
    raise CommandError(f'Informe a unidade com --unidade "Nome". Cadastradas: {nomes}.')
