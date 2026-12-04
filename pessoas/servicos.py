"""Regras do cadastro do atendido: limpar e conferir o CPF, achar ou criar a pessoa."""
import re

from django.db import IntegrityError, transaction

from .models import Pessoa


def somente_digitos(valor):
    return re.sub(r'\D', '', valor or '')


def cpf_valido(cpf):
    """11 números, não todos iguais, com os dois dígitos verificadores corretos."""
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
    """O CPF só com números, ou None se não for um CPF válido.

    Recupera o zero à esquerda que as planilhas perdem (9 ou 10 números viram 11), mas só aceita se o resultado fechar
    nos dígitos verificadores.
    """
    digitos = somente_digitos(valor)
    if 9 <= len(digitos) <= 10:
        digitos = digitos.zfill(11)
    return digitos if cpf_valido(digitos) else None


def pessoa_do_cpf(unidade, cpf, nome):
    """A pessoa da unidade com esse CPF (criada se ainda não existir) ou None se o CPF não for válido.

    Quem já existe mantém o nome com que foi cadastrada: o nome digitado em cada registro fica no registro.
    """
    cpf = cpf_limpo(cpf)
    if not cpf:
        return None
    existentes = Pessoa.objects.da_unidade(unidade)
    pessoa = existentes.filter(cpf=cpf).first()
    if pessoa:
        return pessoa
    try:
        with transaction.atomic():
            return Pessoa.objects.create(unidade=unidade, cpf=cpf, nome=(nome or '').strip()[:200] or cpf)
    except IntegrityError:  # outro servidor cadastrou o mesmo CPF no mesmo instante
        return existentes.get(cpf=cpf)
