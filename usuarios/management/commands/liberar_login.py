"""Libera o login de quem foi bloqueado por excesso de tentativas de senha.

    python manage.py liberar_login <usuario>      # um usuário
    python manage.py liberar_login --todos        # todos

Na VPS: docker exec cras-app python manage.py liberar_login <usuario>
"""
from django.core.management.base import BaseCommand, CommandError

from usuarios.limite import limpar_falhas
from usuarios.models import FalhaDeLogin


class Command(BaseCommand):
    help = 'Apaga as tentativas de login que falharam e libera o usuário.'

    def add_arguments(self, parser):
        parser.add_argument('usuario', nargs='?', help='Nome de usuário a liberar.')
        parser.add_argument('--todos', action='store_true', help='Libera todos.')

    def handle(self, *args, **opcoes):
        if opcoes['todos']:
            apagadas = FalhaDeLogin.objects.all().delete()[0]
        elif opcoes['usuario']:
            apagadas = limpar_falhas(opcoes['usuario'])
        else:
            raise CommandError('Informe o usuário ou use --todos.')
        self.stdout.write(self.style.SUCCESS(f'{apagadas} tentativa(s) apagada(s); o login está liberado.'))
