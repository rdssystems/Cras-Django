from datetime import timedelta
from importlib import import_module

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from triagem.models import Atendimento
from unidades.testing import unidade_de_teste
from usuarios.models import Usuario

from .models import MotivoDoAtendimento, RegistroAtendimento, motivos_da_unidade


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

    def test_observacao_vira_icone_e_o_responsavel_mostra_so_o_primeiro_nome(self):
        texto = 'Texto muito longo ' * 40
        responsavel = Usuario.objects.create_user(
            'ana', password='x', first_name='Ana Paula', last_name='Souza', unidade=self.servidor.unidade, cargo='PSICOLOGO',
        )
        RegistroAtendimento.objects.create(
            unidade=self.servidor.unidade, data=self.hoje, nome='Fulano', cpf='52998224725', observacoes=texto,
            responsavel=responsavel,
        )
        RegistroAtendimento.objects.create(
            unidade=self.servidor.unidade, data=self.hoje, nome='Beltrano', responsavel_legado='MARIA DAS DORES',
        )
        resp = self.abrir(self.servidor)
        self.assertContains(resp, 'btn btn-secundario btn-sm btn-observacao', count=1)  # só quem tem observação ganha o ícone
        self.assertContains(resp, f'data-observacoes="{texto}"')
        self.assertNotContains(resp, f'<td>{texto}')  # o texto não ocupa mais a célula da tabela
        self.assertContains(resp, '<td>Ana</td>')
        self.assertNotContains(resp, 'Ana Paula Souza')
        self.assertContains(resp, '<td>MARIA</td>')
        self.assertContains(resp, 'CPF 52998224725')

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


