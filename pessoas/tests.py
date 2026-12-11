import tempfile
from datetime import date, datetime, time
from io import StringIO
from pathlib import Path
from unittest import mock

import openpyxl
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from atendimentos.models import RegistroAtendimento
from dsf.models import Dsf
from triagem.models import Atendimento
from unidades.testing import unidade_de_teste
from usuarios.models import Usuario

from .models import Pessoa
from .servicos import cpf_limpo, cpf_valido, pessoa_do_cpf

S = Atendimento.Status
CPF = '52998224725'        # válido
OUTRO_CPF = '11144477735'  # válido


def servidor(nome='tec', unidade=None, cargo='TECNICO_ADMINISTRATIVO'):
    return Usuario.objects.create_user(nome, password='x', unidade=unidade or unidade_de_teste(), cargo=cargo)


class CpfTests(TestCase):
    def test_cpf_valido(self):
        for bom in (CPF, OUTRO_CPF, '00000000191', '01234567890'):
            self.assertTrue(cpf_valido(bom), bom)
        for ruim in ('', '52998224724', '11111111111', '5299822472', '529982247250', '5299822472a', '52998224 25'):
            self.assertFalse(cpf_valido(ruim), ruim)

    def test_cpf_limpo_tira_a_pontuacao_e_recupera_o_zero_perdido(self):
        self.assertEqual(cpf_limpo('529.982.247-25'), CPF)
        self.assertEqual(cpf_limpo(' 529 982 247 25 '), CPF)
        self.assertEqual(cpf_limpo('1234567890'), '01234567890')   # a planilha perdeu o zero à esquerda
        for invalido in ('', None, '123', '52998224724', '000.000.000-00', 'abc'):
            self.assertIsNone(cpf_limpo(invalido), invalido)

    def test_zero_recuperado_so_vale_se_fechar_nos_digitos(self):
        self.assertIsNone(cpf_limpo('1234567891'))  # com o zero à esquerda não fecha: continua inválido


class PessoaDoCpfTests(TestCase):
    def setUp(self):
        self.alfa = unidade_de_teste('CRAS Alfa')
        self.beta = unidade_de_teste('CRAS Beta')

    def test_cria_uma_vez_e_reaproveita_mantendo_o_primeiro_nome(self):
        primeira = pessoa_do_cpf(self.alfa, '529.982.247-25', '  Ana Exemplo ')
        segunda = pessoa_do_cpf(self.alfa, CPF, 'ANA E. SOUZA')
        self.assertEqual(primeira, segunda)
        self.assertEqual((primeira.nome, primeira.cpf), ('Ana Exemplo', CPF))
        self.assertEqual(Pessoa.objects.count(), 1)

    def test_sem_cpf_ou_cpf_invalido_nao_cria_ninguem(self):
        for cpf in ('', None, '52998224724', '11111111111'):
            self.assertIsNone(pessoa_do_cpf(self.alfa, cpf, 'Ana'))
        self.assertFalse(Pessoa.objects.exists())

    def test_cada_unidade_tem_o_seu_cadastro(self):
        a = pessoa_do_cpf(self.alfa, CPF, 'Ana')
        b = pessoa_do_cpf(self.beta, CPF, 'Ana')
        self.assertNotEqual(a, b)
        self.assertEqual((a.unidade, b.unidade), (self.alfa, self.beta))

    def test_banco_recusa_o_mesmo_cpf_duas_vezes_na_mesma_unidade(self):
        Pessoa.objects.create(unidade=self.alfa, cpf=CPF, nome='Ana')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Pessoa.objects.create(unidade=self.alfa, cpf=CPF, nome='Outra Ana')
        Pessoa.objects.create(unidade=self.alfa, cpf='', nome='Sem CPF 1')  # sem CPF pode repetir
        Pessoa.objects.create(unidade=self.alfa, cpf='', nome='Sem CPF 2')

    def test_corrida_entre_dois_servidores_cadastrando_o_mesmo_cpf(self):
        existente = Pessoa.objects.create(unidade=self.alfa, cpf=CPF, nome='Ana')
        sem_ver = mock.Mock(return_value=None)  # o 2º servidor não viu a Ana quando consultou
        with mock.patch('pessoas.servicos.Pessoa.objects.da_unidade') as da_unidade:
            da_unidade.return_value.filter.return_value.first = sem_ver
            da_unidade.return_value.get.return_value = existente
            self.assertEqual(pessoa_do_cpf(self.alfa, CPF, 'Ana'), existente)
        self.assertEqual(Pessoa.objects.count(), 1)


