from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.template.loader import render_to_string
from django.utils import timezone

from triagem.models import Atendimento, listas_de_chamada

from .atualizacao import resposta_atualizavel, versao_de
from .backup import estado_da_copia
from .graficos import secoes_do_painel

ITENS_POR_FILA_NO_PAINEL = 5


def _indicadores(request, hoje):
    de_hoje = Atendimento.objects.da_unidade(request.unidade).filter(data=hoje)
    atendidos = de_hoje.filter(status=Atendimento.Status.ATENDIDO).count()
    total_hoje = de_hoje.count()

    filas = listas_de_chamada(request.unidade, hoje)
    total_aguardando = sum(f['count'] for f in filas)
    em_atendimento = sum(f['em_atendimento'] for f in filas)
    esperas = [
        item.tempo_espera_min
        for f in filas for item in f['itens']
        if not item.em_atendimento and item.tempo_espera_min is not None
    ]
    espera_media = int(sum(esperas) / len(esperas)) if esperas else 0

    pct_atendidos = int(atendidos / total_hoje * 100) if total_hoje else 0
    indicadores = {
        'filas': filas,
        'total_aguardando': total_aguardando,
        'em_atendimento': em_atendimento,
        'atendidos': atendidos,
        'total_hoje': total_hoje,
        'espera_media': espera_media,
        'pct_atendidos': pct_atendidos,
    }
    indicadores['versao'] = versao_de(*(v for k, v in indicadores.items() if k != 'filas'))
    return indicadores


@login_required
def indicadores(request):
    """Respondida a cada poucos segundos pelo Painel (cras/static/cras/js/atualizar.js)."""
    contexto = _indicadores(request, timezone.localdate())
    return resposta_atualizavel(
        request, contexto['versao'], lambda: render_to_string('_indicadores.html', contexto, request=request),
    )


@login_required
def inicio(request):
    hoje = timezone.localdate()
    contexto = _indicadores(request, hoje)
    # O painel mostra só os próximos a serem chamados em cada fila.
    for f in contexto['filas']:
        f['itens'] = f['itens'][:ITENS_POR_FILA_NO_PAINEL]

    secoes_graficos = secoes_do_painel(request.unidade, hoje)
    campos_do_js = ('tipo', 'categorias', 'series', 'dicas', 'unidade', 'eixo')
    dados_graficos = {
        g['chave']: {campo: g[campo] for campo in campos_do_js}
        for secao in secoes_graficos for g in secao['graficos'] if not g['vazio']
    }

    return render(request, 'inicio.html', {
        **contexto,
        'copia': estado_da_copia() if request.user.is_superuser else None,
        'secoes_graficos': secoes_graficos,
        'dados_graficos': dados_graficos,
        'hoje': hoje,
    })
