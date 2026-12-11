import tempfile
from datetime import date, datetime, time
from importlib import import_module
from io import StringIO
from pathlib import Path
from unittest import mock

import openpyxl
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from atendimentos.models import RegistroAtendimento
from certidoes.models import Certidao
from dsf.models import Dsf
from usuarios.models import Usuario
from unidades.testing import unidade_de_teste

from .models import Atendimento, listas_de_chamada, pode_atender, pode_liberar

S = Atendimento.Status


def criar_usuario(username, cargo=Usuario.Cargo.TECNICO_ADMINISTRATIVO, **extra):
    return Usuario.objects.create_user(username=username, password='x', unidade=unidade_de_teste(), cargo=cargo, **extra)


def reservar_e_concluir(client, pessoa, dados=None):
    """O que o servidor faz: clica em Atender (reserva) e depois conclui na página do atendimento."""
    client.post(reverse('triagem:atender', args=[pessoa.pk]))
    return client.post(
        reverse('triagem:concluir', args=[pessoa.pk]), dados or {'tipo_atendimento': 'ATENDIMENTO ADMINISTRATIVO'},
    )


def momento(dia, hora):
    return timezone.make_aware(datetime.combine(dia, hora))


class OrdemDaFilaTests(TestCase):
    """A1 e A2: fila em ordem de chegada e espera máxima de verdade."""

    def setUp(self):
        self.hoje = timezone.localdate()
        self.client.force_login(criar_usuario('tec'))

    def test_fila_em_ordem_de_chegada_com_espera_maxima_real(self):
        for nome, hora in (('Primeira', time(8, 0)), ('Segunda', time(8, 20)), ('Terceira', time(8, 45))):
            Atendimento.objects.create(unidade=unidade_de_teste(), nome=nome, hora_entrada=hora)
        with mock.patch('django.utils.timezone.localtime', return_value=momento(self.hoje, time(9, 0))):
            administrativo = listas_de_chamada(unidade_de_teste(), self.hoje)[0]
        self.assertEqual([i.nome for i in administrativo['itens']], ['Primeira', 'Segunda', 'Terceira'])
        self.assertEqual((administrativo['count'], administrativo['espera_max']), (3, 60))

    def test_sao_duas_filas_administrativa_e_psicossocial(self):
        Atendimento.objects.create(unidade=unidade_de_teste(), nome='Geral')
        Atendimento.objects.create(unidade=unidade_de_teste(), nome='Idoso', status=S.AGUARDANDO_60)
        Atendimento.objects.create(unidade=unidade_de_teste(), nome='Psico', status=S.AGUARDANDO_PSICO_80)
        Atendimento.objects.create(unidade=unidade_de_teste(), nome='Atendida', status=S.ATENDIDO)
        filas = listas_de_chamada(unidade_de_teste(), self.hoje)
        self.assertEqual([f['titulo'] for f in filas], ['Atendimento administrativo', 'Atendimento psicossocial'])
        self.assertEqual([[i.nome for i in f['itens']] for f in filas], [['Idoso', 'Geral'], ['Psico']])

        resp = self.client.get(reverse('inicio'))
        self.assertEqual([f['chave'] for f in resp.context['filas']], ['administrativo', 'psicossocial'])
        self.assertContains(resp, 'Atendimento psicossocial')

    def test_painel_mostra_os_proximos_5_da_fila(self):
        for n in range(7):
            Atendimento.objects.create(unidade=unidade_de_teste(), nome=f'P{n}')
        resp = self.client.get(reverse('inicio'))
        fila = resp.context['filas'][0]
        self.assertEqual(fila['count'], 7)
        self.assertEqual(resp.context['total_aguardando'], 7)
        self.assertEqual([i.numero for i in fila['itens']], [1, 2, 3, 4, 5])


class OrdemDeChamadaTests(TestCase):
    """Tela Filas: duas listas em linhas, 80+ -> demais prioritários -> geral, empate por chegada."""

    def setUp(self):
        self.hoje = timezone.localdate()
        chegadas = [
            ('Ana', S.AGUARDANDO),
            ('Bia', S.AGUARDANDO_60),
            ('Caio', S.AGUARDANDO_80),
            ('Duda', S.AGUARDANDO_PCD),
            ('Edu', S.REUNIAO),
            ('Fabio', S.AGUARDANDO_PSICO),
            ('Gil', S.AGUARDANDO_PSICO_80),
            ('Hugo', S.LIBRAS),
            ('Iris', S.AGUARDANDO_PSICO_GESTANTE),
            ('Juca', S.ATENDIDO),  # já atendido: não aparece
        ]
        for nome, status in chegadas:
            Atendimento.objects.create(unidade=unidade_de_teste(), nome=nome, status=status, cpf='52998224725')

    def nomes(self, listas):
        return {l['chave']: [i.nome for i in l['itens']] for l in listas}

    def test_ordem_de_chamada_separada_por_equipe(self):
        self.assertEqual(self.nomes(listas_de_chamada(unidade_de_teste(), self.hoje)), {
            'administrativo': ['Caio', 'Bia', 'Duda', 'Hugo', 'Ana', 'Edu'],
            'psicossocial': ['Gil', 'Iris', 'Fabio'],
        })

    def test_etiquetas(self):
        por_nome = {i.nome: i for l in listas_de_chamada(unidade_de_teste(), self.hoje) for i in l['itens']}
        self.assertEqual(por_nome['Caio'].etiqueta, '80+')
        self.assertEqual(por_nome['Iris'].etiqueta, 'Gestante / colo')
        self.assertIsNone(por_nome['Ana'].etiqueta)
        self.assertIsNone(por_nome['Fabio'].etiqueta)
        self.assertEqual(por_nome['Edu'].etiqueta, 'Reunião')
        self.assertFalse(por_nome['Edu'].prioritario)
        self.assertTrue(por_nome['Hugo'].prioritario)

    def test_tela_para_tecnico_bloqueia_so_o_psicossocial(self):
        self.client.force_login(criar_usuario('tec'))
        resp = self.client.get(reverse('triagem:filas'))
        listas = {l['chave']: l for l in resp.context['listas']}
        self.assertEqual([i.nome for i in listas['administrativo']['itens']][:2], ['Caio', 'Bia'])
        self.assertFalse(listas['administrativo']['sem_permissao'])
        self.assertTrue(listas['psicossocial']['sem_permissao'])
        caio = Atendimento.objects.get(nome='Caio')
        gil = Atendimento.objects.get(nome='Gil')
        self.assertContains(resp, f'action="{reverse("triagem:atender", args=[caio.pk])}"')
        self.assertNotContains(resp, f'action="{reverse("triagem:atender", args=[gil.pk])}"')

    def test_tela_para_psicologo_libera_as_duas_listas(self):
        self.client.force_login(criar_usuario('psi', cargo=Usuario.Cargo.PSICOLOGO))
        resp = self.client.get(reverse('triagem:filas'))
        self.assertFalse(any(l['sem_permissao'] for l in resp.context['listas']))

    def test_lista_vazia(self):
        Atendimento.objects.filter(status__in=[S.AGUARDANDO_PSICO, S.AGUARDANDO_PSICO_80,
                                                S.AGUARDANDO_PSICO_GESTANTE]).delete()
        self.client.force_login(criar_usuario('tec'))
        resp = self.client.get(reverse('triagem:filas'))
        self.assertContains(resp, 'Ninguém aguardando.')