class BuscarPorCpfTests(TestCase):
    def setUp(self):
        self.alfa = unidade_de_teste('CRAS Alfa')
        self.beta = unidade_de_teste('CRAS Beta')
        Pessoa.objects.create(unidade=self.alfa, cpf=CPF, nome='ANA DA ALFA')
        Pessoa.objects.create(unidade=self.beta, cpf=OUTRO_CPF, nome='BIA DA BETA')
        self.client.force_login(servidor(unidade=self.alfa))
        self.url = reverse('pessoas:buscar')

    def buscar(self, cpf):
        resp = self.client.get(self.url, {'cpf': cpf})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Cache-Control'], 'no-store')
        return resp.json()

    def test_acha_pelo_cpf_com_ou_sem_pontuacao(self):
        self.assertEqual(self.buscar(CPF), {'encontrado': True, 'nome': 'ANA DA ALFA'})
        self.assertEqual(self.buscar('529.982.247-25')['nome'], 'ANA DA ALFA')

    def test_nao_acha_quem_nao_esta_na_unidade(self):
        self.assertEqual(self.buscar(OUTRO_CPF), {'encontrado': False, 'nome': ''})  # é da Beta
        self.assertEqual(self.buscar('52998224724'), {'encontrado': False, 'nome': ''})
        self.assertEqual(self.buscar(''), {'encontrado': False, 'nome': ''})

    def test_exige_login_e_so_aceita_get(self):
        self.assertEqual(self.client.post(self.url, {'cpf': CPF}).status_code, 405)
        self.client.logout()
        self.assertEqual(self.client.get(self.url, {'cpf': CPF}).status_code, 302)

    def test_administrador_busca_na_unidade_que_escolheu(self):
        admin = Usuario.objects.create_superuser('chefe', password='x')
        self.client.force_login(admin)
        self.client.post(reverse('unidades:trocar'), {'unidade': self.beta.pk})
        self.assertEqual(self.buscar(OUTRO_CPF)['nome'], 'BIA DA BETA')
        self.assertFalse(self.buscar(CPF)['encontrado'])


