from django.db import models

from unidades.models import ModeloDaUnidade


class Pessoa(ModeloDaUnidade):
    """O atendido, reconhecido pelo CPF dentro da unidade (cada unidade só enxerga os seus).

    Atendimentos, DSF, Isenção DMAE e PRÓ-PÃO apontam para cá (campo `pessoa`, opcional): é assim que o histórico do
    atendido junta tudo o que ele já recebeu. Quem não tem CPF válido fica sem `pessoa`.
    """

    cpf = models.CharField('CPF', max_length=11, blank=True)
    nome = models.CharField('Nome', max_length=200)
    criado_em = models.DateTimeField('Cadastrado em', auto_now_add=True)

    class Meta:
        ordering = ['nome', 'id']
        verbose_name = 'Atendido'
        verbose_name_plural = 'Atendidos'
        constraints = [
            models.UniqueConstraint(
                fields=['unidade', 'cpf'], condition=~models.Q(cpf=''), name='pessoa_cpf_unico_por_unidade',
            ),
        ]

    def __str__(self):
        return f'{self.nome} ({self.cpf})' if self.cpf else self.nome

    @property
    def cpf_formatado(self):
        c = self.cpf
        return f'{c[:3]}.{c[3:6]}.{c[6:9]}-{c[9:]}' if len(c) == 11 else c
