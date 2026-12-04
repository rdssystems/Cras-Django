from datetime import timedelta
from io import StringIO

from django.contrib.auth import authenticate
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from unidades.testing import unidade_de_teste

from . import limite
from .models import FalhaDeLogin, Usuario

SENHA = 'Senha-Forte-2026'


class LimiteDeTentativasTests(TestCase):
    def setUp(self):
        self.rita = Usuario.objects.create_user('rita', password=SENHA, unidade=unidade_de_teste(), cargo='PSICOLOGO')
        self.bia = Usuario.objects.create_user('bia', password=SENHA, unidade=unidade_de_teste(), cargo='PSICOLOGO')
        self.url = reverse('login')

    def entrar(self, usuario='rita', senha='errada', **extra):
        return self.client.post(self.url, {'username': usuario, 'password': senha}, **extra)

    def errar(self, vezes, usuario='rita'):
        for _ in range(vezes):
            self.entrar(usuario)

    def test_quatro_erros_ainda_deixam_entrar_com_a_senha_certa(self):
        self.errar(4)
        resp = self.entrar(senha=SENHA)
        self.assertRedirects(resp, reverse('inicio'), fetch_redirect_response=False)

    def test_depois_do_quinto_erro_nem_a_senha_certa_entra(self):
        self.errar(5)
        resp = self.entrar(senha=SENHA)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Muitas tentativas. Aguarde 15 minuto(s) para tentar de novo.')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_tela_comum_de_senha_errada_continua_dizendo_usuario_ou_senha_invalidos(self):
        resp = self.entrar()
        self.assertContains(resp, 'Usuário ou senha inválidos')
        self.assertNotContains(resp, 'Muitas tentativas')

    def test_entrar_com_sucesso_zera_a_contagem(self):
        self.errar(4)
        self.entrar(senha=SENHA)
        self.client.logout()
        self.assertFalse(FalhaDeLogin.objects.filter(usuario='rita').exists())
        self.errar(4)
        self.assertRedirects(self.entrar(senha=SENHA), reverse('inicio'), fetch_redirect_response=False)

    def test_o_bloqueio_e_so_do_usuario_que_errou(self):
        self.errar(5)
        self.assertRedirects(self.entrar('bia', SENHA), reverse('inicio'), fetch_redirect_response=False)

    def test_maiuscula_e_minuscula_contam_como_o_mesmo_usuario(self):
        for nome in ('rita', 'RITA', 'Rita', 'rita ', 'rItA'):
            self.entrar(nome)
        self.assertEqual(FalhaDeLogin.objects.filter(usuario='rita').count(), 5)
        self.assertIsNotNone(limite.bloqueado_ate('RITA'))

    def test_usuario_que_nao_existe_tambem_e_bloqueado_sem_revelar_nada(self):
        self.errar(5, usuario='fantasma')
        resp = self.entrar('fantasma', 'qualquer')
        self.assertContains(resp, 'Muitas tentativas')  # a mesma resposta que um usuário de verdade teria

    def test_tentar_durante_o_bloqueio_nao_estende_o_bloqueio(self):
        self.errar(5)
        ate = limite.bloqueado_ate('rita')
        self.errar(10)
        self.assertEqual(FalhaDeLogin.objects.filter(usuario='rita').count(), 5)
        self.assertEqual(limite.bloqueado_ate('rita'), ate)

    def test_passada_a_janela_o_login_volta(self):
        self.errar(5)
        FalhaDeLogin.objects.update(quando=timezone.now() - timedelta(minutes=16))
        self.assertIsNone(limite.bloqueado_ate('rita'))
        self.assertRedirects(self.entrar(senha=SENHA), reverse('inicio'), fetch_redirect_response=False)

    def test_o_desbloqueio_chega_quando_a_primeira_falha_sai_da_janela(self):
        agora = timezone.now()
        for atraso in (14, 10, 8, 5, 1):
            FalhaDeLogin.objects.create(usuario='rita', quando=agora - timedelta(minutes=atraso))
        # o mais antigo (14 min atrás) sai da janela daqui a ~1 minuto: aí restam 4 e o login volta
        faltam = (limite.bloqueado_ate('rita') - agora).total_seconds() / 60
        self.assertAlmostEqual(faltam, 1, delta=0.1)
        self.assertEqual(limite.minutos_restantes(limite.bloqueado_ate('rita')), 1)

    def test_o_backend_recusa_quem_esta_bloqueado(self):
        self.errar(5)
        self.assertIsNone(authenticate(username='rita', password=SENHA))
        self.assertEqual(authenticate(username='bia', password=SENHA), self.bia)

    def test_o_login_do_admin_do_django_tambem_respeita_o_bloqueio(self):
        admin = Usuario.objects.create_superuser('chefe', password=SENHA)
        for _ in range(5):
            self.client.post('/admin/login/', {'username': 'chefe', 'password': 'errada', 'next': '/admin/'})
        resp = self.client.post('/admin/login/', {'username': 'chefe', 'password': SENHA, 'next': '/admin/'})
        self.assertEqual(resp.status_code, 200)  # voltou para o formulário em vez de entrar
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertTrue(admin.is_active)

    def test_guarda_o_endereco_so_para_consulta(self):
        self.entrar(HTTP_X_FORWARDED_FOR='203.0.113.7, 10.0.0.1')
        self.assertEqual(FalhaDeLogin.objects.get().ip, '203.0.113.7')

    def test_endereco_invalido_nao_derruba_o_login(self):
        self.entrar(HTTP_X_FORWARDED_FOR='isto-nao-e-um-ip')
        self.assertIsNone(FalhaDeLogin.objects.get().ip)

    def test_falhas_com_mais_de_um_dia_sao_apagadas(self):
        FalhaDeLogin.objects.create(usuario='antigo', quando=timezone.now() - timedelta(days=2))
        self.entrar()
        self.assertFalse(FalhaDeLogin.objects.filter(usuario='antigo').exists())


class LiberarLoginTests(TestCase):
    def setUp(self):
        Usuario.objects.create_user('rita', password=SENHA, unidade=unidade_de_teste(), cargo='PSICOLOGO')
        for _ in range(5):
            self.client.post(reverse('login'), {'username': 'rita', 'password': 'errada'})

    def liberar(self, *args):
        saida = StringIO()
        call_command('liberar_login', *args, stdout=saida)
        return saida.getvalue()

    def test_libera_um_usuario(self):
        self.assertIn('5 tentativa(s) apagada(s)', self.liberar('RITA'))
        resp = self.client.post(reverse('login'), {'username': 'rita', 'password': SENHA})
        self.assertRedirects(resp, reverse('inicio'), fetch_redirect_response=False)

    def test_libera_todos(self):
        self.liberar('--todos')
        self.assertFalse(FalhaDeLogin.objects.exists())

    def test_exige_usuario_ou_todos(self):
        with self.assertRaises(CommandError):
            self.liberar()