class TriagemComCpfTests(TestCase):
    def setUp(self):
        self.unidade = unidade_de_teste()
        self.client.force_login(servidor(unidade=self.unidade))
        self.url = reverse('triagem:registrar')

    def test_cpf_vem_antes_do_nome_e_recebe_o_foco(self):
        html = self.client.get(reverse('triagem:registrar')).content.decode()
        self.assertLess(html.index('id="id_cpf"'), html.index('id="id_nome"'))
        self.assertRegex(html, r'<input[^>]*id="id_cpf"[^>]*autofocus|<input[^>]*autofocus[^>]*id="id_cpf"')
        self.assertNotRegex(html, r'<input[^>]*id="id_nome"[^>]*autofocus')

    def registrar(self, **dados):
        return self.client.post(self.url, {'nome': 'Ana Exemplo', 'tipo_fila': 'ADMINISTRATIVO', **dados}, follow=True)

    def test_cpf_e_obrigatorio_inclusive_se_enviada_a_opcao_antiga(self):
        resp = self.registrar()
        self.assertContains(resp, 'Informe o CPF.')
        self.assertFalse(Atendimento.objects.exists())
        self.registrar(sem_cpf='on')
        self.assertFalse(Atendimento.objects.exists())

    def test_vale_tambem_para_quem_e_resolvido_na_triagem(self):
        self.registrar(resolvido_na_triagem='on')
        self.assertFalse(Atendimento.objects.exists())

    def test_cpf_invalido_continua_sendo_recusado_mesmo_com_sem_cpf_marcado(self):
        resp = self.registrar(cpf='12345678900', sem_cpf='on')
        self.assertContains(resp, 'Informe um CPF válido.')
        self.assertFalse(Atendimento.objects.exists())

    def test_cpf_informado_cadastra_o_atendido_e_vincula(self):
        self.registrar(cpf=CPF)
        atendimento = Atendimento.objects.get()
        self.assertEqual((atendimento.pessoa.cpf, atendimento.pessoa.nome, atendimento.pessoa.unidade), (CPF, 'Ana Exemplo', self.unidade))

    def test_o_mesmo_cpf_duas_vezes_e_a_mesma_pessoa(self):
        self.registrar(cpf=CPF)
        self.registrar(cpf=CPF, nome='Ana E. Souza')
        primeiro, segundo = Atendimento.objects.order_by('id')
        self.assertEqual(primeiro.pessoa, segundo.pessoa)
        self.assertEqual(Pessoa.objects.count(), 1)
        self.assertEqual(segundo.nome, 'Ana E. Souza')            # o registro guarda o nome digitado
        self.assertEqual(segundo.pessoa.nome, 'Ana Exemplo')      # o cadastro mantém o primeiro

    def test_sem_cpf_nao_cria_atendido(self):
        self.registrar(sem_cpf='on')
        self.assertFalse(Atendimento.objects.exists())
        self.assertFalse(Pessoa.objects.exists())

    def test_tela_traz_a_caixa_e_a_busca_do_nome(self):
        resp = self.client.get(self.url)
        self.assertNotContains(resp, 'Pessoa sem CPF')
        self.assertContains(resp, reverse('pessoas:buscar'))

    def test_atendimento_concluido_leva_o_atendido_para_o_registro(self):
        self.registrar(cpf=CPF)
        pessoa = Atendimento.objects.get()
        self.client.post(reverse('triagem:atender', args=[pessoa.pk]))
        self.client.post(reverse('triagem:concluir', args=[pessoa.pk]), {'tipo_atendimento': 'ATENDIMENTO ADMINISTRATIVO'})
        self.assertEqual(RegistroAtendimento.objects.get().pessoa, pessoa.pessoa)


