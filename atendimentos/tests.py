from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from unidades.testing import unidade_de_teste
from usuarios.models import Usuario

from .models import RegistroAtendimento


def registrar(quantos, dia, nome='Pessoa', unidade=None):
    unidade = unidade or unidade_de_teste()
    RegistroAtendimento.objects.bulk_create(
        RegistroAtendimento(unidade=unidade, data=dia, nome=f'{nome} {n:03d}') for n in range(quantos)
    )


class ListaDeAtendimentosTests(TestCase):
    def setUp(self):
        self.hoje = timezone.localdate()
        self.ontem = self.hoje - timedelta(days=1)
        self.servidor = Usuario.objects.create_user('tec', password='x', unidade=unidade_de_teste(), cargo='PSICOLOGO')
        self.admin = Usuario.objects.create_superuser('chefe', password='x')

    def abrir(self, usuario, **parametros):
        self.client.force_login(usuario)
        return self.client.get(reverse('atendimentos:lista'), parametros)

    def test_mostra_so_o_dia_de_hoje_por_padrao(self):
        registrar(3, self.hoje, 'Hoje')
        registrar(2, self.ontem, 'Ontem')
        resp = self.abrir(self.servidor)
        self.assertContains(resp, 'Hoje 000')
        self.assertNotContains(resp, 'Ontem 000')
        self.assertContains(resp, '3 registros')
        self.assertContains(resp, f'value="{self.hoje:%Y-%m-%d}"')

    def test_escolher_outro_dia(self):
        registrar(2, self.ontem, 'Ontem')
        resp = self.abrir(self.servidor, data=f'{self.ontem:%Y-%m-%d}')
        self.assertContains(resp, 'Ontem 001')
        self.assertContains(resp, f'em {self.ontem:%d/%m/%Y}')

    def test_data_invalida_avisa_e_mostra_hoje(self):
        registrar(1, self.hoje, 'Hoje')
        resp = self.abrir(self.servidor, data='31/02/2026')
        self.assertContains(resp, 'Data inválida.')
        self.assertContains(resp, 'Hoje 000')

    def test_servidor_ve_25_por_pagina_e_navega(self):
        registrar(60, self.hoje)
        resp = self.abrir(self.servidor)
        self.assertEqual(len(resp.context['page']), 25)
        self.assertContains(resp, 'Página 1 de 3')
        self.assertContains(resp, '?page=2')
        ultima = self.abrir(self.servidor, page=3)
        self.assertEqual(len(ultima.context['page']), 10)
        self.assertNotContains(ultima, 'Próxima')

    def test_a_navegacao_guarda_a_data_escolhida(self):
        registrar(30, self.ontem)
        resp = self.abrir(self.servidor, data=f'{self.ontem:%Y-%m-%d}')
        self.assertContains(resp, f'?data={self.ontem:%Y-%m-%d}&amp;page=2')

    def test_servidor_nao_ve_todas_as_datas_mesmo_pedindo(self):
        registrar(2, self.ontem, 'Ontem')
        resp = self.abrir(self.servidor, todas='1')
        self.assertNotContains(resp, 'Todas as datas')
        self.assertNotContains(resp, 'Ontem 000')
        self.assertFalse(resp.context['todas'])

    def test_administrador_ve_todas_as_datas_com_50_por_pagina(self):
        registrar(40, self.hoje)
        registrar(40, self.ontem)
        resp = self.abrir(self.admin, todas='1')
        self.assertContains(resp, 'Todas as datas')
        self.assertContains(resp, '80 registros no total')
        self.assertEqual(len(resp.context['page']), 50)
        self.assertContains(resp, 'Página 1 de 2')
        self.assertContains(resp, '?todas=1&amp;page=2')

    def test_administrador_sem_marcar_ve_so_um_dia(self):
        registrar(5, self.ontem, 'Ontem')
        self.assertContains(self.abrir(self.admin), '0 registros')
