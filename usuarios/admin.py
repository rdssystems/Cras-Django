from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import FalhaDeLogin, Usuario


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        ('CRAS', {'fields': ('unidade', 'cargo')}),
    )
    list_display = ('username', 'first_name', 'last_name', 'unidade', 'cargo', 'is_active', 'is_staff')
    list_filter = ('unidade', 'cargo', 'is_active', 'is_staff')


@admin.register(FalhaDeLogin)
class FalhaDeLoginAdmin(admin.ModelAdmin):
    """Para ver quem errou a senha. Apagar as linhas de um usuário libera o login dele."""

    list_display = ('usuario', 'ip', 'quando')
    search_fields = ('usuario',)
    date_hierarchy = 'quando'

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
