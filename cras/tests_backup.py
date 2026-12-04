import os
import sqlite3
import tempfile
from datetime import datetime, timedelta
from io import StringIO
from pathlib import Path
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.urls import reverse

from unidades.testing import unidade_de_teste
from usuarios.models import Usuario

from . import backup


def criar_banco(caminho, linhas=3):
    c = sqlite3.connect(caminho)
    c.execute('CREATE TABLE pessoa (id INTEGER PRIMARY KEY, nome TEXT)')
    c.executemany('INSERT INTO pessoa (nome) VALUES (?)', [(f'Pessoa {n}',) for n in range(linhas)])
    c.commit()
    c.close()


def nome(quando):
    return f'db-{quando:%Y%m%d-%H%M%S}.sqlite3'


class PastaTemporaria(TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)

    def criar_copias(self, quandos):
        for quando in quandos:
            (self.pasta / nome(quando)).write_bytes(b'x')


class GerarCopiaTests(PastaTemporaria):
    def test_copia_tem_os_mesmos_dados_e_nao_deixa_arquivo_temporario(self):
        origem = self.pasta / 'origem.sqlite3'
        criar_banco(origem, linhas=5)
        destino = backup.gerar_copia(origem, self.pasta / 'copias', agora=datetime(2026, 12, 4, 2, 0, 0))
        self.assertEqual(destino.name, 'db-20261204-020000.sqlite3')
        c = sqlite3.connect(destino)
        self.assertEqual(c.execute('SELECT count(*) FROM pessoa').fetchone()[0], 5)
        self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
        c.close()
        self.assertEqual([p.name for p in (self.pasta / 'copias').iterdir()], [destino.name])
        if os.name == 'posix':
            self.assertEqual(destino.stat().st_mode & 0o777, 0o600)

    def test_banco_que_nao_e_sqlite_nao_deixa_copia_nenhuma(self):
        origem = self.pasta / 'lixo.sqlite3'
        origem.write_bytes(b'isto nao e um banco de dados' * 50)
        with self.assertRaises(RuntimeError):
            backup.gerar_copia(origem, self.pasta / 'copias')
        self.assertEqual(list((self.pasta / 'copias').iterdir()), [])

    def test_banco_vazio_e_recusado(self):
        origem = self.pasta / 'vazio.sqlite3'
        sqlite3.connect(origem).close()
        with self.assertRaisesMessage(RuntimeError, 'não passou na conferência'):
            backup.gerar_copia(origem, self.pasta / 'copias')


class RodizioTests(PastaTemporaria):
    def test_mantem_14_dias_e_a_mais_nova_de_cada_uma_das_8_ultimas_semanas(self):
        fim = datetime(2026, 12, 4, 2, 0, 0)
        self.criar_copias(fim - timedelta(days=n) for n in range(100))
        apagadas = backup.fazer_rodizio(self.pasta)
        restantes = {quando for quando, _ in backup.listar_copias(self.pasta)}
        diarias = {fim - timedelta(days=n) for n in range(14)}
        self.assertTrue(diarias <= restantes)
        semanas = {q.isocalendar()[:2] for q in restantes if q not in diarias}
        self.assertLessEqual(len(semanas), 8)
        self.assertEqual(len(restantes) + apagadas, 100)
        # a mais velha que sobrou tem de ser a mais nova da sua semana (domingo, no caso: a semana ISO termina nele)
        mais_velha = min(restantes)
        self.assertGreaterEqual(mais_velha, fim - timedelta(days=100))
        self.assertLess(len(restantes), 40)

    def test_pouca_coisa_nao_apaga_nada(self):
        fim = datetime(2026, 12, 4, 2, 0, 0)
        self.criar_copias(fim - timedelta(days=n) for n in range(10))
        self.assertEqual(backup.fazer_rodizio(self.pasta), 0)

    def test_duas_copias_no_mesmo_dia_ficam_so_com_a_mais_nova(self):
        manha, tarde = datetime(2026, 12, 4, 2, 0, 0), datetime(2026, 12, 4, 15, 30, 0)
        self.criar_copias([manha, tarde])
        # com limites bem curtos o rodízio fica só com uma por dia
        backup.fazer_rodizio(self.pasta, diarias=1, semanais=1)
        self.assertEqual([q for q, _ in backup.listar_copias(self.pasta)], [tarde])

    def test_nunca_mexe_em_arquivo_que_nao_e_copia_do_rodizio(self):
        (self.pasta / 'backup-antes-de-algo.sqlite3').write_bytes(b'x')
        (self.pasta / 'notas.txt').write_text('importante')
        self.criar_copias(datetime(2026, 1, 1) + timedelta(days=n) for n in range(60))
        backup.fazer_rodizio(self.pasta)
        self.assertTrue((self.pasta / 'backup-antes-de-algo.sqlite3').exists())
        self.assertTrue((self.pasta / 'notas.txt').exists())