class AtenderTests(TestCase):
    """Reservar e concluir: ninguém é atendido duas vezes e dois servidores não atendem a mesma pessoa."""

    def setUp(self):
        self.tec = criar_usuario('tec')
        self.psi = criar_usuario('psi', cargo=Usuario.Cargo.PSICOLOGO)
        self.coord = criar_usuario('coord', cargo=Usuario.Cargo.COORDENADOR)
        self.pessoa = Atendimento.objects.create(unidade=unidade_de_teste(), nome='Maria', cpf='52998224725')
        pk = self.pessoa.pk
        self.atender = reverse('triagem:atender', args=[pk])
        self.pagina = reverse('triagem:atendimento', args=[pk])
        self.concluir = reverse('triagem:concluir', args=[pk])
        self.devolver = reverse('triagem:devolver', args=[pk])
        self.dados = {'tipo_atendimento': 'ATENDIMENTO PSICOSSOCIAL', 'motivo': 'DMAE', 'observacoes': 'ok'}

    def reservar(self, usuario):
        self.client.force_login(usuario)
        return self.client.post(self.atender)

    def test_atender_reserva_a_pessoa_e_abre_a_pagina_do_atendimento(self):
        self.assertRedirects(self.reservar(self.tec), self.pagina)
        self.pessoa.refresh_from_db()
        self.assertEqual(self.pessoa.atendente, self.tec)
        self.assertIsNotNone(self.pessoa.iniciado_em)
        self.assertEqual(self.pessoa.status, S.AGUARDANDO)  # continua na fila, só reservada
        self.assertTrue(self.pessoa.em_atendimento)
        self.assertFalse(RegistroAtendimento.objects.exists())

    def test_pagina_mostra_a_pessoa_o_tipo_da_triagem_e_os_motivos_da_unidade(self):
        self.reservar(self.tec)
        resp = self.client.get(self.pagina)
        for trecho in ('Maria', '52998224725', 'Senha Nº', 'Concluir atendimento', 'Devolver à fila', 'value="DMAE"'):
            self.assertContains(resp, trecho)
        self.assertContains(resp, 'Atendimento administrativo')
        self.assertNotContains(resp, 'name="tipo_atendimento"')
        for ausente in ('<option value="ORIENTAÇÃO"', '<option value="OUTRO"', 'value="SEGUNDA VIA RG"', 'name="motivo" value="PSICOSSOCIAL"'):
            self.assertNotContains(resp, ausente)

    def test_formularios_disponiveis_independentemente_dos_motivos(self):
        self.reservar(self.tec)
        resp = self.client.get(self.pagina)
        for chave in ('certidoes', 'dmae', 'propao', 'cad_atualizacao', 'cad_novo'):
            self.assertContains(resp, f'data-formulario="{chave}"')
            self.assertContains(resp, f'aria-describedby="estado-formulario-{chave}"')
        self.assertNotContains(resp, 'Não preenchido')
        self.assertNotContains(resp, 'Abra os formulários necessários')
        self.assertNotContains(resp, 'data-formulario="dsf"')
        self.assertNotContains(resp, 'data-abrir-consulta')
        resp = self.client.get(reverse('triagem:formulario_atendimento', args=[self.pessoa.pk, 'cad_novo']))
        for texto in ('Campo 1:', 'Campo 2:', 'Campo 3:', 'Campo 4: observações',
                      'CONSULTA 08', 'Imprimir / Salvar em PDF', 'não são gravados no sistema'):
            self.assertContains(resp, texto)
        self.assertContains(resp, '<option selected>Cadastro Novo</option>')
        self.assertContains(resp, 'id="consulta-visita" aria-controls="consulta-campo-3"')
        self.assertContains(resp, 'id="consulta-campo-3" class="consulta-secao" hidden')
        self.assertEqual(resp['X-Frame-Options'], 'SAMEORIGIN')

    def test_fichas_do_atendimento_e_permissoes(self):
        self.reservar(self.tec)
        def url(tipo):
            return reverse('triagem:formulario_atendimento', args=[self.pessoa.pk, tipo])
        self.assertEqual(self.client.get(url('dsf')).status_code, 403)
        for tipo in ('certidoes', 'dmae', 'propao'):
            resp = self.client.get(url(tipo))
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp['X-Frame-Options'], 'SAMEORIGIN')
            self.assertContains(resp, 'value="Maria"')
        resp = self.client.post(url('certidoes'), {'data_solicitacao': '2026-11-05',
            'certidao_nascimento': 'on', 'de_quem': 'Outra pessoa', 'quem_solicitou': 'Maria'})
        self.assertContains(resp, 'Formulário salvo')
        self.assertEqual(Certidao.objects.get().atendimento_origem, self.pessoa)
        self.client.force_login(self.psi)
        self.assertEqual(self.client.get(url('certidoes')).status_code, 403)
        self.assertEqual(self.client.post(url('certidoes'), {}).status_code, 403)

    def test_certidao_e_fichas_ficam_ligadas_ao_atendido_do_atendimento(self):
        from pessoas.servicos import pessoa_do_cpf
        atendido = pessoa_do_cpf(self.pessoa.unidade, '52998224725', 'Maria')
        Atendimento.objects.filter(pk=self.pessoa.pk).update(pessoa=atendido)
        self.reservar(self.tec)
        url = reverse('triagem:formulario_atendimento', args=[self.pessoa.pk, 'certidoes'])
        # O CPF da ficha é da pessoa registrada (outra): quem vale é o atendido do atendimento.
        self.client.post(url, {'data_solicitacao': '2026-11-05', 'certidao_nascimento': 'on',
                               'de_quem': 'Outra pessoa', 'cpf': '11144477735', 'quem_solicitou': 'Maria'})
        self.assertEqual(Certidao.objects.get().pessoa, atendido)

    def test_ficha_sem_cpf_valido_usa_o_atendido_do_atendimento(self):
        from pessoas.servicos import pessoa_do_cpf
        atendido = pessoa_do_cpf(self.pessoa.unidade, '52998224725', 'Maria')
        Atendimento.objects.filter(pk=self.pessoa.pk).update(pessoa=atendido)
        self.reservar(self.psi)
        url = reverse('triagem:formulario_atendimento', args=[self.pessoa.pk, 'dsf'])
        vazio = {'membros-TOTAL_FORMS': '0', 'membros-INITIAL_FORMS': '0',
                 'membros-MIN_NUM_FORMS': '0', 'membros-MAX_NUM_FORMS': '1000'}
        self.client.post(url, {'data': '2026-11-26', 'nome': 'Maria', 'cpf': '', 'beneficio_solicitado': 'FRALDA', **vazio})
        self.assertEqual(Dsf.objects.get().pessoa, atendido)

    def test_confirmacoes_opcionais_sao_gravadas_e_validas(self):
        self.reservar(self.tec)
        self.client.post(self.concluir, {'formularios_preenchidos': ['dmae', 'cad_novo', 'dsf', 'inventado']})
        self.assertEqual(RegistroAtendimento.objects.get().formularios_preenchidos,
                         ['Cad-único (Novo Cadastro)'])

    def test_ficha_salva_aparece_concluida_e_e_gravada_ao_concluir(self):
        self.reservar(self.tec)
        url = reverse('triagem:formulario_atendimento', args=[self.pessoa.pk, 'certidoes'])
        self.client.post(url, {'data_solicitacao': '2026-11-05', 'certidao_nascimento': 'on',
                               'de_quem': 'Outra pessoa', 'quem_solicitou': 'Maria'})
        resp = self.client.get(self.pagina)
        self.assertContains(resp, 'class="formulario-item formulario-concluido" data-item-formulario="certidoes"')
        self.assertContains(resp, 'name="formularios_preenchidos" value="certidoes">')
        self.client.post(self.concluir, {})  # continua confirmado até depois de atualizar a página
        self.assertEqual(RegistroAtendimento.objects.get().formularios_preenchidos, ['Certidões'])

    def test_todas_as_fichas_salvam_vinculadas_ao_atendimento(self):
        from dmae.models import IsencaoDmae
        from propao.models import RequerimentoProPao

        self.reservar(self.psi)
        vazio = {'TOTAL_FORMS': '0', 'INITIAL_FORMS': '0', 'MIN_NUM_FORMS': '0', 'MAX_NUM_FORMS': '1000'}
        def tabelas(*prefixos):
            return {f'{p}-{campo}': valor for p in prefixos for campo, valor in vazio.items()}
        casos = (
            ('dsf', Dsf, {'beneficio_solicitado': 'FRALDA', **tabelas('membros')}),
            ('dmae', IsencaoDmae, {'solicitacao': 'PRIMEIRA', **tabelas('membros', 'evolucoes')}),
            ('propao', RequerimentoProPao, {'solicitacao': 'PRIMEIRA', **tabelas('pessoas', 'procedimentos')}),
        )
        for tipo, modelo, dados in casos:
            with self.subTest(tipo=tipo):
                url = reverse('triagem:formulario_atendimento', args=[self.pessoa.pk, tipo])
                self.assertContains(self.client.get(url), 'value="52998224725"')
                resp = self.client.post(url, {'data': '2026-11-26', 'nome': 'Maria', **dados})
                self.assertContains(resp, 'Formulário salvo')
                self.assertEqual(modelo.objects.get().atendimento_origem, self.pessoa)

    def test_pagina_de_pessoa_da_fila_psicossocial_vem_com_o_tipo_psicossocial(self):
        psico = Atendimento.objects.create(unidade=unidade_de_teste(), nome='João', status=S.AGUARDANDO_PSICO, cpf='52998224725')
        self.client.force_login(self.psi)
        self.client.post(reverse('triagem:atender', args=[psico.pk]))
        resp = self.client.get(reverse('triagem:atendimento', args=[psico.pk]))
        self.assertContains(resp, 'Atendimento psicossocial')
        self.assertNotContains(resp, 'name="tipo_atendimento"')

    def test_concluir_marca_atendido_e_cria_um_registro(self):
        self.reservar(self.tec)
        self.client.post(self.concluir, self.dados)
        self.pessoa.refresh_from_db()
        self.assertEqual(self.pessoa.status, S.ATENDIDO)
        self.assertEqual(self.pessoa.servidor1, self.tec)
        self.assertIsNotNone(self.pessoa.hora_atendimento)
        registro = RegistroAtendimento.objects.get()
        self.assertEqual(registro.atendimento_origem, self.pessoa)
        self.assertEqual(registro.responsavel, self.tec)
        self.assertEqual(registro.tipo_atendimento, 'ATENDIMENTO ADMINISTRATIVO')
        self.assertEqual(registro.motivo, 'DMAE')
        self.assertEqual(registro.hora_atendimento, self.pessoa.hora_atendimento)

    def test_segundo_servidor_nao_reserva_quem_ja_esta_em_atendimento(self):
        self.reservar(self.tec)
        self.client.force_login(self.psi)
        resp = self.client.post(self.atender, follow=True)
        self.assertContains(resp, 'tec já está atendendo Maria')
        self.pessoa.refresh_from_db()
        self.assertEqual(self.pessoa.atendente, self.tec)

    def test_quem_reservou_continua_de_onde_parou(self):
        self.reservar(self.tec)
        self.assertRedirects(self.client.post(self.atender), self.pagina)

    def test_corrida_na_reserva_so_um_servidor_leva(self):
        # O 2º servidor leu a pessoa sem atendente, mas o 1º reservou antes dele.
        obsoleto = Atendimento.objects.get(pk=self.pessoa.pk)
        Atendimento.objects.filter(pk=self.pessoa.pk).update(atendente=self.psi, iniciado_em=timezone.now())
        atual = Atendimento.objects.select_related('servidor1', 'atendente').get(pk=self.pessoa.pk)
        self.client.force_login(self.tec)
        with mock.patch('triagem.views._atendimento_da_unidade', side_effect=[obsoleto, atual]):
            resp = self.client.post(self.atender, follow=True)
        self.assertContains(resp, 'psi já está atendendo Maria')
        self.pessoa.refresh_from_db()
        self.assertEqual(self.pessoa.atendente, self.psi)

    def test_so_quem_reservou_e_o_administrador_abrem_a_pagina(self):
        self.reservar(self.tec)
        self.client.force_login(self.psi)
        self.assertRedirects(self.client.get(self.pagina), reverse('triagem:filas'))
        self.client.force_login(self.coord)
        self.assertRedirects(self.client.get(self.pagina), reverse('triagem:filas'))
        self.client.force_login(criar_usuario('root', cargo=None, is_superuser=True))
        self.assertEqual(self.client.get(self.pagina).status_code, 200)

    def test_pagina_sem_reserva_manda_clicar_em_atender(self):
        self.client.force_login(self.tec)
        resp = self.client.get(self.pagina, follow=True)
        self.assertRedirects(resp, reverse('triagem:filas'))
        self.assertContains(resp, 'Clique em Atender para começar')

    def test_so_quem_reservou_conclui(self):
        self.reservar(self.tec)
        self.client.force_login(self.psi)
        resp = self.client.post(self.concluir, self.dados, follow=True)
        self.assertContains(resp, 'não está mais com você')
        self.assertFalse(RegistroAtendimento.objects.exists())
        self.pessoa.refresh_from_db()
        self.assertEqual(self.pessoa.status, S.AGUARDANDO)

    def test_segundo_concluir_nao_duplica_nem_troca_o_servidor(self):
        self.reservar(self.tec)
        self.client.post(self.concluir, self.dados)
        self.client.force_login(self.psi)
        resp = self.client.post(self.concluir, self.dados, follow=True)
        self.assertEqual(RegistroAtendimento.objects.count(), 1)
        self.pessoa.refresh_from_db()
        self.assertEqual(self.pessoa.servidor1, self.tec)
        self.assertContains(resp, 'já foi atendido(a) por tec')

    def test_concluir_sem_reserva_nao_grava_nada(self):
        self.client.force_login(self.tec)
        self.client.post(self.concluir, self.dados)
        self.assertFalse(RegistroAtendimento.objects.exists())

    def test_devolver_solta_a_reserva_e_mantem_a_prioridade(self):
        idoso = Atendimento.objects.create(unidade=unidade_de_teste(), nome='Lia', status=S.AGUARDANDO_80, cpf='52998224725')
        self.client.force_login(self.tec)
        self.client.post(reverse('triagem:atender', args=[idoso.pk]))
        resp = self.client.post(reverse('triagem:devolver', args=[idoso.pk]), follow=True)
        self.assertContains(resp, 'Lia voltou para a fila')
        self.assertContains(resp, 'toast-app toast-sucesso')
        idoso.refresh_from_db()
        self.assertIsNone(idoso.atendente)
        self.assertIsNone(idoso.iniciado_em)
        self.assertEqual(idoso.status, S.AGUARDANDO_80)

    def test_devolver_de_outro_so_coordenador_e_administrador(self):
        self.reservar(self.tec)
        self.client.force_login(self.psi)
        resp = self.client.post(self.devolver, follow=True)
        self.assertContains(resp, 'Só quem está atendendo, o Coordenador ou o administrador')
        self.pessoa.refresh_from_db()
        self.assertEqual(self.pessoa.atendente, self.tec)

        self.client.force_login(self.coord)
        resp = self.client.post(self.devolver, follow=True)
        self.assertContains(resp, 'foi liberado(a): estava com tec')
        self.pessoa.refresh_from_db()
        self.assertIsNone(self.pessoa.atendente)

    def test_administrador_conclui_o_atendimento_reservado_por_outro(self):
        self.reservar(self.tec)
        root = criar_usuario('root', cargo=None, is_superuser=True)
        self.client.force_login(root)
        self.client.post(self.concluir, self.dados)
        self.pessoa.refresh_from_db()
        self.assertEqual((self.pessoa.status, self.pessoa.servidor1), (S.ATENDIDO, root))

    def test_tecnico_nao_atende_fila_psicossocial(self):
        psico = Atendimento.objects.create(unidade=unidade_de_teste(), nome='João', status=S.AGUARDANDO_PSICO)
        self.client.force_login(self.tec)
        self.client.post(reverse('triagem:atender', args=[psico.pk]))
        psico.refresh_from_db()
        self.assertEqual(psico.status, S.AGUARDANDO_PSICO)
        self.assertIsNone(psico.atendente)

    def test_tipo_concluido_vem_da_fila_mesmo_com_valor_enviado_diferente(self):
        casos = (
            (S.AGUARDANDO_80, 'ATENDIMENTO PSICOSSOCIAL', RegistroAtendimento.Tipo.ADMINISTRATIVO),
            (S.AGUARDANDO_PSICO_PCD, 'ATENDIMENTO ADMINISTRATIVO', RegistroAtendimento.Tipo.PSICOSSOCIAL),
            (S.LIBRAS_PSICO, None, RegistroAtendimento.Tipo.PSICOSSOCIAL),
        )
        self.client.force_login(self.psi)
        for status, enviado, esperado in casos:
            with self.subTest(status=status, enviado=enviado):
                pessoa = Atendimento.objects.create(unidade=unidade_de_teste(), nome='Pessoa', cpf='52998224725', status=status)
                dados = {'tipo_atendimento': enviado} if enviado else {}
                self.client.post(reverse('triagem:atender', args=[pessoa.pk]))
                self.client.post(reverse('triagem:concluir', args=[pessoa.pk]), dados)
                self.assertEqual(RegistroAtendimento.objects.get(atendimento_origem=pessoa).tipo_atendimento, esperado)

    def client_logado(self):
        self.client.force_login(self.tec)
        return self.client

    def test_pode_atender_e_pode_liberar(self):
        root = criar_usuario('root', cargo=None, is_superuser=True)
        self.assertFalse(pode_atender(root, S.ATENDIDO))
        self.assertFalse(pode_atender(self.psi, S.ATENDIDO_TRIAGEM))
        self.assertTrue(pode_atender(root, S.AGUARDANDO_PSICO))
        self.assertTrue(pode_atender(self.tec, S.AGUARDANDO_60))
        self.assertTrue(pode_atender(self.coord, S.AGUARDANDO_PSICO))  # Coordenador atende as duas filas
        self.assertFalse(pode_atender(self.tec, S.AGUARDANDO_PSICO))
        self.assertEqual([pode_liberar(u) for u in (root, self.coord, self.psi, self.tec)], [True, True, False, False])


