from django.db import models

from unidades.models import ModeloDaUnidade


class TapDiario(ModeloDaUnidade):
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
