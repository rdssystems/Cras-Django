from django.conf import settings
from django.db import models
from django.utils import timezone

from unidades.models import ModeloDaUnidade


class RegistroAtendimento(ModeloDaUnidade):
    class Tipo(models.TextChoices):
        PSICOSSOCIAL = 'ATENDIMENTO PSICOSSOCIAL', 'ATENDIMENTO PSICOSSOCIAL'
        ADMINISTRATIVO = 'ATENDIMENTO ADMINISTRATIVO', 'ATENDIMENTO ADMINISTRATIVO'
        ORIENTACAO = 'ORIENTAÇÃO', 'ORIENTAÇÃO'
        OUTRO = 'OUTRO', 'OUTRO'

    # Só estes dois tipos são oferecidos ao atender (04/12/2026). ORIENTAÇÃO e OUTRO continuam em `Tipo`
    # apenas para exibir os registros antigos.
    TIPOS_OFERECIDOS = (Tipo.ADMINISTRATIVO, Tipo.PSICOSSOCIAL)

    # Lista inicial de motivos de cada unidade (depois, o administrador do sistema edita pela tela).
    MOTIVOS_PADRAO = [
        'ATUALIZAÇÃO CADASTRAL - CADÚNICO',
        'CADASTRO NOVO - CADÚNICO',
        'DMAE',
        'CERTIDÃO DE NASCIMENTO',
        'ORIENTAÇÃO',
        'CERTIDÃO DE CASAMENTO',
        'FOLHA RESUMO',
        'SOLICITAÇÃO DE CESTA BÁSICA',  # era "CESTA BÁSICA" (renomeado em 26/11/2026, migração 0005)
        'CERTIDÃO DE ÓBITO',
        'ORIENTAÇÃO BPC',
        'CARTEIRINHA DO IDOSO',
        'ORIENTAÇÕES PASSE LIVRE',
        'SOLICITAÇÃO DE CADASTRO EM DOMICÍLIO',
        'PRÓ-PÃO',
        'OUTRO',  # sempre por último
    ]

    data = models.DateField('Data', default=timezone.localdate)
    nome = models.CharField('Nome', max_length=200)
    cpf = models.CharField('CPF', max_length=20, blank=True)
    hora_entrada = models.TimeField('Hora entrada', null=True, blank=True)
    hora_atendimento = models.TimeField('Hora atendimento', null=True, blank=True)
    tipo_atendimento = models.CharField('Tipo de atendimento', max_length=40, choices=Tipo.choices, default=Tipo.ADMINISTRATIVO)
    # Um ou mais motivos (múltipla escolha no "Atender"), separados por SEPARADOR_MOTIVOS.
    motivo = models.CharField('Motivo do atendimento', max_length=300, blank=True)
    responsavel = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='Responsável pelo atendimento',
        on_delete=models.SET_NULL, null=True, blank=True, related_name='registros_atendimento'
    )
    responsavel_legado = models.CharField('Responsável (histórico)', max_length=200, blank=True)
    pessoa = models.ForeignKey(
        'pessoas.Pessoa', verbose_name='Atendido', on_delete=models.SET_NULL, null=True, blank=True,
        editable=False,
    )
    observacoes = models.TextField('Observações/Pendências', blank=True)
    atendimento_origem = models.ForeignKey(
        'triagem.Atendimento', verbose_name='Atendimento origem (triagem)',
        on_delete=models.SET_NULL, null=True, blank=True, related_name='registros'
    )
    formularios_preenchidos = models.JSONField('Formul?rios confirmados', default=list, blank=True)
    criado_em = models.DateTimeField('Criado em', auto_now_add=True)

    class Meta:
        ordering = ['-data', '-id']
        verbose_name = 'Registro de Atendimento'
        verbose_name_plural = 'Registro de Atendimentos'

    def __str__(self):
        return f'{self.data} - {self.nome} ({self.tipo_atendimento})'

    SEPARADOR_MOTIVOS = '; '

    @classmethod
    def juntar_motivos(cls, escolhidos, validos):
        """Só aceita motivos da lista da unidade (`validos`), na ordem dela; a ordem dos cliques não importa."""
        escolhidos = set(escolhidos)
        return cls.SEPARADOR_MOTIVOS.join(m for m in validos if m in escolhidos)

    @property
    def motivos(self):
        partes = (self.motivo or '').split(self.SEPARADOR_MOTIVOS.strip())
        return [m.strip() for m in partes if m.strip()]

    @property
    def responsavel_nome(self):
        return str(self.responsavel) if self.responsavel_id else self.responsavel_legado

    @property
    def responsavel_primeiro_nome(self):
        partes = self.responsavel_nome.split()
        return partes[0] if partes else ''


class MotivoDoAtendimento(ModeloDaUnidade):
    """Motivo que pode ser marcado ao atender. Cada unidade tem a sua lista (tela do administrador)."""

    nome = models.CharField('Motivo', max_length=100)

    class Meta:
        ordering = ['id']
        verbose_name = 'Motivo do atendimento'
        verbose_name_plural = 'Motivos do atendimento'
        constraints = [
            models.UniqueConstraint(fields=['unidade', 'nome'], name='motivo_unico_por_unidade'),
        ]

    def __str__(self):
        return self.nome


def motivos_da_unidade(unidade):
    """Nomes dos motivos na ordem de criação, com OUTRO sempre por último."""
    motivos = MotivoDoAtendimento.objects.da_unidade(unidade)
    return [m.nome for m in sorted(motivos, key=lambda m: (m.nome == 'OUTRO', m.pk))]


def semear_motivos(unidade):
    """Dá à unidade a lista inicial de motivos, se ela ainda não tiver nenhum."""
    if MotivoDoAtendimento.objects.da_unidade(unidade).exists():
        return
    MotivoDoAtendimento.objects.bulk_create(
        MotivoDoAtendimento(unidade=unidade, nome=nome) for nome in RegistroAtendimento.MOTIVOS_PADRAO
    )
