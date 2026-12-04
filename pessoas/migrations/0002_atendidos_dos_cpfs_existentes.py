"""Cria o cadastro de atendidos a partir dos CPFs que já estão nos registros e vincula cada registro.

Para cada unidade:
- limpa a pontuação do CPF e recupera o zero à esquerda perdido pela planilha (só se fechar nos dígitos verificadores);
- CPF inválido não vira atendido: o registro fica como estava, sem vínculo;
- o mesmo CPF com nomes diferentes vira uma pessoa só, com o nome do registro mais recente (cada registro mantém o
  nome que tinha);
- nos registros vinculados, o CPF passa a ser gravado só com números.
Registros sem CPF (por exemplo as certidões e os DSF da planilha) não são tocados.
"""
import re

from django.db import migrations

FONTES = [
    ('triagem', 'Atendimento'),
    ('atendimentos', 'RegistroAtendimento'),
    ('dsf', 'Dsf'),
    ('dmae', 'IsencaoDmae'),
    ('propao', 'RequerimentoProPao'),
]


def cpf_valido(cpf):
    # cópia congelada da regra de cras/validadores.py e pessoas/servicos.py
    if len(cpf) != 11 or not cpf.isdigit() or len(set(cpf)) == 1:
        return False
    numeros = [int(d) for d in cpf]
    for tamanho in (9, 10):
        soma = sum(numeros[i] * (tamanho + 1 - i) for i in range(tamanho))
        digito = 11 - soma % 11
        if numeros[tamanho] != (0 if digito >= 10 else digito):
            return False
    return True


def cpf_limpo(valor):
    digitos = re.sub(r'\D', '', valor or '')
    if 9 <= len(digitos) <= 10:
        digitos = digitos.zfill(11)
    return digitos if cpf_valido(digitos) else None


def criar_atendidos(apps, schema_editor):
    Pessoa = apps.get_model('pessoas', 'Pessoa')
    nome_mais_recente = {}   # (unidade, cpf) -> ((data, pk), nome)
    registros = []           # (modelo, pk, (unidade, cpf), cpf)
    for app, nome_do_modelo in FONTES:
        Modelo = apps.get_model(app, nome_do_modelo)
        campos = ('pk', 'unidade_id', 'cpf', 'nome', 'data')
        for pk, unidade_id, cpf, nome, data in Modelo.objects.exclude(cpf='').values_list(*campos):
            limpo = cpf_limpo(cpf)
            if not limpo:
                continue
            chave = (unidade_id, limpo)
            ordem = (data, pk)
            if chave not in nome_mais_recente or ordem >= nome_mais_recente[chave][0]:
                nome_mais_recente[chave] = (ordem, nome)
            registros.append((Modelo, pk, chave, limpo))
    if not registros:
        return

    Pessoa.objects.bulk_create(
        Pessoa(unidade_id=unidade_id, cpf=cpf, nome=(nome or '').strip()[:200] or cpf)
        for (unidade_id, cpf), (_, nome) in nome_mais_recente.items()
    )
    pessoa_de = {(p.unidade_id, p.cpf): p.pk for p in Pessoa.objects.all()}

    grupos = {}
    for Modelo, pk, chave, limpo in registros:
        grupos.setdefault((Modelo, pessoa_de[chave], limpo), []).append(pk)
    for (Modelo, pessoa_id, limpo), pks in grupos.items():
        Modelo.objects.filter(pk__in=pks).update(pessoa_id=pessoa_id, cpf=limpo)


class Migration(migrations.Migration):

    dependencies = [
        ('pessoas', '0001_atendido'),
        ('triagem', '0008_atendido'),
        ('atendimentos', '0010_atendido'),
        ('dsf', '0008_atendido'),
        ('dmae', '0004_atendido'),
        ('propao', '0004_atendido'),
    ]

    operations = [migrations.RunPython(criar_atendidos, migrations.RunPython.noop)]
