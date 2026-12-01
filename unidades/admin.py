from django.contrib import admin

from .models import Unidade

# O /admin/ enxerga todas as unidades: só o administrador do sistema entra.
admin.site.has_permission = lambda request: request.user.is_active and request.user.is_superuser


@admin.register(Unidade)
class UnidadeAdmin(admin.ModelAdmin):
    list_display = ('nome', 'cidade', 'ativa')

    def has_delete_permission(self, request, obj=None):
        return False  # unidade se desativa
