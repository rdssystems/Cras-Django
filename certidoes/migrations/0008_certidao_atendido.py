"""Liga a certidão ao atendido e preenche as que foram criadas a partir de um atendimento."""
import django.db.models.deletion
from django.db import migrations, models


def ligar_pelo_atendimento(apps, schema_editor):
    Certidao = apps.get_model('certidoes', 'Certidao')
    for certidao in Certidao.objects.filter(atendimento_origem__pessoa__isnull=False).select_related('atendimento_origem'):
        Certidao.objects.filter(pk=certidao.pk).update(pessoa_id=certidao.atendimento_origem.pessoa_id)


class Migration(migrations.Migration):

    dependencies = [
        ('certidoes', '0007_certidao_atendimento_origem'),
        ('pessoas', '0002_atendidos_dos_cpfs_existentes'),
    ]

    operations = [
        migrations.AddField(
            model_name='certidao',
            name='pessoa',
            field=models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.SET_NULL, to='pessoas.pessoa', verbose_name='Atendido'),
        ),
        migrations.RunPython(ligar_pelo_atendimento, migrations.RunPython.noop),
    ]
