"""Fluxo comum das fichas (DSF, Isenção DMAE e PRÓ-PÃO): formulário e tabelas de linhas salvos juntos."""
from django.contrib import messages
from django.db import transaction
from django.shortcuts import redirect, render

from pessoas.servicos import pessoa_do_cpf

from .escolhas import Resultado


def contar_situacoes(registros):
    """Totais dos cartões da lista. O DSF recalcula os pendentes, por causa dos registros da planilha."""
    return {
        'pendentes': registros.filter(resultado='').count(),
        'deferidos': registros.filter(resultado=Resultado.DEFERIDO).count(),
        'indeferidos': registros.filter(resultado=Resultado.INDEFERIDO).count(),
    }


def tela_de_ficha(request, registro, form_class, tabelas, *, template, destino, titulo,
                  sucesso, ao_criar, inicial=None):
    """Mostra e salva uma ficha.

    `tabelas` é {prefixo: classe do formset}; `sucesso` é (mensagem ao criar, mensagem ao editar);
    `ao_criar(registro)` preenche o que só vale na criação, como quem fez a ficha.
    A ficha nova é gravada na unidade atual; para editar, busque o registro com `da_unidade()`.
    """
    novo = registro.pk is None
    dados = request.POST if request.method == 'POST' else None
    form = form_class(dados, instance=registro, initial=inicial)
    linhas = {prefixo: Formset(dados, instance=registro, prefix=prefixo) for prefixo, Formset in tabelas.items()}
    # Valida tudo (lista, e não gerador), para a tela mostrar todos os erros de uma vez.
    if dados is not None and all([form.is_valid(), *[tabela.is_valid() for tabela in linhas.values()]]):
        with transaction.atomic():
            registro = form.save(commit=False)
            if hasattr(registro, 'pessoa'):  # DSF, Isenção DMAE e PRÓ-PÃO entram no histórico do atendido pelo CPF
                registro.pessoa = pessoa_do_cpf(request.unidade, registro.cpf, registro.nome)
            if novo:
                registro.atendimento_origem = getattr(request, 'atendimento_modal', None)
                # Sem CPF válido na ficha, vale o atendido do atendimento de onde ela foi aberta.
                if hasattr(registro, 'pessoa') and not registro.pessoa and registro.atendimento_origem:
                    registro.pessoa = registro.atendimento_origem.pessoa
                registro.unidade = request.unidade
                ao_criar(registro)
            registro.save()
            for tabela in linhas.values():
                tabela.save()
        if getattr(request, 'atendimento_modal', None):
            return render(request, 'triagem/_ficha_salva.html')
        messages.success(request, sucesso[0] if novo else sucesso[1])
        return redirect(destino)
    modal = getattr(request, 'atendimento_modal', None)
    return render(request, template, {'form': form, 'titulo': titulo, 'registro': registro, 'atendimento_modal': modal, 'base_template': 'triagem/_base_modal.html' if modal else 'base.html', **linhas})