class ComandoTests(PastaTemporaria):
    def rodar(self, origem):
        saida = StringIO()
        with mock.patch.object(backup, 'banco_de_origem', return_value=origem), \
                mock.patch.dict(os.environ, {'DJANGO_BACKUP_DIR': str(self.pasta / 'copias')}):
            call_command('backup_banco', stdout=saida)
        return saida.getvalue()

    def test_gera_a_copia_e_informa(self):
        origem = self.pasta / 'origem.sqlite3'
        criar_banco(origem)
        texto = self.rodar(origem)
        self.assertIn('Cópia criada: db-', texto)
        self.assertEqual(len(backup.listar_copias(self.pasta / 'copias')), 1)

    def test_termina_com_erro_se_o_banco_nao_existe(self):
        with self.assertRaisesMessage(CommandError, 'Banco não encontrado'):
            self.rodar(self.pasta / 'nao-existe.sqlite3')

    def test_termina_com_erro_se_a_copia_falhar(self):
        lixo = self.pasta / 'lixo.sqlite3'
        lixo.write_bytes(b'nada' * 100)
        with self.assertRaisesMessage(CommandError, 'Cópia de segurança falhou'):
            self.rodar(lixo)


class EstadoDaCopiaTests(PastaTemporaria):
    agora = datetime(2026, 12, 5, 8, 0, 0)

    def estado(self):
        with mock.patch.dict(os.environ, {'DJANGO_BACKUP_DIR': str(self.pasta)}):
            return backup.estado_da_copia(agora=self.agora)

    def test_sem_pasta_nao_ha_o_que_mostrar(self):
        with mock.patch.dict(os.environ, {'DJANGO_BACKUP_DIR': str(self.pasta / 'nao-existe')}):
            self.assertIsNone(backup.estado_da_copia())

    def test_pasta_vazia_esta_atrasada(self):
        self.assertEqual(self.estado(), {'quando': None, 'horas': None, 'atrasada': True})

    def test_copia_de_hoje_esta_em_dia(self):
        self.criar_copias([datetime(2026, 12, 5, 2, 0, 0)])
        estado = self.estado()
        self.assertEqual((estado['horas'], estado['atrasada']), (6, False))

    def test_copia_com_mais_de_36_horas_esta_atrasada(self):
        self.criar_copias([datetime(2026, 12, 3, 19, 0, 0)])  # 37 h antes
        self.assertTrue(self.estado()['atrasada'])
        self.criar_copias([datetime(2026, 12, 3, 21, 0, 0)])  # 35 h: já está em dia
        self.assertFalse(self.estado()['atrasada'])


class AvisoNoPainelTests(PastaTemporaria):
    def painel(self, usuario, **ambiente):
        self.client.force_login(usuario)
        with mock.patch.dict(os.environ, {'DJANGO_BACKUP_DIR': str(self.pasta), **ambiente}):
            return self.client.get(reverse('inicio'))

    def setUp(self):
        super().setUp()
        self.unidade = unidade_de_teste()
        self.admin = Usuario.objects.create_superuser('chefe', password='x')
        self.servidor = Usuario.objects.create_user('tec', password='x', unidade=self.unidade, cargo='PSICOLOGO')

    def test_administrador_ve_a_ultima_copia(self):
        self.criar_copias([backup.timezone.localtime().replace(tzinfo=None) - timedelta(hours=3)])
        resp = self.painel(self.admin)
        self.assertContains(resp, 'Cópia de segurança:')
        self.assertNotContains(resp, 'atualizacao erro')

    def test_copia_atrasada_aparece_como_alerta(self):
        self.criar_copias([backup.timezone.localtime().replace(tzinfo=None) - timedelta(hours=50)])
        self.assertContains(self.painel(self.admin), 'atualizacao erro')

    def test_nenhuma_copia_ainda(self):
        self.assertContains(self.painel(self.admin), 'Nenhuma cópia de segurança feita ainda')

    def test_servidor_comum_nao_ve_nada_disso(self):
        self.assertNotContains(self.painel(self.servidor), 'Cópia de segurança')

    def test_ambiente_sem_pasta_de_copias_nao_mostra_aviso(self):
        resp = self.painel(self.admin, DJANGO_BACKUP_DIR=str(self.pasta / 'nao-existe'))
        self.assertNotContains(resp, 'cópia de segurança')
        self.assertNotContains(resp, 'Cópia de segurança')
