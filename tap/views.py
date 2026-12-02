from calendar import monthrange
from datetime import date, timedelta

from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET

from triagem.models import Atendimento

MESES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho',
         'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']
ANO_MINIMO, ANO_MAXIMO = 2020, 2100


def tap_por_dia(unidade, inicio, fim):
    """TAP de cada dia com movimento: quem entrou numa das duas filas (administrativa ou psicossocial).

    Ficam de fora as pessoas resolvidas na própria triagem ("Orientações Realizadas na triagem").
    Dias sem nenhuma contagem não aparecem.
    """
    return list(
        Atendimento.objects.da_unidade(unidade)
        .filter(data__range=(inicio, fim))
        .exclude(status=Atendimento.Status.ATENDIDO_TRIAGEM)
        .values('data').annotate(tap=Count('id')).order_by('data')
    )


@login_required
@require_GET
def mensal(request):
    hoje = timezone.localdate()
    try:
        inicio = date(int(request.GET.get('ano', hoje.year)), int(request.GET.get('mes', hoje.month)), 1)
    except (ValueError, OverflowError):
        return redirect('tap:mensal')
    if not ANO_MINIMO <= inicio.year <= ANO_MAXIMO:
        return redirect('tap:mensal')
    fim = inicio.replace(day=monthrange(inicio.year, inicio.month)[1])
    dias = tap_por_dia(request.unidade, inicio, fim)
    anterior = inicio - timedelta(days=1)
    proximo = fim + timedelta(days=1)
    return render(request, 'tap/mensal.html', {
        'dias': dias,
        'total': sum(d['tap'] for d in dias),
        'ano': inicio.year,
        'mes': inicio.month,
        'mes_nome': MESES[inicio.month - 1],
        'meses': list(enumerate(MESES, 1)),
        'anterior': anterior if anterior.year >= ANO_MINIMO else None,
        'proximo': proximo if proximo <= hoje else None,  # não há TAP de mês que ainda não começou
    })
