from django.db import models

CIDADE_PADRAO = 'UBERLÂNDIA - MG'


class Unidade(models.Model):
    """Uma unidade de CRAS. Não é excluída (os registros apontam para ela): é desativada."""

    nome = models.CharField('Nome', max_length=120, unique=True)
    cidade = models.CharField('Cidade', max_length=100, blank=True, default=CIDADE_PADRAO)
    ativa = models.BooleanField('Unidade ativa', default=True)

    class Meta:
        ordering = ['nome']
        verbose_name = 'Unidade'
        verbose_name_plural = 'Unidades'

    def __str__(self):
        return self.nome


class QuerySetDaUnidade(models.QuerySet):
    def da_unidade(self, unidade):
        """Só os registros da unidade. É o único jeito usado pelas telas para separar as unidades."""
        if unidade is None:
            return self.none()  # na dúvida, não mostra nada
        return self.filter(unidade=unidade)


class ModeloDaUnidade(models.Model):
    """Base de todo registro que pertence a uma unidade.

    Linhas de uma ficha (pessoas, evoluções, procedimentos) não usam: herdam a unidade da ficha.
    """

    unidade = models.ForeignKey(
        Unidade, verbose_name='Unidade', on_delete=models.PROTECT, related_name='+'
    )

    objects = QuerySetDaUnidade.as_manager()

    class Meta:
        abstract = True
