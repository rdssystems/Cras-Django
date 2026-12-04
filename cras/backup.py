"""Cópia de segurança do banco SQLite: gerar, conferir, fazer o rodízio e informar o estado.

Pasta das cópias: `DJANGO_BACKUP_DIR` (na VPS, `/app/backups`, montada em `./backups`) ou `backups/` ao lado do projeto.
Nome de cada cópia: `db-AAAAMMDD-HHMMSS.sqlite3` (só esses arquivos entram no rodízio).
"""
import os
import re
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from django.conf import settings
from django.utils import timezone

PADRAO_DO_NOME = re.compile(r'^db-(\d{8})-(\d{6})\.sqlite3$')
DIARIAS = 14
SEMANAIS = 8
# O Painel avisa o administrador se a última cópia for mais velha que isto (o horário é 2h, uma por dia).
HORAS_ATE_ALERTAR = 36


def pasta_das_copias():
    return Path(os.environ.get('DJANGO_BACKUP_DIR') or settings.BASE_DIR / 'backups')


def banco_de_origem():
    return Path(settings.DATABASES['default']['NAME'])


def quando_da_copia(nome):
    achado = PADRAO_DO_NOME.match(nome)
    if not achado:
        return None
    return datetime.strptime(achado.group(1) + achado.group(2), '%Y%m%d%H%M%S')


def listar_copias(pasta):
    """[(quando, caminho)] da mais nova para a mais velha. Ignora qualquer arquivo fora do padrão."""
    pasta = Path(pasta)
    if not pasta.is_dir():
        return []
    copias = [(quando_da_copia(p.name), p) for p in pasta.iterdir() if quando_da_copia(p.name)]
    return sorted(copias, key=lambda c: c[0], reverse=True)


def escolher_para_manter(copias, diarias=DIARIAS, semanais=SEMANAIS):
    """Nomes que ficam: a mais nova de cada um dos últimos `diarias` dias com cópia e a mais nova de cada uma das
    últimas `semanais` semanas. `copias` vem da mais nova para a mais velha."""
    por_dia, por_semana = {}, {}
    for quando, caminho in copias:
        por_dia.setdefault(quando.date(), caminho)
        por_semana.setdefault(quando.isocalendar()[:2], caminho)
    manter = {por_dia[dia] for dia in sorted(por_dia, reverse=True)[:diarias]}
    manter |= {por_semana[semana] for semana in sorted(por_semana, reverse=True)[:semanais]}
    return manter


def fazer_rodizio(pasta, diarias=DIARIAS, semanais=SEMANAIS):
    """Apaga as cópias que não precisam mais ficar e devolve quantas foram apagadas."""
    copias = listar_copias(pasta)
    manter = escolher_para_manter(copias, diarias, semanais)
    apagadas = 0
    for _, caminho in copias:
        if caminho not in manter:
            caminho.unlink()
            apagadas += 1
    return apagadas


def gerar_copia(origem, pasta, agora=None):
    """Copia o banco com a API de backup do SQLite (consistente, sem parar o sistema), confere a cópia e a guarda.

    Devolve o caminho da cópia. Levanta RuntimeError se a cópia não passar na conferência (nada fica na pasta).
    """
    agora = agora or timezone.localtime().replace(tzinfo=None)
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f'db-{agora:%Y%m%d-%H%M%S}.sqlite3'
    temporario = destino.with_suffix('.sqlite3.tmp')
    temporario.unlink(missing_ok=True)

    de = sqlite3.connect(f'file:{origem}?mode=ro', uri=True, timeout=30)
    para = sqlite3.connect(temporario)
    falha = None
    try:
        de.backup(para)
        resultado = para.execute('PRAGMA integrity_check').fetchone()[0]
        tabelas = para.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
    except sqlite3.Error as erro:
        falha = erro
    finally:
        para.close()  # fecha antes de apagar o temporário (o Windows não deixa apagar arquivo aberto)
        de.close()
    if falha is not None:
        temporario.unlink(missing_ok=True)
        raise RuntimeError(f'Erro do SQLite ao copiar: {falha}') from falha
    if resultado != 'ok' or tabelas == 0:
        temporario.unlink(missing_ok=True)
        raise RuntimeError(f'A cópia não passou na conferência (integridade: {resultado}, tabelas: {tabelas}).')
    os.chmod(temporario, 0o600)
    temporario.replace(destino)
    return destino


def estado_da_copia(agora=None):
    """Para o Painel do administrador: None se não há pasta de cópias neste ambiente; senão, o estado da última."""
    pasta = pasta_das_copias()
    if not pasta.is_dir():
        return None
    copias = listar_copias(pasta)
    agora = agora or timezone.localtime().replace(tzinfo=None)
    if not copias:
        return {'quando': None, 'horas': None, 'atrasada': True}
    quando = copias[0][0]
    horas = int((agora - quando).total_seconds() // 3600)
    return {'quando': quando, 'horas': horas, 'atrasada': agora - quando > timedelta(hours=HORAS_ATE_ALERTAR)}
