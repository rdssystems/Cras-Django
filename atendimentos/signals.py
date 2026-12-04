from django.db.models.signals import post_save
from django.dispatch import receiver

from unidades.models import Unidade

from .models import semear_motivos


@receiver(post_save, sender=Unidade)
def dar_motivos_a_unidade_nova(sender, instance, created, raw=False, **kwargs):
    """Toda unidade nova (tela, /admin/ ou testes) já nasce com a lista inicial de motivos."""
    if created and not raw:
        semear_motivos(instance)