class MotivosDoAtendimentoTests(TestCase):
    """Cada unidade tem a sua lista de motivos; só o administrador do sistema mexe nela."""

    def setUp(self):
        self.alfa = unidade_de_teste('CRAS Alfa')
        self.beta = unidade_de_teste('CRAS Beta')
        self.admin = Usuario.objects.create_superuser('chefe', password='x')
        self.servidor = Usuario.objects.create_user('tec', password='x', unidade=self.alfa, cargo='PSICOLOGO')
        self.url = reverse('atendimentos:motivos')

    def entrar_como_admin_na(self, unidade):
        self.client.force_login(self.admin)
        self.client.post(reverse('unidades:trocar'), {'unidade': unidade.pk})

    def test_unidade_nova_ja_nasce_com_a_lista_inicial_sem_os_motivos_retirados(self):
        nomes = motivos_da_unidade(self.alfa)
        self.assertEqual(set(nomes), set(RegistroAtendimento.MOTIVOS_PADRAO))
        self.assertEqual(nomes[-1], 'OUTRO')
        for retirado in ('PSICOSSOCIAL', 'SEGUNDA VIA RG'):
            self.assertNotIn(retirado, nomes)
        self.assertEqual(motivos_da_unidade(self.beta), nomes)

    def test_a_lista_da_migracao_e_a_lista_padrao_do_modelo(self):
        migracao = import_module('atendimentos.migrations.0009_motivos_iniciais_das_unidades')
        self.assertEqual(migracao.MOTIVOS_INICIAIS, RegistroAtendimento.MOTIVOS_PADRAO)

    def test_outro_fica_sempre_por_ultimo_mesmo_com_motivo_novo(self):
        MotivoDoAtendimento.objects.create(unidade=self.alfa, nome='AUXÍLIO NATALIDADE')
        nomes = motivos_da_unidade(self.alfa)
        self.assertEqual(nomes[-2:], ['AUXÍLIO NATALIDADE', 'OUTRO'])

    def test_juntar_motivos_segue_a_ordem_da_lista_e_ignora_o_que_nao_existe(self):
        validos = ['DMAE', 'PRÓ-PÃO', 'OUTRO']
        self.assertEqual(RegistroAtendimento.juntar_motivos(['OUTRO', 'INVENTADO', 'DMAE'], validos), 'DMAE; OUTRO')

    def test_so_o_administrador_do_sistema_abre_a_tela(self):
        self.client.force_login(self.servidor)
        self.assertRedirects(self.client.get(self.url), reverse('inicio'))
        self.assertEqual(self.client.post(self.url, {'nome': 'NOVO'}).status_code, 302)
        self.assertFalse(MotivoDoAtendimento.objects.filter(nome='NOVO').exists())
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_administrador_cria_um_motivo_em_maiusculas_e_sem_espacos_a_mais(self):
        self.entrar_como_admin_na(self.alfa)
        resp = self.client.post(self.url, {'nome': '  carteira   do trabalho '}, follow=True)
        self.assertContains(resp, 'Motivo CARTEIRA DO TRABALHO adicionado.')
        self.assertIn('CARTEIRA DO TRABALHO', motivos_da_unidade(self.alfa))
        self.assertNotIn('CARTEIRA DO TRABALHO', motivos_da_unidade(self.beta))  # é só da unidade escolhida

    def test_motivo_repetido_e_recusado_sem_diferenciar_maiusculas(self):
        self.entrar_como_admin_na(self.alfa)
        resp = self.client.post(self.url, {'nome': 'dmae'})
        self.assertContains(resp, 'Esse motivo já está na lista.')
        self.assertEqual(MotivoDoAtendimento.objects.da_unidade(self.alfa).filter(nome='DMAE').count(), 1)

    def test_mesmo_motivo_pode_existir_em_unidades_diferentes(self):
        MotivoDoAtendimento.objects.da_unidade(self.beta).filter(nome='PRÓ-PÃO').delete()
        self.entrar_como_admin_na(self.beta)
        self.client.post(self.url, {'nome': 'PRÓ-PÃO'})
        self.assertIn('PRÓ-PÃO', motivos_da_unidade(self.beta))

    def test_remover_tira_da_lista_e_nao_mexe_no_historico(self):
        registro = RegistroAtendimento.objects.create(unidade=self.alfa, nome='Ana', motivo='DMAE; SEGUNDA VIA RG')
        self.entrar_como_admin_na(self.alfa)
        motivo = MotivoDoAtendimento.objects.get(unidade=self.alfa, nome='DMAE')
        resp = self.client.post(reverse('atendimentos:motivo_remover', args=[motivo.pk]), follow=True)
        self.assertContains(resp, 'Motivo DMAE removido.')
        self.assertContains(resp, 'toast-app toast-sucesso')
        self.assertNotIn('DMAE', motivos_da_unidade(self.alfa))
        self.assertIn('DMAE', motivos_da_unidade(self.beta))
        registro.refresh_from_db()
        self.assertEqual(registro.motivos, ['DMAE', 'SEGUNDA VIA RG'])  # o texto antigo continua como estava

    def test_nao_remove_motivo_de_outra_unidade(self):
        alheio = MotivoDoAtendimento.objects.get(unidade=self.beta, nome='DMAE')
        self.entrar_como_admin_na(self.alfa)
        self.assertEqual(self.client.post(reverse('atendimentos:motivo_remover', args=[alheio.pk])).status_code, 404)
        self.assertTrue(MotivoDoAtendimento.objects.filter(pk=alheio.pk).exists())
        self.assertEqual(self.client.get(reverse('atendimentos:motivo_remover', args=[alheio.pk])).status_code, 405)

    def test_tela_lista_so_os_motivos_da_unidade_em_uso(self):
        MotivoDoAtendimento.objects.create(unidade=self.beta, nome='SÓ DA BETA')
        self.entrar_como_admin_na(self.alfa)
        resp = self.client.get(self.url)
        self.assertContains(resp, 'CRAS Alfa')
        self.assertNotContains(resp, 'SÓ DA BETA')

    def test_a_pagina_do_atendimento_usa_a_lista_da_unidade_do_servidor(self):
        MotivoDoAtendimento.objects.create(unidade=self.beta, nome='SÓ DA BETA')
        MotivoDoAtendimento.objects.get(unidade=self.alfa, nome='DMAE').delete()
        pessoa = Atendimento.objects.create(unidade=self.alfa, nome='Maria', cpf='52998224725')
        self.client.force_login(self.servidor)
        self.client.post(reverse('triagem:atender', args=[pessoa.pk]))
        resp = self.client.get(reverse('triagem:atendimento', args=[pessoa.pk]))
        self.assertNotContains(resp, 'SÓ DA BETA')
        self.assertNotContains(resp, 'name="motivo" value="DMAE"')
        self.assertContains(resp, 'name="motivo" value="PRÓ-PÃO"')
        # um motivo que não está mais na lista é descartado ao concluir
        self.client.post(reverse('triagem:concluir', args=[pessoa.pk]), {
            'tipo_atendimento': 'ATENDIMENTO ADMINISTRATIVO', 'motivo': ['DMAE', 'PRÓ-PÃO'],
        })
        self.assertEqual(RegistroAtendimento.objects.get().motivos, ['PRÓ-PÃO'])


class TiposAntigosTests(TestCase):
    def test_registros_antigos_com_orientacao_e_outro_continuam_legiveis(self):
        unidade = unidade_de_teste()
        for tipo in ('ORIENTAÇÃO', 'OUTRO'):
            registro = RegistroAtendimento.objects.create(unidade=unidade, nome='Ana', tipo_atendimento=tipo)
            self.assertEqual(registro.get_tipo_atendimento_display(), tipo)
        self.assertEqual(
            [t.value for t in RegistroAtendimento.TIPOS_OFERECIDOS],
            ['ATENDIMENTO ADMINISTRATIVO', 'ATENDIMENTO PSICOSSOCIAL'],
        )


