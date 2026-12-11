"""Lista de atendidos e histórico de cada um."""
from datetime import date, timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from atendimentos.models import RegistroAtendimento
from certidoes.models import Certidao
from dmae.models import IsencaoDmae
from dsf.models import Dsf
from propao.models import RequerimentoProPao
from triagem.models import Atendimento
from unidades.testing import unidade_de_teste
from usuarios.models import Usuario

from .models import Pessoa

S = Atendimento.Status


class HistoricoDoAtendidoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.unidade = unidade_de_teste()
        cls.servidor = Usuario.objects.create_user('tec', password='x', unidade=cls.unidade, cargo='ASSISTENTE_SOCIAL')
        cls.maria = Pessoa.objects.create(unidade=cls.unidade, cpf='52998224725', nome='MARIA DA SILVA')
        cls.joao = Pessoa.objects.create(unidade=cls.unidade, cpf='11144477735', nome='JOAO SOUZA')
        hoje = timezone.localdate()
        cls.ontem = hoje - timedelta(days=1)
        u = cls.unidade
        triagem = Atendimento.objects.create(unidade=u, nome='Maria', cpf=cls.maria.cpf, pessoa=cls.maria, status=S.ATENDIDO)
        Atendimento.objects.filter(pk=triagem.pk).update(data=cls.ontem)
        Atendimento.objects.create(unidade=u, nome='Maria', cpf=cls.maria.cpf, pessoa=cls.maria,
                                   status=S.ATENDIDO_TRIAGEM)
        RegistroAtendimento.objects.create(
            unidade=u, nome='Maria', pessoa=cls.maria, data=cls.ontem, atendimento_origem=triagem,
            motivo='CADÚNICO; OUTRO', formularios_preenchidos=['Certidões', 'Cad-único (Novo Cadastro)'],
        )
        Dsf.objects.create(unidade=u, data=hoje, nome='Maria', pessoa=cls.maria,
                           beneficio_solicitado=Dsf.Beneficio.FRALDA, ficha_preenchida=True)
        Certidao.objects.create(unidade=u, data_solicitacao=cls.ontem, quem_solicitou='Maria', de_quem='Filho',
                                certidao_nascimento=True, pessoa=cls.maria)
        IsencaoDmae.objects.create(unidade=u, data=hoje, solicitacao='PRIMEIRA', nome='Maria', pessoa=cls.maria)
        RequerimentoProPao.objects.create(unidade=u, data=hoje, solicitacao='RENOVACAO', nome='Maria', pessoa=cls.maria)
        Dsf.objects.create(unidade=u, data=hoje, nome='Outro', pessoa=cls.joao,
                           beneficio_solicitado=Dsf.Beneficio.FRALDA, ficha_preenchida=True)

    def setUp(self):
        self.client.force_login(self.servidor)

    def test_historico_junta_tudo_da_pessoa_e_so_dela(self):
        resp = self.client.get(reverse('pessoas:detalhe', args=[self.maria.pk]))
        self.assertEqual(resp.status_code, 200)
        tipos = [e['tipo'] for e in resp.context['eventos']]
        self.assertEqual(sorted(tipos), ['Atendimento', 'Certidão', 'DSF', 'Isenção DMAE', 'PRÓ-PÃO', 'Triagem'])
        self.assertEqual(resp.context['idas'], 2)
        self.assertEqual(dict(resp.context['totais']), {
            'Atendimentos': 1, 'DSF': 1, 'Certidões': 1, 'Isenção DMAE': 1, 'PRÓ-PÃO': 1, 'Cad-único': 1,
        })
        self.assertNotContains(resp, 'JOAO SOUZA')
        self.assertContains(resp, 'Cad-único (Novo Cadastro)')
        self.assertContains(resp, 'CADÚNICO, OUTRO')

    def test_eventos_do_mais_recente_para_o_mais_antigo(self):
        datas = [e['data'] for e in self.client.get(reverse('pessoas:detalhe', args=[self.maria.pk])).context['eventos']]
        self.assertEqual(datas, sorted(datas, reverse=True))

    def test_triagem_com_registro_nao_aparece_duas_vezes(self):
        eventos = self.client.get(reverse('pessoas:detalhe', args=[self.maria.pk])).context['eventos']
        self.assertEqual([e['tipo'] for e in eventos].count('Triagem'), 1)  # só a orientação, sem registro

    def test_pessoa_sem_nada_mostra_vazio(self):
        nova = Pessoa.objects.create(unidade=self.unidade, cpf='', nome='SEM NADA')
        resp = self.client.get(reverse('pessoas:detalhe', args=[nova.pk]))
        self.assertContains(resp, 'Nada registrado')

    def test_lista_busca_por_nome_e_por_cpf_com_ou_sem_pontuacao(self):
        url = reverse('pessoas:lista')
        self.assertEqual(self.client.get(url).context['page'].paginator.count, 2)
        for busca in ('maria', '529.982.247-25', '52998'):
            with self.subTest(busca=busca):
                nomes = [p.nome for p in self.client.get(url, {'q': busca}).context['page']]
                self.assertEqual(nomes, ['MARIA DA SILVA'])
        self.assertEqual(self.client.get(url, {'q': 'inexistente'}).context['page'].paginator.count, 0)

    def test_lista_mostra_idas_e_atendimentos(self):
        maria = next(p for p in self.client.get(reverse('pessoas:lista')).context['page'] if p.pk == self.maria.pk)
        self.assertEqual((maria.idas, maria.atendimentos, maria.ultima_ida), (2, 1, timezone.localdate()))

    def test_so_aceita_leitura_e_exige_login(self):
        self.assertEqual(self.client.post(reverse('pessoas:detalhe', args=[self.maria.pk])).status_code, 405)
        self.client.logout()
        self.assertEqual(self.client.get(reverse('pessoas:lista')).status_code, 302)
