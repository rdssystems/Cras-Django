from django.contrib import admin

from .models import MotivoDoAtendimento, RegistroAtendimento


@admin.register(RegistroAtendimento)
class RegistroAtendimentoAdmin(admin.ModelAdmin):
    list_display = ('unidade', 'data', 'nome', 'cpf', 'hora_entrada', 'hora_atendimento', 'tipo_atendimento', 'motivo', 'responsavel_nome')
    list_filter = ('unidade', 'data', 'tipo_atendimento')
    search_fields = ('nome', 'cpf', 'motivo')


@admin.register(MotivoDoAtendimento)
class MotivoDoAtendimentoAdmin(admin.ModelAdmin):
    list_display = ('unidade', 'nome')
    list_filter = ('unidade',)