class InformarCpfNoAtendimentoTests(TestCase):
    def setUp(self):
        self.unidade = unidade_de_teste()
        self.tec = servidor('tec', self.unidade)
        self.psi = servidor('psi', self.unidade, 'PSICOLOGO')
        self.pessoa = Atendimento.objects.create(unidade=self.unidade, nome='Maria')
        self.client.force_login(self.tec)
        Atendimento.objects.filter(pk=self.pessoa.pk).update(atendente=self.tec, iniciado_em=timezone.now())
        self.url = reverse('triagem:completar_cpf', args=[self.pessoa.pk])
        self.pagina = reverse('triagem:atendimento', args=[self.pessoa.pk])

    def test_sem_cpf_nao_abre_atendimento_nem_conclui(self):
        self.assertRedirects(self.client.get(self.pagina), self.url)
        self.assertRedirects(self.client.post(reverse('triagem:concluir', args=[self.pessoa.pk]), {}), self.url)
        self.assertFalse(RegistroAtendimento.objects.exists())
        formulario = reverse('triagem:formulario_atendimento', args=[self.pessoa.pk, 'dmae'])
        self.assertEqual(self.client.get(formulario).status_code, 403)

    def test_reserva_vincula_automaticamente_registro_antigo_com_cpf(self):
        existente = Pessoa.objects.create(unidade=self.unidade, cpf=CPF, nome='Maria cadastrada')
        antigo = Atendimento.objects.create(unidade=self.unidade, nome='Maria', cpf=CPF)
        self.client.post(reverse('triagem:atender', args=[antigo.pk]))
        antigo.refresh_from_db()
        self.assertEqual(antigo.pessoa, existente)
        self.assertNotContains(self.client.get(reverse('triagem:atendimento', args=[antigo.pk])), 'Salvar CPF')

    def test_atendimento_ja_reservado_com_cpf_e_vinculado_ao_concluir(self):
        Atendimento.objects.filter(pk=self.pessoa.pk).update(cpf=CPF, pessoa=None)
        self.assertNotContains(self.client.get(self.pagina), 'Salvar CPF')
        self.client.post(reverse('triagem:concluir', args=[self.pessoa.pk]), {})
        self.pessoa.refresh_from_db()
        registro = RegistroAtendimento.objects.get(atendimento_origem=self.pessoa)
        self.assertEqual(self.pessoa.pessoa.cpf, CPF)
        self.assertEqual(registro.pessoa, self.pessoa.pessoa)

    def test_sem_cpf_nao_conclui_nem_associa_outra_pessoa_pelo_nome(self):
        Pessoa.objects.create(unidade=self.unidade, cpf=CPF, nome='Maria')
        self.client.post(reverse('triagem:concluir', args=[self.pessoa.pk]), {})
        self.pessoa.refresh_from_db()
        self.assertIsNone(self.pessoa.pessoa_id)
        self.assertFalse(RegistroAtendimento.objects.exists())

    def test_informar_o_cpf_na_triagem_vincula_e_permite_continuar(self):
        resp = self.client.post(self.url, {'cpf': CPF}, follow=True)
        self.assertRedirects(resp, self.pagina)
        self.assertContains(resp, 'CPF registrado na triagem')
        self.assertNotContains(resp, 'Salvar CPF')
        self.pessoa.refresh_from_db()
        self.assertEqual((self.pessoa.cpf, self.pessoa.pessoa.cpf, self.pessoa.pessoa.nome), (CPF, CPF, 'Maria'))

    def test_cpf_ja_cadastrado_reaproveita_a_pessoa_e_avisa_o_nome(self):
        existente = Pessoa.objects.create(unidade=self.unidade, cpf=CPF, nome='MARIA DAS DORES')
        self.client.post(self.url, {'cpf': CPF})
        self.pessoa.refresh_from_db()
        self.assertEqual(self.pessoa.pessoa, existente)
        self.assertEqual(Pessoa.objects.count(), 1)

    def test_cpf_invalido_ou_vazio_nao_vincula(self):
        resp = self.client.post(self.url, {'cpf': '52998224724'})
        self.assertContains(resp, 'Informe um CPF válido.')
        resp = self.client.post(self.url, {'cpf': ''})
        self.assertContains(resp, 'Informe o CPF.')
        self.pessoa.refresh_from_db()
        self.assertIsNone(self.pessoa.pessoa)

    def test_so_quem_esta_atendendo_informa(self):
        self.client.force_login(self.psi)
        resp = self.client.post(self.url, {'cpf': CPF})
        self.assertEqual(resp.status_code, 403)
        self.pessoa.refresh_from_db()
        self.assertIsNone(self.pessoa.pessoa)

    def test_triagem_pendente_na_fila_exige_cpf_antes_de_reservar(self):
        pendente = Atendimento.objects.create(unidade=self.unidade, nome='Outra pessoa')
        url = reverse('triagem:completar_cpf', args=[pendente.pk])
        self.assertRedirects(self.client.post(reverse('triagem:atender', args=[pendente.pk])), url)
        pendente.refresh_from_db()
        self.assertIsNone(pendente.atendente)
        self.assertContains(self.client.get(reverse('triagem:filas')), f'href="{url}"')
        self.assertRedirects(self.client.post(url, {'cpf': CPF}), reverse('triagem:filas'))
        self.assertRedirects(self.client.post(reverse('triagem:atender', args=[pendente.pk])),
                             reverse('triagem:atendimento', args=[pendente.pk]))


class FichaVinculaOAtendidoTests(TestCase):
    def setUp(self):
        self.unidade = unidade_de_teste()
        self.client.force_login(servidor('as', self.unidade, 'ASSISTENTE_SOCIAL'))
        self.vazio = {'membros-TOTAL_FORMS': '0', 'membros-INITIAL_FORMS': '0', 'membros-MIN_NUM_FORMS': '0', 'membros-MAX_NUM_FORMS': '1000'}

    def enviar(self, url, **extra):
        dados = {'data': '2026-12-04', 'beneficio_solicitado': 'FRALDA', 'nome': 'Ana Exemplo', **self.vazio, **extra}
        return self.client.post(url, dados)

    def test_dsf_com_cpf_entra_no_cadastro_e_sem_cpf_nao(self):
        self.enviar(reverse('dsf:criar'), cpf=CPF)
        self.enviar(reverse('dsf:criar'), nome='Sem CPF')
        com, sem = Dsf.objects.order_by('id')
        self.assertEqual((com.pessoa.cpf, com.pessoa.unidade), (CPF, self.unidade))
        self.assertIsNone(sem.pessoa)

    def test_trocar_o_cpf_na_edicao_troca_o_atendido(self):
        self.enviar(reverse('dsf:criar'), cpf=CPF)
        dsf = Dsf.objects.get()
        primeira = dsf.pessoa
        self.enviar(reverse('dsf:editar', args=[dsf.pk]), cpf=OUTRO_CPF, membros_x='')
        dsf.refresh_from_db()
        self.assertEqual(dsf.pessoa.cpf, OUTRO_CPF)
        self.assertNotEqual(dsf.pessoa, primeira)
        self.enviar(reverse('dsf:editar', args=[dsf.pk]), cpf='')
        dsf.refresh_from_db()
        self.assertIsNone(dsf.pessoa)


