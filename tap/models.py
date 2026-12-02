from django.db import models

from unidades.models import ModeloDaUnidade


class TapDiario(ModeloDaUnidade):
    """OBSOLETO (02/12/2026): valores digitados à mão, sem tela. O TAP agora é calculado a partir das triagens
    (tap/views.py). A tabela fica só para consulta pelo /admin/ e pode ser apagada quando o usuário decidir."""

    data = models.DateField('Data')
    tap_diario = models.PositiveIntegerField('TAP Diário', default=0)

    class Meta:
        ordering = ['data']
        verbose_name = 'TAP Diário'
        verbose_name_plural = 'TAP Mensal'
        constraints = [
            models.UniqueConstraint(fields=['unidade', 'data'], name='tap_um_por_unidade_e_dia'),
        ]

    def __str__(self):
        return f'{self.data} - {self.tap_diario}'