class EmAtendimentoNasFilasTests(TestCase):
    """Quem está em atendimento fica na lista, mas não conta como aguardando."""

    def setUp(self):
        self.unidade = unidade_de_teste()
        self.hoje = timezone.localdate()
        self.tec = criar_usuario('tec')
        self.psi = criar_usuario('psi', cargo=Usuario.Cargo.PSICOLOGO)
        self.coord = criar_usuario('coord', cargo=Usuario.Cargo.COORDENADOR)
        self.maria = Atendimento.objects.create(unidade=self.unidade, nome='Maria', cpf='52998224725')
        self.joao = Atendimento.objects.create(unidade=self.unidade, nome='João', cpf='52998224725')
        self.ana = Atendimento.objects.create(unidade=self.unidade, nome='Ana', status=S.AGUARDANDO_60)
        Atendimento.objects.filter(pk=self.joao.pk).update(
            atendente=self.psi, iniciado_em=timezone.now() - timezone.timedelta(minutes=7),
        )

    def administrativa(self):
        return next(l for l in listas_de_chamada(self.unidade, self.hoje) if l['chave'] == 'administrativo')

    def test_fica_na_mesma_posicao_e_nao_conta_como_aguardando(self):
        fila = self.administrativa()
        self.assertEqual([(i.nome, i.posicao) for i in fila['itens']], [('Ana', 1), ('Maria', 2), ('João', None)])
        self.assertEqual((fila['count'], fila['em_atendimento']), (2, 1))

    def test_para_os_outros_mostra_quem_esta_atendendo_e_sem_botao(self):
        self.client.force_login(self.tec)
        resp = self.client.get(reverse('triagem:filas'))
        self.assertContains(resp, 'Em atendimento')
        self.assertContains(resp, 'psi · há 7 min')
        self.assertContains(resp, '2 aguardando · 1 em atendimento')
        self.assertNotContains(resp, f'action="{reverse("triagem:atender", args=[self.joao.pk])}"')
        self.assertContains(resp, f'action="{reverse("triagem:atender", args=[self.maria.pk])}"')
        self.assertNotContains(resp, 'Liberar')  # servidor comum não libera

    def test_para_quem_esta_atendendo_o_botao_vira_continuar(self):
        self.client.force_login(self.psi)
        resp = self.client.get(reverse('triagem:filas'))
        self.assertContains(resp, f'href="{reverse("triagem:atendimento", args=[self.joao.pk])}"')
        self.assertContains(resp, 'Continuar')
        self.assertNotContains(resp, 'psi · há')

    def test_coordenador_ve_o_botao_liberar(self):
        self.client.force_login(self.coord)
        resp = self.client.get(reverse('triagem:filas'))
        self.assertContains(resp, f'action="{reverse("triagem:devolver", args=[self.joao.pk])}"')
        self.assertContains(resp, 'Liberar')

    def test_a_tela_atualizada_mostra_a_reserva_dos_outros(self):
        self.client.force_login(self.tec)
        url = reverse('triagem:filas_atualizar')
        antes = self.client.get(url, {'unidade': self.unidade.pk}).json()
        self.assertIn('psi · há', antes['html'])
        Atendimento.objects.filter(pk=self.maria.pk).update(atendente=self.coord, iniciado_em=timezone.now())
        depois = self.client.get(url, {'unidade': self.unidade.pk, 'versao': antes['versao']}).json()
        self.assertNotEqual(depois['versao'], antes['versao'])
        self.assertIn('coord · há', depois['html'])

    def test_painel_nao_conta_em_atendimento_como_aguardando(self):
        self.client.force_login(self.tec)
        painel = self.client.get(reverse('inicio')).context
        self.assertEqual((painel['total_aguardando'], painel['em_atendimento']), (2, 1))
        self.assertEqual(painel['total_hoje'], 3)
        self.assertContains(self.client.get(reverse('inicio')), '<strong>1</strong> em atendimento')

    def test_controle_mostra_quem_esta_em_atendimento(self):
        self.client.force_login(self.tec)
        self.assertContains(self.client.get(reverse('triagem:controle')), 'Em atendimento · psi')

    def test_tap_continua_contando_quem_esta_em_atendimento(self):
        self.client.force_login(self.tec)
        self.assertEqual(self.client.get(reverse('tap:mensal')).context['total'], 3)


