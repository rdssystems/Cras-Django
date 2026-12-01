from django.db import migrations

# Quem já usava o sistema antes de existirem unidades era o CRAS Morumbi (decisão de 01/12/2026).
UNIDADE_INICIAL = 'CRAS Morumbi'
MODELOS = [
    ('triagem', 'Atendimento'), ('atendimentos', 'RegistroAtendimento'), ('certidoes', 'Certidao'),
    ('dsf', 'Dsf'), ('dmae', 'IsencaoDmae'), ('propao', 'RequerimentoProPao'), ('tap', 'TapDiario'),
]


def levar_dados_para_a_unidade_inicial(apps, schema_editor):
    Unidade = apps.get_model('unidades', 'Unidade')
    Usuario = apps.get_model('usuarios', 'Usuario')
    modelos = [apps.get_model(app, modelo) for app, modelo in MODELOS]
    if not Usuario.objects.exists() and not any(m.objects.exists() for m in modelos):
        return  # instalação nova: as unidades são cadastradas pela tela
    unidade, _ = Unidade.objects.get_or_create(nome=UNIDADE_INICIAL)
    for modelo in modelos:
        modelo.objects.filter(unidade__isnull=True).update(unidade=unidade)
    Usuario.objects.filter(unidade__isnull=True, is_superuser=False).update(unidade=unidade)


class Migration(migrations.Migration):

    dependencies = [
        ('unidades', '0001_unidade'),
        ('usuarios', '0003_unidade'),
        ('triagem', '0005_unidade'),
        ('atendimentos', '0006_unidade'),
        ('certidoes', '0005_unidade'),
        ('dsf', '0006_unidade'),
        ('dmae', '0002_unidade'),
        ('propao', '0002_unidade'),
        ('tap', '0002_unidade'),
    ]

    operations = [migrations.RunPython(levar_dados_para_a_unidade_inicial, migrations.RunPython.noop)]
