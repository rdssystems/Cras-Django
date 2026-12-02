from datetime import date

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from triagem.models import Atendimento
from unidades.testing import unidade_de_teste
from usuarios.models import Usuario

from .models import TapDiario

S = Atendimento.Status
DIA = date(2026, 3, 10)


def registrar(unidade, dia, status, quantos=1):
    for n in range(quantos):
        Atendimento.objects.create(unidade=unidade, data=dia, nome=f'Pessoa {n}', status=status)


class TapMensalTests(TestCase):
    """O TAP do dia é calculado: quem entrou nas filas, menos as orientações feitas na triagem."""

    def setUp(self):
        self.unidade = unidade_de_teste()
        self.client.force_login(Usuario.objects.create_user('u', password='x', unidade=self.unidade))

    def abrir(self, ano=2026, mes=3):
        return self.client.get(reverse('tap:mensal'), {'ano': ano, 'mes': mes})

    def test_soma_as_duas_filas_e_nao_conta_as_orientacoes_da_triagem(self):
        registrar(self.unidade, DIA, S.AGUARDANDO, 2)          # fila administrativa
        registrar(self.unidade, DIA, S.AGUARDANDO_PSICO_80)    # fila psicossocial
        registrar(self.unidade, DIA, S.ATENDIDO, 3)            # já atendidos
        registrar(self.unidade, DIA, S.ATENDIDO_TRIAGEM, 4)    # "Orientações Realizadas na triagem"
        resp = self.abrir()
        self.assertEqual([(d['data'], d['tap']) for d in resp.context['dias']], [(DIA, 6)])
        self.assertEqual(resp.context['total'], 6)
        self.assertContains(resp, '6 atendimentos em março de 2026')
        self.assertContains(resp, '10/03/2026')

    def test_so_aparecem_os_dias_contabilizados(self):
        registrar(self.unidade, DIA, S.ATENDIDO)
        registrar(self.unidade, date(2026, 3, 11), S.ATENDIDO_TRIAGEM, 5)  # só orientações: TAP zero
        registrar(self.unidade, date(2026, 3, 12), S.ATENDIDO, 2)
        resp = self.abrir()
        self.assertEqual([d['data'].day for d in resp.context['dias']], [10, 12])
        self.assertNotContains(resp, '11/03/2026')
        self.assertEqual(resp.context['total'], 3)

    def test_mes_sem_movimento_mostra_aviso_e_nao_mostra_total(self):
        resp = self.abrir()
        self.assertContains(resp, 'Nenhum atendimento contabilizado neste mês.')
        self.assertNotContains(resp, 'Total do mês')
        self.assertEqual(resp.context['total'], 0)

    def test_mes_vizinho_nao_entra_na_conta(self):
        registrar(self.unidade, date(2026, 2, 28), S.ATENDIDO, 2)
        registrar(self.unidade, date(2026, 4, 1), S.ATENDIDO, 3)
        registrar(self.unidade, DIA, S.ATENDIDO)
        self.assertEqual(self.abrir().context['total'], 1)
        self.assertEqual(self.abrir(mes=2).context['total'], 2)

    def test_nao_ha_mais_campos_para_digitar_nem_salvar(self):
        resp = self.abrir()
        self.assertNotContains(resp, 'name="tap_')
        self.assertNotContains(resp, 'Salvar')
        self.assertEqual(self.client.post(reverse('tap:mensal'), {'tap_1': '99'}).status_code, 405)

    def test_valores_manuais_antigos_nao_contam(self):
        TapDiario.objects.create(unidade=self.unidade, data=DIA, tap_diario=999)
        resp = self.abrir()
        self.assertEqual(resp.context['total'], 0)
        self.assertNotContains(resp, '999')

    def test_so_conta_a_unidade_atual(self):
        outra = unidade_de_teste('CRAS Outro')
        registrar(outra, DIA, S.ATENDIDO, 7)
        registrar(self.unidade, DIA, S.ATENDIDO, 2)
        self.assertEqual(self.abrir().context['total'], 2)

    def test_navegacao_entre_meses(self):
        hoje = timezone.localdate()
        resp = self.abrir(2026, 1)
        self.assertEqual((resp.context['anterior'].year, resp.context['anterior'].month), (2025, 12))
        self.assertEqual((resp.context['proximo'].year, resp.context['proximo'].month), (2026, 2))
        atual = self.client.get(reverse('tap:mensal'))
        self.assertEqual((atual.context['ano'], atual.context['mes']), (hoje.year, hoje.month))
        self.assertIsNone(atual.context['proximo'])  # mês que ainda não começou não tem TAP

    def test_mes_ou_ano_invalido_volta_para_o_mes_atual(self):
        for consulta in ({'mes': '13'}, {'mes': 'abc'}, {'ano': '1'}, {'ano': '9999'}):
            self.assertRedirects(self.client.get(reverse('tap:mensal'), consulta), reverse('tap:mensal'))

    def test_exige_login(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse('tap:mensal')).status_code, 302)
