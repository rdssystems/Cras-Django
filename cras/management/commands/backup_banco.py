"""Faz a cópia de segurança do banco e o rodízio das antigas (14 diárias e 8 semanais).

    python manage.py backup_banco

Na VPS roda todo dia às 2h pelo temporizador `cras-backup` (ver deploy/). Termina com erro se a cópia falhar.
"""
from django.core.management.base import BaseCommand, CommandError

from cras import backup


class Command(BaseCommand):
    help = 'Copia o banco SQLite para a pasta de cópias, confere a cópia e apaga as que saíram do rodízio.'

    def add_arguments(self, parser):
        parser.add_argument('--diarias', type=int, default=backup.DIARIAS, help='Dias com cópia que ficam.')
        parser.add_argument('--semanais', type=int, default=backup.SEMANAIS, help='Semanas com cópia que ficam.')

    def handle(self, *args, **opcoes):
        origem, pasta = backup.banco_de_origem(), backup.pasta_das_copias()
        if not origem.is_file():
            raise CommandError(f'Banco não encontrado: {origem}')
        try:
            copia = backup.gerar_copia(origem, pasta)
        except (RuntimeError, OSError) as erro:
            raise CommandError(f'Cópia de segurança falhou: {erro}') from erro
        apagadas = backup.fazer_rodizio(pasta, opcoes['diarias'], opcoes['semanais'])
        total = len(backup.listar_copias(pasta))
        self.stdout.write(self.style.SUCCESS(
            f'Cópia criada: {copia.name} ({copia.stat().st_size / 1024:.0f} KB). '
            f'{total} cópia(s) guardada(s); {apagadas} apagada(s) pelo rodízio.'
        ))