class ExcluirAtendimentoTests(TestCase):
    """Só o administrador do sistema exclui, e só na unidade em uso."""

    def setUp(self):
        self.alfa = unidade_de_teste('CRAS Alfa')
        self.beta = unidade_de_teste('CRAS Beta')
        self.admin = Usuario.objects.create_superuser('chefe', password='x')
        self.coord = Usuario.objects.create_user('coord', password='x', unidade=self.alfa, cargo='COORDENADOR')
        self.hoje = timezone.localdate()
        self.registro = RegistroAtendimento.objects.create(unidade=self.alfa, nome='Ana Exemplo', data=self.hoje)
        self.url = reverse('atendimentos:excluir', args=[self.registro.pk])

    def entrar_como_admin_na(self, unidade):
        self.client.force_login(self.admin)
        self.client.post(reverse('unidades:trocar'), {'unidade': unidade.pk})

    def test_administrador_ve_o_botao_e_servidor_nao(self):
        self.entrar_como_admin_na(self.alfa)
        resp = self.client.get(reverse('atendimentos:lista'))
        self.assertContains(resp, self.url)
        self.assertContains(resp, 'data-confirmar="Excluir o atendimento de Ana Exemplo')  # janela, não o confirm() do navegador
        self.client.force_login(self.coord)
        resp = self.client.get(reverse('atendimentos:lista'))
        self.assertNotContains(resp, self.url)
        self.assertNotContains(resp, 'data-confirmar="Excluir')

    def test_administrador_exclui_e_volta_para_a_mesma_lista(self):
        self.entrar_como_admin_na(self.alfa)
        volta = f'{reverse("atendimentos:lista")}?data={self.hoje:%Y-%m-%d}&page=1'
        resp = self.client.post(self.url, {'volta': volta}, follow=True)
        self.assertRedirects(resp, volta)
        self.assertContains(resp, 'Atendimento de Ana Exemplo')
        self.assertContains(resp, 'excluído.')
        self.assertContains(resp, 'toast-app toast-sucesso')  # aviso temporário, não a faixa fixa
        self.assertFalse(RegistroAtendimento.objects.filter(pk=self.registro.pk).exists())

    def test_excluir_nao_mexe_na_triagem_da_pessoa(self):
        triagem = Atendimento.objects.create(unidade=self.alfa, nome='Ana Exemplo', status=Atendimento.Status.ATENDIDO)
        RegistroAtendimento.objects.filter(pk=self.registro.pk).update(atendimento_origem=triagem)
        self.entrar_como_admin_na(self.alfa)
        self.client.post(self.url)
        triagem.refresh_from_db()
        self.assertEqual(triagem.status, Atendimento.Status.ATENDIDO)

    def test_quem_apagou_fica_no_registro_do_admin(self):
        from django.contrib.admin.models import DELETION, LogEntry
        self.entrar_como_admin_na(self.alfa)
        self.client.post(self.url)
        entrada = LogEntry.objects.get()
        self.assertEqual((entrada.user, entrada.action_flag), (self.admin, DELETION))
        self.assertIn('Ana Exemplo', entrada.object_repr)
        self.assertIn('CRAS Alfa', entrada.change_message)

    def test_servidor_comum_nao_exclui_nem_com_o_endereco(self):
        self.client.force_login(self.coord)
        self.assertRedirects(self.client.post(self.url), reverse('inicio'))
        self.assertTrue(RegistroAtendimento.objects.filter(pk=self.registro.pk).exists())

    def test_nao_exclui_atendimento_de_outra_unidade(self):
        alheio = RegistroAtendimento.objects.create(unidade=self.beta, nome='Bia Alheia', data=self.hoje)
        self.entrar_como_admin_na(self.alfa)
        self.assertEqual(self.client.post(reverse('atendimentos:excluir', args=[alheio.pk])).status_code, 404)
        self.assertTrue(RegistroAtendimento.objects.filter(pk=alheio.pk).exists())

    def test_so_aceita_post(self):
        self.entrar_como_admin_na(self.alfa)
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.assertTrue(RegistroAtendimento.objects.filter(pk=self.registro.pk).exists())

    def test_endereco_de_volta_de_outro_site_e_ignorado(self):
        self.entrar_como_admin_na(self.alfa)
        resp = self.client.post(self.url, {'volta': 'https://site-malicioso.example/'})
        self.assertRedirects(resp, reverse('atendimentos:lista'))