class ImportadorVinculaOAtendidoTests(TestCase):
    def test_cpf_valido_da_planilha_vira_atendido_e_cpf_invalido_nao(self):
        unidade_de_teste()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as pasta:
            caminho = str(Path(pasta) / 'planilha.xlsx')
            wb = openpyxl.Workbook()
            wb.remove(wb.active)
            ctl = wb.create_sheet('CONTROLE DE ATENDIMENTOS DIÁRIO')
            ctl.append(['CONTROLE'])
            ctl.append(['NÚMERO', 'DATA', 'NOME', 'CPF', 'HORA ENTRADA', 'HORA ATENDIMENTO', 'STATUS'])
            ctl.append([1, datetime(2025, 3, 10), 'ANA', '529.982.247-25', time(8, 15), None, 'ATENDIDO'])
            ctl.append([2, datetime(2025, 3, 10), 'ANA E.', 52998224725, time(8, 30), None, 'ATENDIDO'])
            ctl.append([3, datetime(2025, 3, 10), 'BIA', '123', time(9, 0), None, 'ATENDIDO'])
            reg = wb.create_sheet('REGISTRO DE ATENDIMENTOS')
            reg.append(['DATA', 'NOME', 'CPF'])
            reg.append([datetime(2025, 3, 10), 'ANA', '1234567890', time(8, 15), None, 'ATENDIMENTO ADMINISTRATIVO'])
            wb.save(caminho)
            call_command('importar_planilha', arquivo=caminho, unidade='CRAS Teste', stdout=StringIO())
        ana, ana2, bia = Atendimento.objects.order_by('numero')
        self.assertEqual((ana.cpf, ana2.cpf, bia.cpf), (CPF, CPF, '123'))
        self.assertEqual(ana.pessoa, ana2.pessoa)
        self.assertEqual(ana.pessoa.nome, 'ANA')
        self.assertIsNone(bia.pessoa)
        registro = RegistroAtendimento.objects.get()
        self.assertEqual((registro.cpf, registro.pessoa.cpf), ('01234567890', '01234567890'))
        self.assertEqual(Pessoa.objects.count(), 2)


