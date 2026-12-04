from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class Usuario(AbstractUser):
    class Cargo(models.TextChoices):
        ASSISTENTE_SOCIAL = 'ASSISTENTE_SOCIAL', 'Assistente Social'
        PSICOLOGO = 'PSICOLOGO', 'Psicólogo(a)'
        # Volta em 04/12/2026: acesso a tudo, só na unidade dele (permissões finas virão depois).
        COORDENADOR = 'COORDENADOR', 'Coordenador(a)'
        # O valor guardado continua TECNICO_ADMINISTRATIVO (contas já existentes); na tela é "Administrativo".
        TECNICO_ADMINISTRATIVO = 'TECNICO_ADMINISTRATIVO', 'Administrativo'

    cargo = models.CharField('Cargo', max_length=30, choices=Cargo.choices, blank=True, null=True)
    # Obrigatória para quem não é administrador do sistema (ele escolhe a unidade na barra superior).
    unidade = models.ForeignKey(
        'unidades.Unidade', verbose_name='Unidade', on_delete=models.PROTECT,
        null=True, blank=True, related_name='usuarios',
    )

    def __str__(self):
        return self.get_full_name() or self.username

    @property
    def nome_display(self):
        return str(self)

    @property
    def cargo_exibicao(self):
        if self.cargo:
            return self.get_cargo_display()
        return 'Administrador' if self.is_superuser else 'Servidor'


class FalhaDeLogin(models.Model):
    """Senha errada no login. Cinco em 15 minutos para o mesmo usuário bloqueiam o login dele (usuarios/limite.py)."""

    usuario = models.CharField('Usuário digitado', max_length=150, db_index=True)
    ip = models.GenericIPAddressField('Endereço', null=True, blank=True)
    quando = models.DateTimeField('Quando', default=timezone.now, db_index=True)

    class Meta:
        ordering = ['-quando']
        verbose_name = 'Tentativa de login que falhou'
        verbose_name_plural = 'Tentativas de login que falharam'

    def __str__(self):
        return f'{self.usuario} em {self.quando:%d/%m/%Y %H:%M:%S}'
