from datetime import date

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase
from django.urls import reverse

from triagem.models import Atendimento
from usuarios.models import Usuario

from .models import Unidade
from .testing import unidade_de_teste

SENHA = 'Senha-Forte-2026'


class AcessoTests(TestCase):
    def setUp(self):
        self.unidade = unidade_de_teste('CRAS Alfa')

    def entrar(self, **campos):
        usuario = Usuario.objects.create_user('tec', password='x', cargo='TECNICO_ADMINISTRATIVO', **campos)
        self.client.force_login(usuario)
        return usuario

    def test_servidor_ve_o_nome_da_unidade_na_barra(self):
        self.entrar(unidade=self.unidade)
        resp = self.client.get(reverse('inicio'))
        self.assertContains(resp, 'class="topbar-unidade"')
        self.assertContains(resp, 'CRAS Alfa')
        self.assertNotContains(resp, 'name="unidade"')

    def test_conta_sem_unidade_nao_usa_o_sistema_mas_consegue_sair(self):
        self.entrar()
        resp = self.client.get(reverse('inicio'))
        self.assertContains(resp, 'não está vinculada a uma unidade ativa', status_code=403)
        self.assertEqual(self.client.get(reverse('triagem:filas')).status_code, 403)
        self.assertRedirects(self.client.post(reverse('logout')), reverse('login'))

    def test_unidade_desativada_bloqueia_as_contas_dela(self):
        self.entrar(unidade=self.unidade)
        Unidade.objects.update(ativa=False)
        self.assertEqual(self.client.get(reverse('inicio')).status_code, 403)

    def test_admin_do_django_e_so_do_administrador_do_sistema(self):
        self.entrar(unidade=self.unidade, is_staff=True)
        self.assertEqual(self.client.get('/admin/', follow=True).redirect_chain[-1][0], '/admin/login/?next=/admin/')
        self.client.force_login(Usuario.objects.create_superuser('chefe', password='x'))
        self.assertEqual(self.client.get('/admin/').status_code, 200)

    def test_servidor_nao_troca_de_unidade_nem_gerencia_unidades(self):
        outra = unidade_de_teste('CRAS Beta')
        self.entrar(unidade=self.unidade)
        for url in (reverse('unidades:lista'), reverse('unidades:criar'), reverse('unidades:editar', args=[outra.pk])):
            self.assertRedirects(self.client.get(url), reverse('inicio'))
        self.client.post(reverse('unidades:trocar'), {'unidade': outra.pk})
        self.assertEqual(self.client.get(reverse('inicio')).wsgi_request.unidade, self.unidade)


class AdministradorTests(TestCase):
    def setUp(self):
        self.admin = Usuario.objects.create_superuser('chefe', password='x')
        self.client.force_login(self.admin)

    def unidade_na_tela(self):
        return self.client.get(reverse('inicio')).wsgi_request.unidade

    def test_primeiro_acesso_leva_ao_cadastro_de_unidade(self):
        self.assertRedirects(self.client.get(reverse('inicio')), reverse('unidades:criar'))
        resp = self.client.post(reverse('unidades:criar'), {'nome': '  CRAS   Alfa ', 'cidade': 'X', 'ativa': 'on'})
        self.assertRedirects(resp, reverse('unidades:lista'))
        self.assertEqual(self.unidade_na_tela().nome, 'CRAS Alfa')

    def test_troca_de_unidade_pela_barra(self):
        unidade_de_teste('CRAS Alfa')
        beta = unidade_de_teste('CRAS Beta')
        self.assertEqual(self.unidade_na_tela().nome, 'CRAS Alfa')  # sem escolha: a primeira
        self.assertContains(self.client.get(reverse('inicio')), 'id="trocar-unidade"')
        self.assertRedirects(self.client.post(reverse('unidades:trocar'), {'unidade': beta.pk}), reverse('inicio'))
        self.assertEqual(self.unidade_na_tela(), beta)

    def test_nao_troca_para_unidade_desativada_ou_invalida(self):
        unidade_de_teste('CRAS Alfa')
        beta = Unidade.objects.create(nome='CRAS Beta', ativa=False)
        for valor in (beta.pk, 'abc', 999):
            self.assertEqual(self.client.post(reverse('unidades:trocar'), {'unidade': valor}).status_code, 404)
        self.assertEqual(self.client.get(reverse('unidades:trocar')).status_code, 405)

    def test_formulario_aberto_em_outra_unidade_nao_e_salvo(self):
        alfa = unidade_de_teste('CRAS Alfa')
        beta = unidade_de_teste('CRAS Beta')
        self.client.post(reverse('unidades:trocar'), {'unidade': beta.pk})  # trocou em outra aba
        envio = {'nome': 'Maria', 'tipo_fila': 'ADMINISTRATIVO', 'cpf': '52998224725'}
        resp = self.client.post(reverse('triagem:registrar'), {**envio, 'unidade_da_pagina': alfa.pk}, follow=True)
        self.assertContains(resp, 'Nada foi salvo')
        self.assertFalse(Atendimento.objects.exists())
        self.client.post(reverse('triagem:registrar'), {**envio, 'unidade_da_pagina': beta.pk})
        self.assertEqual(Atendimento.objects.get().unidade, beta)

    def test_nome_de_unidade_nao_se_repete(self):
        unidade_de_teste('CRAS Alfa')
        resp = self.client.post(reverse('unidades:criar'), {'nome': 'cras alfa', 'ativa': 'on'})
        self.assertContains(resp, 'Já existe uma unidade com esse nome.')
        self.assertEqual(Unidade.objects.count(), 1)

    def test_lista_conta_as_contas_ativas(self):
        alfa = unidade_de_teste('CRAS Alfa')
        Usuario.objects.create_user('um', password='x', unidade=alfa)
        Usuario.objects.create_user('dois', password='x', unidade=alfa, is_active=False)
        resp = self.client.get(reverse('unidades:lista'))
        self.assertEqual(resp.context['unidades'][0].contas, 1)


