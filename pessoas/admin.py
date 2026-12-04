from django.contrib import admin

from .models import Pessoa


@admin.register(Pessoa)
class PessoaAdmin(admin.ModelAdmin):
    list_display = ('nome', 'cpf', 'unidade', 'criado_em')
    list_filter = ('unidade',)
    search_fields = ('nome', 'cpf')