class CargaDosAtendidosExistentesTests(TransactionTestCase):
    """A migração cria os atendidos a partir dos CPFs que já estavam nos registros (como o banco da VPS)."""

    ANTES = [('pessoas', '0001_atendido'), ('triagem', '0008_atendido'), ('atendimentos', '0010_atendido'),
             ('dsf', '0008_atendido'), ('dmae', '0004_atendido'), ('propao', '0004_atendido')]
    DEPOIS = ANTES + [('pessoas', '0002_atendidos_dos_cpfs_existentes')]

    def migrar(self, alvos=None):
        executor = MigrationExecutor(connection)
        alvos = alvos or executor.loader.graph.leaf_nodes()
        executor.migrate(alvos)
        executor.loader.build_graph()
        return executor.loader.project_state(alvos).apps

    def setUp(self):
        self.addCleanup(self.migrar)
        self.apps = self.migrar(self.ANTES)
        Unidade = self.apps.get_model('unidades', 'Unidade')
        self.alfa = Unidade.objects.create(nome='CRAS Alfa')
        self.beta = Unidade.objects.create(nome='CRAS Beta')

    def triagem(self, unidade, nome, cpf, dia, numero):
        return self.apps.get_model('triagem', 'Atendimento').objects.create(
            unidade=unidade, nome=nome, cpf=cpf, data=dia, numero=numero)

    def test_cria_os_atendidos_limpa_o_cpf_e_junta_as_repeticoes(self):
        t1 = self.triagem(self.alfa, 'ANA ANTIGA', '529.982.247-25', date(2026, 1, 5), 1)   # com pontuação
        t2 = self.triagem(self.alfa, 'ANA NOVA', CPF, date(2026, 3, 9), 2)                   # mais recente
        t3 = self.triagem(self.alfa, 'ZE', '1234567890', date(2026, 2, 1), 3)                # zero à esquerda perdido
        t4 = self.triagem(self.alfa, 'INVALIDO', '52998224724', date(2026, 2, 2), 4)         # dígito errado
        t5 = self.triagem(self.alfa, 'SEM CPF', '', date(2026, 2, 3), 5)
        t6 = self.triagem(self.beta, 'ANA NA BETA', CPF, date(2026, 2, 4), 1)                # outra unidade
        registro = self.apps.get_model('atendimentos', 'RegistroAtendimento').objects.create(
            unidade=self.alfa, nome='ANA', cpf='529.982.247-25', data=date(2026, 3, 9))
        dsf = self.apps.get_model('dsf', 'Dsf').objects.create(
            unidade=self.alfa, nome='ANA DSF', cpf=CPF, data=date(2026, 3, 10), beneficio_solicitado='FRALDA')
        certidao = self.apps.get_model('certidoes', 'Certidao').objects.create(
            unidade=self.alfa, data_solicitacao=date(2026, 3, 10), quem_solicitou='X', de_quem='Y')

        depois = self.migrar(self.DEPOIS)
        Pessoa = depois.get_model('pessoas', 'Pessoa')
        Atend = depois.get_model('triagem', 'Atendimento')
        self.assertEqual(Pessoa.objects.count(), 3)  # Ana (Alfa), Zé (Alfa), Ana (Beta)
        ana = Pessoa.objects.get(unidade_id=self.alfa.pk, cpf=CPF)
        self.assertEqual(ana.nome, 'ANA DSF')  # o registro mais recente é o do DSF (10/03)
        self.assertEqual(Pessoa.objects.get(unidade_id=self.alfa.pk, cpf='01234567890').nome, 'ZE')
        self.assertEqual(Pessoa.objects.get(unidade_id=self.beta.pk, cpf=CPF).nome, 'ANA NA BETA')
        self.assertNotEqual(Pessoa.objects.get(unidade_id=self.beta.pk, cpf=CPF).pk, ana.pk)

        for registro_da_ana in (t1, t2):
            self.assertEqual(Atend.objects.get(pk=registro_da_ana.pk).pessoa_id, ana.pk)
        self.assertEqual(Atend.objects.get(pk=t1.pk).cpf, CPF)  # a pontuação saiu do CPF gravado
        self.assertEqual(Atend.objects.get(pk=t1.pk).nome, 'ANA ANTIGA')  # o nome do registro não muda
        self.assertEqual(Atend.objects.get(pk=t3.pk).cpf, '01234567890')
        self.assertIsNone(Atend.objects.get(pk=t4.pk).pessoa_id)
        self.assertEqual(Atend.objects.get(pk=t4.pk).cpf, '52998224724')  # o inválido fica como estava
        self.assertIsNone(Atend.objects.get(pk=t5.pk).pessoa_id)
        self.assertNotEqual(Atend.objects.get(pk=t6.pk).pessoa_id, ana.pk)
        self.assertEqual(depois.get_model('atendimentos', 'RegistroAtendimento').objects.get(pk=registro.pk).pessoa_id, ana.pk)
        self.assertEqual(depois.get_model('dsf', 'Dsf').objects.get(pk=dsf.pk).pessoa_id, ana.pk)
        self.assertEqual(depois.get_model('certidoes', 'Certidao').objects.filter(pk=certidao.pk).count(), 1)

    def test_banco_sem_cpf_nenhum_nao_cria_ninguem(self):
        self.triagem(self.alfa, 'SEM CPF', '', date(2026, 2, 3), 1)
        depois = self.migrar(self.DEPOIS)
        self.assertEqual(depois.get_model('pessoas', 'Pessoa').objects.count(), 0)