class ContaComUnidadeTests(TestCase):
    def setUp(self):
        self.alfa = unidade_de_teste('CRAS Alfa')
        self.client.force_login(Usuario.objects.create_superuser('chefe', password='x'))

    def criar(self, **dados):
        padrao = {'first_name': 'Rita', 'username': 'rita', 'cargo': 'PSICOLOGO',
                  'password1': SENHA, 'password2': SENHA}
        return self.client.post(reverse('usuarios:criar'), {**padrao, **dados})

    def test_servidor_precisa_de_unidade(self):
        resp = self.criar()
        self.assertContains(resp, 'Escolha a unidade.')
        self.assertFalse(Usuario.objects.filter(username='rita').exists())

    def test_conta_criada_com_a_unidade(self):
        self.assertRedirects(self.criar(unidade=self.alfa.pk), reverse('usuarios:lista'))
        self.assertEqual(Usuario.objects.get(username='rita').unidade, self.alfa)
        self.assertContains(self.client.get(reverse('usuarios:lista')), 'CRAS Alfa')

    def test_nova_conta_ja_vem_com_a_unidade_atual(self):
        form = self.client.get(reverse('usuarios:criar')).context['form']
        self.assertEqual(form['unidade'].value(), self.alfa.pk)

    def test_administrador_nao_precisa_de_unidade(self):
        self.assertRedirects(self.criar(cargo='', is_superuser='on'), reverse('usuarios:lista'))

    def test_unidade_desativada_nao_e_oferecida(self):
        beta = Unidade.objects.create(nome='CRAS Beta', ativa=False)
        self.assertContains(self.criar(unidade=beta.pk), 'Faça uma escolha válida')


class MigracaoDosDadosTests(TransactionTestCase):
    """O que já existia antes das unidades (como o banco da VPS) vai para o CRAS Morumbi."""

    ANTES = [
        ('unidades', '0001_unidade'), ('usuarios', '0003_unidade'), ('triagem', '0005_unidade'),
        ('atendimentos', '0006_unidade'), ('certidoes', '0005_unidade'), ('dsf', '0006_unidade'),
        ('dmae', '0002_unidade'), ('propao', '0002_unidade'), ('tap', '0002_unidade'),
    ]
    # Estados logo depois da migração dos dados (a tabela do TAP digitado foi apagada mais tarde, em tap/0004).
    DEPOIS = [
        ('unidades', '0002_dados_no_cras_morumbi'), ('usuarios', '0003_unidade'),
        ('triagem', '0006_unidade_obrigatoria'), ('atendimentos', '0007_unidade_obrigatoria'),
        ('certidoes', '0006_unidade_obrigatoria'), ('dsf', '0007_unidade_obrigatoria'),
        ('dmae', '0003_unidade_obrigatoria'), ('propao', '0003_unidade_obrigatoria'),
        ('tap', '0003_unidade_obrigatoria'),
    ]
    REGISTROS = [
        ('triagem', 'Atendimento', {'nome': 'A', 'numero': 1}),
        ('atendimentos', 'RegistroAtendimento', {'nome': 'A'}),
        ('certidoes', 'Certidao', {'data_solicitacao': date(2026, 1, 5), 'quem_solicitou': 'A', 'de_quem': 'A'}),
        ('dsf', 'Dsf', {'data': date(2026, 1, 5), 'nome': 'A', 'beneficio_solicitado': 'FRALDA'}),
        ('dmae', 'IsencaoDmae', {'data': date(2026, 1, 5), 'nome': 'A', 'solicitacao': 'PRIMEIRA'}),
        ('propao', 'RequerimentoProPao', {'data': date(2026, 1, 5), 'nome': 'A', 'solicitacao': 'PRIMEIRA'}),
        ('tap', 'TapDiario', {'data': date(2026, 1, 5), 'tap_diario': 3}),
    ]

    def migrar(self, alvos=None):
        executor = MigrationExecutor(connection)
        alvos = alvos or executor.loader.graph.leaf_nodes()
        executor.migrate(alvos)
        executor.loader.build_graph()
        return executor.loader.project_state(alvos).apps

    def setUp(self):
        self.addCleanup(self.migrar)  # devolve o banco de teste à versão atual
        self.antes = self.migrar(self.ANTES)

    def test_dados_e_contas_vao_para_o_cras_morumbi(self):
        Conta = self.antes.get_model('usuarios', 'Usuario')
        Conta.objects.create(username='servidora')
        Conta.objects.create(username='chefe', is_superuser=True)
        for app, modelo, campos in self.REGISTROS:
            self.antes.get_model(app, modelo).objects.create(**campos)

        depois = self.migrar(self.DEPOIS)
        morumbi = depois.get_model('unidades', 'Unidade').objects.get()
        self.assertEqual(morumbi.nome, 'CRAS Morumbi')
        for app, modelo, _ in self.REGISTROS:
            registro = depois.get_model(app, modelo).objects.get()
            self.assertEqual(registro.unidade_id, morumbi.pk, modelo)
        contas = dict(depois.get_model('usuarios', 'Usuario').objects.values_list('username', 'unidade_id'))
        self.assertEqual(contas, {'servidora': morumbi.pk, 'chefe': None})

    def test_instalacao_nova_nao_cria_unidade(self):
        depois = self.migrar()
        self.assertFalse(depois.get_model('unidades', 'Unidade').objects.exists())
