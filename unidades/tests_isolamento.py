"""Separação entre unidades: percorre TODAS as páginas com duas unidades e falha se um dado cruzar.

Ao criar uma rota nova, classifique-a em um dos grupos abaixo (o teste cobra) e confirme que a view
busca os dados com `da_unidade()`.
"""
from django.test import TestCase
from django.urls import URLResolver, get_resolver, reverse
from django.utils import timezone
from django.views.generic import RedirectView

from atendimentos.models import RegistroAtendimento
from certidoes.models import Certidao
from dmae.models import EvolucaoDmae, IsencaoDmae
from dsf.models import Dsf, MembroFamiliar
from propao.models import ProcedimentoProPao, RequerimentoProPao
from pessoas.models import Pessoa
from triagem.models import Atendimento
from usuarios.models import Usuario

from .testing import unidade_de_teste

# Páginas que listam ou criam dados da unidade atual.
PAGINAS = [
    'inicio', 'triagem:registrar', 'triagem:filas', 'triagem:controle', 'atendimentos:lista',
    'certidoes:lista', 'certidoes:criar', 'dsf:lista', 'dsf:criar', 'dmae:lista', 'dmae:criar',
    'propao:lista', 'propao:criar', 'tap:mensal', 'pessoas:lista',
    'triagem:filas_atualizar', 'triagem:controle_atualizar', 'indicadores',
]
# Respondem JSON e só aceitam a unidade da página (?unidade=).
ATUALIZACOES = ['triagem:filas_atualizar', 'triagem:controle_atualizar', 'indicadores']
# Destas, as que mostram o nome das pessoas da unidade.
PAGINAS_COM_NOMES = [
    'triagem:filas', 'triagem:controle', 'atendimentos:lista', 'certidoes:lista', 'dsf:lista',
    'dmae:lista', 'propao:lista', 'pessoas:lista',
]
# Páginas e ações sobre um registro: rota -> chave em `registros`.
DE_UM_REGISTRO = {
    'triagem:atender': 'na_fila', 'triagem:atendimento': 'na_fila', 'triagem:concluir': 'na_fila',
    'triagem:devolver': 'na_fila', 'triagem:completar_cpf': 'na_fila', 'certidoes:editar': 'certidao', 'dsf:editar': 'dsf',
    'dmae:editar': 'dmae', 'propao:editar': 'propao', 'pessoas:detalhe': 'pessoa',
}
# Contas e unidades: só o administrador do sistema (conferido em usuarios/tests.py e unidades/tests.py).
SO_ADMINISTRADOR = [
    'usuarios:lista', 'usuarios:criar', 'usuarios:editar', 'usuarios:senha', 'usuarios:alternar_ativo',
    'unidades:lista', 'unidades:criar', 'unidades:editar', 'unidades:trocar',
    'atendimentos:motivos', 'atendimentos:motivo_remover', 'atendimentos:excluir',
]
# Só aceitam POST: o GET apenas devolve para a lista, sem consultar nada.
SO_POST = ['triagem:atender', 'triagem:concluir', 'triagem:devolver']
# Respondem JSON sobre um parâmetro; o isolamento é conferido em pessoas/tests.py (BuscarPorCpfTests).
COM_PARAMETRO = ['pessoas:buscar', 'triagem:formulario_atendimento']
SEM_DADOS_DE_UNIDADE = ['login', 'logout']


def rotas_do_sistema(padroes=None, prefixo=''):
    for padrao in get_resolver().url_patterns if padroes is None else padroes:
        if isinstance(padrao, URLResolver):
            if padrao.namespace != 'admin':  # o /admin/ é só do administrador do sistema
                yield from rotas_do_sistema(
                    padrao.url_patterns, f'{padrao.namespace}:' if padrao.namespace else prefixo
                )
        elif getattr(padrao.callback, 'view_class', None) is not RedirectView:
            yield prefixo + (padrao.name or str(padrao.pattern))


def povoar(unidade, marca):
    hoje = timezone.localdate()
    nome = f'PESSOA {marca}'
    na_fila = Atendimento.objects.create(unidade=unidade, nome=nome, cpf='52998224725')
    RegistroAtendimento.objects.create(unidade=unidade, nome=nome)
    certidao = Certidao.objects.create(unidade=unidade, data_solicitacao=hoje, quem_solicitou=nome, de_quem=nome)
    dsf = Dsf.objects.create(
        unidade=unidade, data=hoje, nome=nome, beneficio_solicitado=Dsf.Beneficio.FRALDA, ficha_preenchida=True,
    )
    MembroFamiliar.objects.create(dsf=dsf, nome=f'FAMILIAR {marca}')
    dmae = IsencaoDmae.objects.create(unidade=unidade, data=hoje, solicitacao='PRIMEIRA', nome=nome)
    evolucao = EvolucaoDmae.objects.create(requerimento=dmae, data=hoje, procedimento=f'VISITA {marca}')
    propao = RequerimentoProPao.objects.create(unidade=unidade, data=hoje, solicitacao='PRIMEIRA', nome=nome)
    ProcedimentoProPao.objects.create(requerimento=propao, data=hoje, procedimento=f'VISITA {marca}')
    pessoa = Pessoa.objects.create(unidade=unidade, cpf='52998224725', nome=nome)
    return {
        'pessoa': pessoa, 'na_fila': na_fila, 'certidao': certidao, 'dsf': dsf, 'dmae': dmae, 'evolucao': evolucao,
        'propao': propao,
    }


class IsolamentoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a = unidade_de_teste('CRAS Alfa')
        cls.b = unidade_de_teste('CRAS Beta')
        cls.de_a = povoar(cls.a, 'DE ALFA')
        cls.de_b = povoar(cls.b, 'DE BETA')
        cls.servidor_a = Usuario.objects.create_user('a', password='x', cargo='ASSISTENTE_SOCIAL', unidade=cls.a)
        cls.servidor_b = Usuario.objects.create_user('b', password='x', cargo='ASSISTENTE_SOCIAL', unidade=cls.b)
        cls.admin = Usuario.objects.create_superuser('chefe', password='x')

    def quem_ve_a_alfa(self):
        """O servidor da Alfa e o administrador com a Alfa selecionada."""
        for usuario in (self.servidor_a, self.admin):
            self.client.force_login(usuario)
            if usuario.is_superuser:
                self.client.post(reverse('unidades:trocar'), {'unidade': self.a.pk})
            yield usuario

    def test_toda_rota_do_sistema_esta_classificada(self):
        classificadas = [*PAGINAS, *DE_UM_REGISTRO, *SO_ADMINISTRADOR, *COM_PARAMETRO, *SEM_DADOS_DE_UNIDADE]
        self.assertEqual(sorted(set(rotas_do_sistema())), sorted(classificadas))

    def test_nenhuma_pagina_mostra_dados_de_outra_unidade(self):
        for usuario in self.quem_ve_a_alfa():
            for rota in PAGINAS:
                with self.subTest(usuario=usuario.username, rota=rota):
                    consulta = {'unidade': self.a.pk} if rota in ATUALIZACOES else {}
                    resp = self.client.get(reverse(rota), consulta)
                    self.assertEqual(resp.status_code, 200)
                    if rota in ATUALIZACOES:
                        self.assertIn('html', resp.json())  # o teste vale: o HTML foi montado
                    self.assertNotContains(resp, 'DE BETA')
                    if rota == 'tap:mensal':
                        self.assertEqual(resp.context['total'], 1)  # só quem entrou na fila da Alfa hoje

    def test_cada_unidade_enxerga_os_proprios_dados(self):
        for usuario, marca, outra in ((self.servidor_a, 'DE ALFA', 'DE BETA'), (self.servidor_b, 'DE BETA', 'DE ALFA')):
            self.client.force_login(usuario)
            for rota in PAGINAS_COM_NOMES:
                with self.subTest(usuario=usuario.username, rota=rota):
                    resp = self.client.get(reverse(rota))
                    self.assertContains(resp, f'PESSOA {marca}')
                    self.assertNotContains(resp, f'PESSOA {outra}')

    def test_painel_e_tap_contam_so_a_unidade(self):
        self.client.force_login(self.servidor_a)
        painel = self.client.get(reverse('inicio')).context
        self.assertEqual((painel['total_hoje'], painel['total_aguardando']), (1, 1))
        self.assertEqual(painel['secoes_graficos'][0]['resumo'][0]['valor'], '1')
        for chave, grafico in painel['dados_graficos'].items():
            with self.subTest(grafico=chave):  # um atendimento, uma triagem: nada da Beta somado
                self.assertEqual(sum(sum(s['valores']) for s in grafico['series']), 1)
        self.assertEqual(sorted(painel['dados_graficos']), ['horario', 'por_dia', 'tipos'])
        self.assertEqual(self.client.get(reverse('tap:mensal')).context['total'], 1)

    def test_tap_conta_so_a_unidade_atual(self):
        hoje = timezone.localdate()
        for _ in range(5):
            Atendimento.objects.create(unidade=self.b, nome='EXTRA', status=Atendimento.Status.ATENDIDO)
        for status in (Atendimento.Status.ATENDIDO, Atendimento.Status.ATENDIDO, Atendimento.Status.ATENDIDO_TRIAGEM):
            Atendimento.objects.create(unidade=self.a, nome='EXTRA', status=status)
        for usuario, esperado in ((self.servidor_a, 3), (self.servidor_b, 6)):  # 1 da fila + os extras contados
            self.client.force_login(usuario)
            resp = self.client.get(reverse('tap:mensal'))
            self.assertEqual(resp.context['total'], esperado)
            self.assertEqual([d['data'] for d in resp.context['dias']], [hoje])

    def test_registro_de_outra_unidade_responde_nao_encontrado(self):
        antes = {m: list(m.objects.order_by('pk').values()) for m in (
            Atendimento, RegistroAtendimento, Certidao, Dsf, IsencaoDmae, RequerimentoProPao,
        )}
        for usuario in self.quem_ve_a_alfa():
            for rota, chave in DE_UM_REGISTRO.items():
                url = reverse(rota, args=[self.de_b[chave].pk])
                with self.subTest(usuario=usuario.username, rota=rota):
                    if rota not in SO_POST:
                        self.assertEqual(self.client.get(url).status_code, 404)
                    resp = self.client.post(url, {'nome': 'INVASOR', 'tipo_atendimento': 'OUTRO'})
                    self.assertEqual(resp.status_code, 404)
        for modelo, linhas in antes.items():
            self.assertEqual(list(modelo.objects.order_by('pk').values()), linhas, modelo.__name__)

    def test_formulario_de_atendimento_de_outra_unidade_nao_e_acessivel(self):
        for usuario in self.quem_ve_a_alfa():
            for tipo in ('dsf', 'certidoes', 'dmae', 'propao', 'cad_atualizacao', 'cad_novo'):
                url = reverse('triagem:formulario_atendimento', args=[self.de_b['na_fila'].pk, tipo])
                self.assertEqual(self.client.get(url).status_code, 404)
                self.assertEqual(self.client.post(url, {}).status_code, 404)

    def test_unidade_enviada_no_formulario_e_ignorada(self):
        self.client.force_login(self.servidor_a)
        hoje = f'{timezone.localdate():%Y-%m-%d}'
        vazio = {'TOTAL_FORMS': '0', 'INITIAL_FORMS': '0', 'MIN_NUM_FORMS': '0', 'MAX_NUM_FORMS': '1000'}

        def tabelas(*prefixos):
            return {f'{p}-{campo}': valor for p in prefixos for campo, valor in vazio.items()}

        envios = [
            (Atendimento, 'triagem:registrar', {'nome': 'Novo', 'tipo_fila': 'ADMINISTRATIVO', 'cpf': '52998224725'}),
            (Certidao, 'certidoes:criar', {
                'data_solicitacao': hoje, 'certidao_nascimento': 'on', 'de_quem': 'Novo', 'quem_solicitou': 'Novo',
            }),
            (Dsf, 'dsf:criar', {'data': hoje, 'beneficio_solicitado': 'FRALDA', 'nome': 'Novo', **tabelas('membros')}),
            (IsencaoDmae, 'dmae:criar', {
                'data': hoje, 'solicitacao': 'PRIMEIRA', 'nome': 'Novo', **tabelas('membros', 'evolucoes'),
            }),
            (RequerimentoProPao, 'propao:criar', {
                'data': hoje, 'solicitacao': 'PRIMEIRA', 'nome': 'Novo', **tabelas('pessoas', 'procedimentos'),
            }),
        ]
        for modelo, rota, dados in envios:
            with self.subTest(rota=rota):
                resp = self.client.post(reverse(rota), {**dados, 'unidade': self.b.pk})
                self.assertEqual(resp.status_code, 302)
                self.assertEqual(modelo.objects.get(**{'de_quem' if modelo is Certidao else 'nome': 'Novo'}).unidade, self.a)

    def test_linha_de_ficha_de_outra_unidade_nao_muda(self):
        self.client.force_login(self.servidor_a)
        dmae, alheia = self.de_a['dmae'], self.de_b['evolucao']
        self.client.post(reverse('dmae:editar', args=[dmae.pk]), {
            'data': f'{dmae.data:%Y-%m-%d}', 'solicitacao': 'PRIMEIRA', 'nome': dmae.nome,
            'membros-TOTAL_FORMS': '0', 'membros-INITIAL_FORMS': '0',
            'evolucoes-TOTAL_FORMS': '1', 'evolucoes-INITIAL_FORMS': '1',
            'evolucoes-0-id': alheia.pk, 'evolucoes-0-requerimento': dmae.pk,
            'evolucoes-0-data': '2026-01-01', 'evolucoes-0-procedimento': 'INVASOR',
        })
        alheia.refresh_from_db()
        self.assertEqual((alheia.requerimento, alheia.procedimento), (self.de_b['dmae'], 'VISITA DE BETA'))

    def test_senha_da_fila_e_numerada_por_unidade(self):
        self.assertEqual((self.de_a['na_fila'].numero, self.de_b['na_fila'].numero), (1, 1))
        self.assertEqual(Atendimento.objects.create(unidade=self.b, nome='Segundo').numero, 2)
        self.assertEqual(Atendimento.objects.create(unidade=self.a, nome='Segundo').numero, 2)

    def test_atender_grava_o_registro_na_unidade_da_triagem(self):
        self.client.force_login(self.servidor_a)
        pessoa = self.de_a['na_fila']
        self.client.post(reverse('triagem:atender', args=[pessoa.pk]))
        self.client.post(reverse('triagem:concluir', args=[pessoa.pk]), {'tipo_atendimento': 'ATENDIMENTO ADMINISTRATIVO'})
        self.assertEqual(RegistroAtendimento.objects.get(atendimento_origem=pessoa).unidade, self.a)

    def test_sem_unidade_o_filtro_nao_devolve_nada(self):
        self.assertFalse(Atendimento.objects.da_unidade(None).exists())