class NumeracaoTests(TestCase):
    """A5: número da senha sequencial e único por dia."""

    def setUp(self):
        self.dia = date(2026, 1, 5)

    def test_numero_sequencial_por_dia(self):
        a = Atendimento.objects.create(unidade=unidade_de_teste(), nome='A', data=self.dia)
        b = Atendimento.objects.create(unidade=unidade_de_teste(), nome='B', data=self.dia)
        c = Atendimento.objects.create(unidade=unidade_de_teste(), nome='C', data=date(2026, 1, 6))
        self.assertEqual((a.numero, b.numero, c.numero), (1, 2, 1))

    def test_banco_recusa_numero_repetido_no_mesmo_dia(self):
        Atendimento.objects.create(unidade=unidade_de_teste(), nome='A', data=self.dia, numero=1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Atendimento.objects.create(unidade=unidade_de_teste(), nome='B', data=self.dia, numero=1)

    def test_colisao_de_numero_tenta_o_proximo(self):
        Atendimento.objects.create(unidade=unidade_de_teste(), nome='A', data=self.dia)
        novo = Atendimento(unidade=unidade_de_teste(), nome='B', data=self.dia)
        # Simula a corrida: o cálculo devolve um número que outra triagem acabou de usar.
        with mock.patch.object(Atendimento, '_proximo_numero', side_effect=[1, 2]):
            novo.save()
        self.assertEqual(novo.numero, 2)
        self.assertEqual(Atendimento.objects.filter(data=self.dia).count(), 2)


class HoraEntradaTests(TestCase):
    """A4: hora de entrada informada não é mais sobrescrita."""

    def test_hora_informada_e_preservada(self):
        a = Atendimento.objects.create(unidade=unidade_de_teste(), nome='A', hora_entrada=time(7, 45))
        a.refresh_from_db()
        self.assertEqual(a.hora_entrada, time(7, 45))

    def test_sem_hora_informada_usa_a_hora_atual(self):
        agora = momento(timezone.localdate(), time(10, 30))
        with mock.patch('django.utils.timezone.localtime', return_value=agora):
            a = Atendimento.objects.create(unidade=unidade_de_teste(), nome='A')
        self.assertEqual(a.hora_entrada, time(10, 30))


class ImportarPlanilhaTests(TestCase):
    """A4/A6 na importação + trava contra reimportação."""

    def setUp(self):
        pasta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(pasta.cleanup)
        unidade_de_teste()
        self.caminho = str(Path(pasta.name) / 'planilha.xlsx')
        self._montar_planilha(self.caminho)

    @staticmethod
    def _montar_planilha(caminho):
        wb = openpyxl.Workbook()
        wb.remove(wb.active)

        adm = wb.create_sheet('1S2024 ATENDIMENTO ADMINISTRATI')
        adm.append(['NOME', 'DATA NASC.', 'CPF', 'BAIRRO', 'TELEFONE', 'DATA ATENDIMENTO', 'MOTIVO'])
        adm.append(['ANA', datetime(1970, 1, 1), '111', 'CENTRO', '9999', datetime(2024, 3, 1), 'DMAE'])

        ctl = wb.create_sheet('CONTROLE DE ATENDIMENTOS DIÁRIO')
        ctl.append(['CONTROLE DE ATENDIMENTOS DIÁRIO'])
        ctl.append(['NÚMERO', 'DATA', 'NOME', 'CPF', 'HORA ENTRADA', 'HORA ATENDIMENTO', 'STATUS DO ATENDIMENTO'])
        ctl.append([1, datetime(2025, 3, 10), 'BRUNO', '222', time(8, 15), time(9, 0), 'ATENDIDO'])
        ctl.append([2, None, 'SEM DATA', '333', time(8, 30), None, None])
        ctl.append([3, datetime(2025, 3, 10), None, None, None, None, None])

        reg = wb.create_sheet('REGISTRO DE ATENDIMENTOS')
        reg.append(['DATA', 'NOME', 'CPF', 'HORA ENTRADA', 'HORA ATENDIMENTO', 'TIPO'])
        reg.append([datetime(2025, 3, 10), 'BRUNO', '222', time(8, 15), time(9, 0), 'ORIENTAÇÃO',
                    'DMAE', None, None, None, 'PATRICIA', ''])
        reg.append([datetime(2025, 3, 10), None, None, None, None, 'ATENDIMENTO PSICOSSOCIAL',
                    'ORIENTÇÕES BPC', None, None, None, 'PATRICIA', ''])

        tap = wb.create_sheet('2026 TAP MENSAL')
        tap.append([datetime(2026, 1, 1)])
        tap.append(['DIA', 'TAP DIÁRIO'])
        tap.append([1, 12])

        wb.save(caminho)

    def importar(self, **opcoes):
        opcoes.setdefault('unidade', 'CRAS Teste')
        call_command('importar_planilha', arquivo=self.caminho, stdout=StringIO(), **opcoes)

    def test_importa_sem_jogar_ninguem_na_fila_de_hoje_e_preserva_horas(self):
        self.importar()
        self.assertFalse(Atendimento.objects.filter(data=timezone.localdate()).exists())
        bruno = Atendimento.objects.get()
        self.assertEqual(bruno.nome, 'BRUNO')
        self.assertEqual(bruno.data, date(2025, 3, 10))
        self.assertEqual(bruno.hora_entrada, time(8, 15))
        self.assertEqual(bruno.hora_atendimento, time(9, 0))

        registro = RegistroAtendimento.objects.get()  # a linha sem nome foi ignorada
        self.assertEqual(registro.nome, 'BRUNO')
        self.assertEqual(registro.hora_entrada, time(8, 15))


    def test_aba_do_historico_administrativo_nao_e_importada(self):
        saida = StringIO()
        call_command('importar_planilha', arquivo=self.caminho, unidade='CRAS Teste', stdout=saida)
        self.assertNotIn('1S2024', saida.getvalue())
        for modelo in (Atendimento, RegistroAtendimento):
            self.assertFalse(modelo.objects.filter(nome='ANA').exists())  # só existe naquela aba

    def test_reimportar_sem_forcar_e_bloqueado(self):
        self.importar()
        with self.assertRaisesMessage(CommandError, 'pode DUPLICAR'):
            self.importar()
        self.assertEqual(Atendimento.objects.count(), 1)

        self.importar(forcar=True)
        self.assertEqual(Atendimento.objects.count(), 2)

    def test_unidade_precisa_existir(self):
        with self.assertRaisesMessage(CommandError, 'Unidade "CRAS Inexistente" não encontrada'):
            self.importar(unidade='CRAS Inexistente')
        self.assertFalse(Atendimento.objects.exists())

    def test_cada_unidade_recebe_a_sua_planilha(self):
        outra = unidade_de_teste('CRAS Outro')
        self.importar()
        self.importar(unidade='cras outro')  # a trava vale por unidade
        self.assertEqual(Atendimento.objects.da_unidade(outra).count(), 1)
        self.assertEqual(Atendimento.objects.da_unidade(unidade_de_teste()).count(), 1)

    def test_banco_em_uso_nao_recebe_a_planilha_sem_forcar(self):
        Certidao.objects.create(unidade=unidade_de_teste(), data_solicitacao=date(2026, 11, 5), quem_solicitou='Bia', de_quem='Ana')
        with self.assertRaisesMessage(CommandError, 'já tem 1 registros'):
            self.importar()
        self.assertFalse(Atendimento.objects.exists())

    def _planilha_completa(self):
        """Planilha como a atual do CRAS Morumbi: motivos em várias colunas, Certidões e DSF."""
        wb = openpyxl.load_workbook(self.caminho)
        reg = wb['REGISTRO DE ATENDIMENTOS']
        reg.append([datetime(2026, 11, 20), 'CARLA', '444', time(10, 0), None, 'ATENDIMENTO ADMINISTRATIVO',
                    'ATUALIZAÇÃO DE CADASTRO', 'CARTEIRINHA DO IDOSO', None, None, 'NICOLLI', ''])

        cert = wb.create_sheet('CERTIDÕES')
        cert.append(['DATA SOLICITAÇÃO', 'QUEM SOLICITOU', 'DE QUEM', 'TELEFONE', 'SERVIDOR', 'CIDADE',
                     'DATA RECEBIMENTO', 'NOME DO CONTATO', 'CONTATO EM:', 'DATA ENTREGA', 'ENTREGUE PARA:'])
        cert.append([None] * 11)  # a planilha real tem a linha 2 em branco
        cert.append([datetime(2026, 1, 5), 'DORA', 'DO MESMO', 34999990000.0, 'GUSTAVO', 'UBERLANDIA-MG',
                     '12/02/2026', datetime(2026, 2, 13), 'TELEFONE', 'ENTREGUE PARA A MÃE EM 20/02/2026', None])
        cert.append(['05/01//2026', 'EDU', 'FILHO', None, 'NICOLLI', 'ARAGUARI', None, None, None, None, None])
        cert.append(['SEM DATA', 'FABI', 'DELA', None, None, None, None, None, None, None, None])

        dsf = wb.create_sheet('DSF CONCLUÍDO')
        dsf.append(['DSF CONCLUÍDO'])
        dsf.append(['NOME', 'BENEFÍCIO SOLICITADO', 'DATA', 'DEFERIDO/ INDEFERIDO', 'TÉCNICO RESPONSÁVEL'])
        dsf.append(['GABI', 'CESTA BÁSICA - DSF', datetime(2026, 11, 3), 'DEFERIDO', 'PATRICIA'])
        dsf.append(['HELO', 'CESTA BÁSICA - DSF', datetime(2026, 11, 4), None, 'ALESSANDRA'])
        wb.save(self.caminho)

    def test_motivos_das_varias_colunas_viram_lista(self):
        self._planilha_completa()
        self.importar()
        carla = RegistroAtendimento.objects.get(nome='CARLA')
        self.assertEqual(carla.motivos, ['ATUALIZAÇÃO DE CADASTRO', 'CARTEIRINHA DO IDOSO'])
        self.assertEqual(carla.responsavel_nome, 'NICOLLI')

    def test_certidoes_sem_perder_o_texto_das_colunas_de_data(self):
        self._planilha_completa()
        self.importar()
        self.assertEqual(Certidao.objects.count(), 2)  # a linha sem data de solicitação foi ignorada

        dora = Certidao.objects.get(quem_solicitou='DORA')
        self.assertEqual(dora.data_solicitacao, date(2026, 1, 5))
        self.assertEqual(dora.data_recebimento, date(2026, 2, 12))  # texto que é só uma data
        self.assertEqual(dora.data_entrega, date(2026, 2, 20))      # data achada dentro do texto
        self.assertIn('ENTREGUE PARA A MÃE EM 20/02/2026', dora.observacoes)
        self.assertNotIn('Data do recebimento', dora.observacoes)  # era só a data: nada a guardar
        self.assertEqual(dora.nome_contato, '13/02/2026')           # data digitada na coluna de nome
        self.assertEqual((dora.telefone, dora.servidor_nome), ('34999990000', 'GUSTAVO'))

        edu = Certidao.objects.get(quem_solicitou='EDU')
        self.assertEqual(edu.data_solicitacao, date(2026, 1, 5))   # "05/01//2026"
        self.assertIsNone(edu.data_entrega)                         # continua pendente

    def test_dsf_com_beneficio_padronizado_e_sem_inventar_resultado(self):
        self._planilha_completa()
        self.importar()
        gabi, helo = Dsf.objects.order_by('data')
        self.assertEqual((gabi.beneficio_solicitado, gabi.resultado, gabi.tecnico_nome),
                         (Dsf.Beneficio.CESTA_BASICA, 'DEFERIDO', 'PATRICIA'))
        self.assertEqual(helo.resultado, '')

    def test_falha_no_meio_nao_deixa_importacao_pela_metade(self):
        self._planilha_completa()
        with mock.patch.object(Dsf.objects, 'create', side_effect=RuntimeError('falhou')):
            with self.assertRaises(RuntimeError):
                self.importar()
        self.assertEqual(Atendimento.objects.count(), 0)
        self.assertEqual(Certidao.objects.count(), 0)


class AtualizacaoDasFilasTests(TestCase):
    """As telas Filas, Painel e Controle se atualizam sozinhas: o servidor só manda HTML se algo mudou."""

    def setUp(self):
        self.unidade = unidade_de_teste()
        self.tec = criar_usuario('tec')
        self.client.force_login(self.tec)
        self.url = reverse('triagem:filas_atualizar')

    def consultar(self, url=None, **parametros):
        parametros.setdefault('unidade', self.unidade.pk)
        resp = self.client.get(url or self.url, parametros)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Cache-Control'], 'no-store')
        return resp.json()

    def test_pagina_entrega_o_endereco_a_versao_e_a_unidade(self):
        Atendimento.objects.create(unidade=self.unidade, nome='Maria')
        resp = self.client.get(reverse('triagem:filas'))
        self.assertContains(resp, f'data-atualizar="{self.url}"')
        self.assertContains(resp, f'data-versao="{resp.context["versao"]}"')
        self.assertContains(resp, f'data-unidade="{self.unidade.pk}"')
        self.assertContains(resp, 'cras/js/atualizar.js')
        self.assertEqual(self.consultar()['versao'], resp.context['versao'])

    def test_sem_mudanca_nao_manda_html(self):
        Atendimento.objects.create(unidade=self.unidade, nome='Maria')
        primeira = self.consultar()
        self.assertIn('Maria', primeira['html'])
        igual = self.consultar(versao=primeira['versao'])
        self.assertEqual(igual, {'versao': primeira['versao']})

    def test_quem_chega_e_quem_sai_da_fila_mudam_a_versao(self):
        maria = Atendimento.objects.create(unidade=self.unidade, nome='Maria', cpf='52998224725')
        antes = self.consultar()
        Atendimento.objects.create(unidade=self.unidade, nome='João', status=S.AGUARDANDO_80)
        com_joao = self.consultar(versao=antes['versao'])
        self.assertNotEqual(com_joao['versao'], antes['versao'])
        self.assertLess(com_joao['html'].index('João'), com_joao['html'].index('Maria'))  # 80+ vai na frente

        reservar_e_concluir(self.client, maria)
        sem_maria = self.consultar(versao=com_joao['versao'])
        self.assertNotIn('Maria', sem_maria['html'])
        self.assertNotEqual(sem_maria['versao'], com_joao['versao'])

    def test_unidade_diferente_da_da_pagina_manda_recarregar(self):
        self.assertEqual(self.consultar(unidade=self.unidade.pk + 1), {'recarregar': True})
        self.assertEqual(self.client.get(self.url).json(), {'recarregar': True})  # sem informar a unidade

    def test_exige_login(self):
        self.client.logout()
        for nome in ('triagem:filas_atualizar', 'triagem:controle_atualizar', 'indicadores'):
            self.assertEqual(self.client.get(reverse(nome)).status_code, 302)

    def test_botao_atender_so_aparece_para_quem_pode(self):
        Atendimento.objects.create(unidade=self.unidade, nome='Psi', status=S.AGUARDANDO_PSICO, cpf='52998224725')
        psico = Atendimento.objects.get(nome='Psi')
        botao = reverse('triagem:atender', args=[psico.pk])
        self.assertNotIn(botao, self.consultar()['html'])  # o Administrativo não atende a psicossocial
        self.client.force_login(criar_usuario('psi', cargo=Usuario.Cargo.PSICOLOGO))
        self.assertIn(botao, self.consultar()['html'])

    def test_controle_so_atualiza_sozinho_no_dia_de_hoje(self):
        hoje = timezone.localdate()
        Atendimento.objects.create(unidade=self.unidade, nome='Maria')
        pagina = self.client.get(reverse('triagem:controle'))
        self.assertContains(pagina, 'data-atualizar="')
        self.assertContains(pagina, f'?data={hoje:%Y-%m-%d}')
        antigo = self.client.get(reverse('triagem:controle'), {'data': '2026-01-05'})
        self.assertNotContains(antigo, 'data-atualizar')

    def test_controle_muda_a_versao_quando_a_pessoa_e_atendida(self):
        maria = Atendimento.objects.create(unidade=self.unidade, nome='Maria', cpf='52998224725')
        url = reverse('triagem:controle_atualizar')
        antes = self.consultar(url, data=f'{timezone.localdate():%Y-%m-%d}')
        self.assertIn('Maria', antes['html'])
        reservar_e_concluir(self.client, maria)
        depois = self.consultar(url, data=f'{timezone.localdate():%Y-%m-%d}', versao=antes['versao'])
        self.assertNotEqual(depois['versao'], antes['versao'])
        self.assertIn('ATENDIDO', depois['html'])

    def test_indicadores_do_painel(self):
        Atendimento.objects.create(unidade=self.unidade, nome='Maria')
        url = reverse('indicadores')
        antes = self.consultar(url)
        self.assertIn('Aguardando atendimento', antes['html'])
        Atendimento.objects.create(unidade=self.unidade, nome='João')
        depois = self.consultar(url, versao=antes['versao'])
        self.assertNotEqual(depois['versao'], antes['versao'])
        painel = self.client.get(reverse('inicio'))
        self.assertContains(painel, f'data-atualizar="{url}"')
        self.assertContains(painel, 'id="indicadores"')


class DemoTriagensTests(TestCase):
    def demo(self, *args, **opcoes):
        call_command('demo_triagens', *args, stdout=StringIO(), **opcoes)

    def test_com_duas_unidades_exige_o_nome_e_nao_mistura(self):
        alfa, beta = unidade_de_teste('CRAS Alfa'), unidade_de_teste('CRAS Beta')
        with self.assertRaisesMessage(CommandError, 'Informe a unidade'):
            self.demo()
        self.demo(unidade='CRAS Alfa')
        self.demo(unidade='CRAS Beta')
        for unidade in (alfa, beta):
            self.assertGreater(Atendimento.objects.da_unidade(unidade).count(), 500)
            servidores = Atendimento.objects.da_unidade(unidade).values_list('servidor_triagem__unidade', flat=True)
            self.assertEqual(set(servidores), {unidade.pk})
        self.demo('--remover', unidade='CRAS Alfa')
        self.assertFalse(Atendimento.objects.da_unidade(alfa).exists())
        self.assertTrue(Atendimento.objects.da_unidade(beta).exists())
        self.assertEqual(Usuario.objects.filter(username__startswith='demo_').count(), 7)

    def test_cria_a_demonstracao_e_remove_sem_tocar_nos_dados_reais(self):
        servidor = criar_usuario('real')
        real = Atendimento.objects.create(unidade=unidade_de_teste(), nome='Pessoa real', servidor_triagem=servidor)
        RegistroAtendimento.objects.create(unidade=unidade_de_teste(), nome='Pessoa real', responsavel=servidor, atendimento_origem=real)

        self.demo()
        hoje = timezone.localdate()
        demo = Atendimento.objects.filter(servidor_triagem__username__startswith='demo_')
        self.assertGreater(demo.filter(data__lt=hoje).count(), 500)
        self.assertTrue(any(f["count"] for f in listas_de_chamada(unidade_de_teste(), hoje)), "hoje deveria ter gente na fila")
        # Os números de senha de hoje continuam depois da triagem real.
        self.assertFalse(demo.filter(data=hoje, numero=real.numero).exists())
        # Todo atendido tem o seu registro de atendimento ligado à triagem.
        atendidos = demo.filter(status=S.ATENDIDO)
        self.assertEqual(
            RegistroAtendimento.objects.filter(atendimento_origem__in=atendidos).count(), atendidos.count()
        )
        self.assertFalse(Usuario.objects.get(username=f'demo_helena_{unidade_de_teste().pk}').has_usable_password())

        self.demo()  # rodar de novo substitui, não duplica
        self.assertEqual(Usuario.objects.filter(username__startswith='demo_').count(), 7)

        self.demo('--remover')
        self.assertEqual(list(Atendimento.objects.all()), [real])
        self.assertEqual(RegistroAtendimento.objects.get().atendimento_origem, real)
        self.assertEqual(list(Usuario.objects.values_list('username', flat=True)), ['real'])


class TriagemFilaEPrioridadeTests(TestCase):
    """A triagem pergunta a fila e a prioridade; o status guardado é a combinação das duas."""

    def setUp(self):
        self.client.force_login(criar_usuario('tec'))
        self.url = reverse('triagem:registrar')

    def registrar(self, **dados):
        return self.client.post(self.url, {'nome': 'Ana', 'cpf': '52998224725', **dados}, follow=True)

    def test_fila_e_prioridade_viram_o_status_da_planilha(self):
        casos = [
            ('ADMINISTRATIVO', '', S.AGUARDANDO),
            ('PSICOSSOCIAL', '', S.AGUARDANDO_PSICO),
            ('ADMINISTRATIVO', '80+', S.AGUARDANDO_80),
            ('PSICOSSOCIAL', '60+', S.AGUARDANDO_PSICO_60),
            ('PSICOSSOCIAL', 'GESTANTE', S.AGUARDANDO_PSICO_GESTANTE),
            ('ADMINISTRATIVO', 'LIBRAS', S.LIBRAS),
            ('PSICOSSOCIAL', 'LIBRAS', S.LIBRAS_PSICO),
        ]
        for fila, prioridade, esperado in casos:
            with self.subTest(fila=fila, prioridade=prioridade):
                self.registrar(tipo_fila=fila, prioridade=prioridade)
                self.assertEqual(Atendimento.objects.latest('id').status, esperado)

    def test_mensagem_informa_a_senha_e_a_fila(self):
        resp = self.registrar(tipo_fila='PSICOSSOCIAL', prioridade='PCD')
        self.assertContains(resp, 'Senha Nº 1: Ana entrou na fila de atendimento psicossocial (PcD).')

    def test_rotulo_da_caixa_de_orientacao_na_triagem(self):
        self.client.force_login(Usuario.objects.create_user('recepcao', password='x', unidade=unidade_de_teste()))
        resp = self.client.get(reverse('triagem:registrar'))
        self.assertContains(resp, 'Orientações Realizadas na triagem (não entra na fila)')
        self.assertNotContains(resp, 'Resolvido na própria triagem')

    def test_resolvido_na_triagem_nao_entra_em_fila(self):
        self.registrar(tipo_fila='ADMINISTRATIVO', prioridade='60+', resolvido_na_triagem='on')
        self.assertEqual(Atendimento.objects.get().status, S.ATENDIDO_TRIAGEM)

    def test_fila_e_obrigatoria_e_prioridade_invalida_e_recusada(self):
        self.registrar(prioridade='60+')
        self.registrar(tipo_fila='ADMINISTRATIVO', prioridade='VIP')
        self.assertFalse(Atendimento.objects.exists())


class MotivosNoAtendimentoTests(TestCase):
    def setUp(self):
        self.client.force_login(criar_usuario('tec'))
        self.pessoa = Atendimento.objects.create(unidade=unidade_de_teste(), nome='Maria', cpf='52998224725')

    def test_concluir_aceita_varios_motivos_na_ordem_da_lista(self):
        reservar_e_concluir(self.client, self.pessoa, {
            'tipo_atendimento': 'ATENDIMENTO ADMINISTRATIVO',
            'motivo': ['SOLICITAÇÃO DE CESTA BÁSICA', 'INVENTADO', 'ATUALIZAÇÃO CADASTRAL - CADÚNICO'],
        })
        registro = RegistroAtendimento.objects.get()
        self.assertEqual(registro.motivo, 'ATUALIZAÇÃO CADASTRAL - CADÚNICO; SOLICITAÇÃO DE CESTA BÁSICA')
        self.assertEqual(registro.motivos, ['ATUALIZAÇÃO CADASTRAL - CADÚNICO', 'SOLICITAÇÃO DE CESTA BÁSICA'])

    def test_pagina_do_atendimento_tem_os_motivos_da_lista_inicial(self):
        self.client.post(reverse('triagem:atender', args=[self.pessoa.pk]))
        html = self.client.get(reverse('triagem:atendimento', args=[self.pessoa.pk])).content.decode()
        for motivo in ('ORIENTAÇÕES PASSE LIVRE', 'PRÓ-PÃO', 'SOLICITAÇÃO DE CESTA BÁSICA', 'ORIENTAÇÃO BPC'):
            self.assertIn(f'name="motivo" value="{motivo}"', html)
        self.assertNotIn('value="CESTA BÁSICA"', html)

    def test_migracao_renomeia_so_o_item_exato(self):
        migracao = import_module('atendimentos.migrations.0005_renomeia_motivo_cesta_basica')
        trocar = migracao.trocar_item
        self.assertEqual(trocar('DMAE; CESTA BÁSICA', migracao.ANTIGO, migracao.NOVO),
                         'DMAE; SOLICITAÇÃO DE CESTA BÁSICA')
        self.assertEqual(trocar('SOLICITAÇÃO DE CESTA BÁSICA', migracao.ANTIGO, migracao.NOVO),
                         'SOLICITAÇÃO DE CESTA BÁSICA')  # já estava com o nome novo: não duplica
        self.assertEqual(trocar('DMAE', migracao.ANTIGO, migracao.NOVO), 'DMAE')
