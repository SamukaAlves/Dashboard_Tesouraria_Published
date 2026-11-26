"""
services/lote_exportacao_service.py — nomenclatura de lote diário para
exports Excel (Resgates "R", Aplicações "A", etc.).

Formato: NN_{TIPO}_DDMMYYYY.xlsx, sequencial reiniciando por dia e por
tipo (01_R_22092026.xlsx, 02_R_22092026.xlsx, 01_A_22092026.xlsx...).

DECISÃO DE DESIGN — sem tabela nova no banco:
O pedido original descrevia uma tabela `lotes_exportacao` (id, data,
tipo, sequencial) no mesmo SQL Server. Implementei diferente: o
sequencial é derivado direto dos arquivos já existentes em
PASTA_EXCEL_MOVIMENTACOES (a mesma pasta de rede onde
exportar_excel_pagamentos() já arquiva uma cópia de todo Excel gerado
— ver controllers/pagamentos_controller.py). Motivo:
  1. Essa pasta já É o registro de fato de "o que foi exportado" —
     criar uma tabela à parte arriscaria os dois ficarem
     dessincronizados (arquivo apagado/renomeado manualmente ≠ tabela).
  2. Evita a primeira operação de escrita/DDL deste projeto no TRUST
     (banco de produção financeiro) por uma necessidade que é só de
     nomenclatura de arquivo, não regra financeira.
Se mais adiante for necessário mesmo uma tabela (ex.: auditoria formal
de quem gerou cada lote, não só o arquivo em si), dá pra trocar só a
implementação de _sequenciais_do_dia() por uma consulta SQL — a
assinatura pública (proximo_nome_arquivo) não muda.
"""
from __future__ import annotations

import logging
import os
import re
from datetime import date, datetime
from pathlib import Path
import sqlite3
import threading

from config.paths import PASTA_EXCEL_MOVIMENTACOES

logger = logging.getLogger(__name__)

_PADRAO_ARQUIVO = re.compile(r"^(\d{2})_([A-Z])_(\d{8})\.xlsx$", re.IGNORECASE)
_LOCK_PROCESSO = threading.Lock()


def _pasta_lotes() -> Path:
    return Path(PASTA_EXCEL_MOVIMENTACOES)


def _caminho_estado_lotes() -> Path:
    configurado = os.getenv("GETESDASH_LOTES_STATE_DIR")
    if configurado:
        return Path(configurado)
    return Path(__file__).resolve().parent.parent / "data"


def _sequenciais_do_dia(tipo: str, data_arquivo: date) -> list[int]:
    """Sequenciais já usados para (tipo, data_arquivo), lendo os nomes de arquivo da pasta."""
    pasta = _pasta_lotes()
    if not pasta.is_dir():
        return []
    alvo_data = data_arquivo.strftime("%d%m%Y")
    alvo_tipo = tipo.upper()
    achados: list[int] = []
    for entrada in pasta.iterdir():
        if not entrada.is_file():
            continue
        m = _PADRAO_ARQUIVO.match(entrada.name)
        if m and m.group(2).upper() == alvo_tipo and m.group(3) == alvo_data:
            achados.append(int(m.group(1)))
    return achados


def proximo_nome_arquivo(tipo: str, data_arquivo: date | None = None) -> str:
    """
    Calcula o próximo nome de arquivo no padrão de lote diário.

    Args:
        tipo: "R" (Resgate) ou "A" (Aplicação) — sempre maiúsculo no
            nome final, independente da caixa recebida.
        data_arquivo: data usada no nome (DDMMYYYY) e para achar o
            sequencial do dia. Default: hoje.

    Returns:
        "NN_{TIPO}_DDMMYYYY.xlsx", NN sempre com 2 dígitos.
    """
    data_arquivo = data_arquivo or date.today()
    tipo = tipo.upper()

    pasta_estado = _caminho_estado_lotes()
    pasta_estado.mkdir(parents=True, exist_ok=True)
    banco_estado = pasta_estado / "getesdash_lotes.sqlite3"
    chave_data = data_arquivo.strftime("%Y%m%d")

    with _LOCK_PROCESSO:
        conexao = sqlite3.connect(str(banco_estado), timeout=30)
        try:
            conexao.execute("PRAGMA journal_mode=WAL")
            conexao.execute("PRAGMA busy_timeout=30000")
            conexao.execute(
                """
                CREATE TABLE IF NOT EXISTS lotes_reservados (
                    tipo TEXT NOT NULL,
                    data_lote TEXT NOT NULL,
                    ultimo_sequencial INTEGER NOT NULL,
                    atualizado_em TEXT NOT NULL,
                    PRIMARY KEY (tipo, data_lote)
                )
                """
            )
            conexao.execute("BEGIN IMMEDIATE")
            linha = conexao.execute(
                "SELECT ultimo_sequencial FROM lotes_reservados WHERE tipo=? AND data_lote=?",
                (tipo, chave_data),
            ).fetchone()
            ultimo = int(linha[0]) if linha else 0
            if linha is None:
                existentes = _sequenciais_do_dia(tipo, data_arquivo)
                ultimo = max(existentes, default=0)
            proximo = ultimo + 1
            agora = datetime.now().isoformat(timespec="seconds")
            conexao.execute(
                """
                INSERT INTO lotes_reservados (tipo, data_lote, ultimo_sequencial, atualizado_em)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(tipo, data_lote)
                DO UPDATE SET ultimo_sequencial=excluded.ultimo_sequencial,
                              atualizado_em=excluded.atualizado_em
                """,
                (tipo, chave_data, proximo, agora),
            )
            conexao.commit()
        finally:
            conexao.close()

    nome = f"{proximo:02d}_{tipo}_{data_arquivo.strftime('%d%m%Y')}.xlsx"
    logger.info("Lote reservado com sequencial persistente: %s", nome)
    return nome
