from django.db import migrations

# Cópia congelada da lista inicial (sem "PSICOSSOCIAL" e "SEGUNDA VIA RG", retirados em 04/12/2026).
MOTIVOS_INICIAIS = [
    'ATUALIZAÇÃO CADASTRAL - CADÚNICO',
    'CADASTRO NOVO - CADÚNICO',
    'DMAE',
    'CERTIDÃO DE NASCIMENTO',
    'ORIENTAÇÃO',
    'CERTIDÃO DE CASAMENTO',
    'FOLHA RESUMO',
    'SOLICITAÇÃO DE CESTA BÁSICA',
    'CERTIDÃO DE ÓBITO',
    'ORIENTAÇÃO BPC',
    'CARTEIRINHA DO IDOSO',
    'ORIENTAÇÕES PASSE LIVRE',
    'SOLICITAÇÃO DE CADASTRO EM DOMICÍLIO',
    'PRÓ-PÃO',
    'OUTRO',
]


def dar_a_lista_inicial_as_unidades(apps, schema_editor):
    Unidade = apps.get_model('unidades', 'Unidade')
    Motivo = apps.get_model('atendimentos', 'MotivoDoAtendimento')
    for unidade in Unidade.objects.all():
        if not Motivo.objects.filter(unidade=unidade).exists():
            Motivo.objects.bulk_create(Motivo(unidade=unidade, nome=nome) for nome in MOTIVOS_INICIAIS)


class Migration(migrations.Migration):

    dependencies = [
        ('atendimentos', '0008_motivos_do_atendimento'),
        ('unidades', '0002_dados_no_cras_morumbi'),
    ]

    operations = [migrations.RunPython(dar_a_lista_inicial_as_unidades, migrations.RunPython.noop)]
