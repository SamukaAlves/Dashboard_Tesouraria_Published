"""
repositories/pagamentos_repository.py
──────────────────────────────────────
Acesso a dados de pagamentos — execução de queries parametrizadas.

Camada fina: recebe filtros já montados, injeta na query template,
executa via database.execute_query e retorna dados brutos.
"""

from __future__ import annotations

import logging
from typing import Any

from config.database import execute_query
from queries.pagamentos_queries import (
    PAGAMENTOS_ARQUIVO_TXT,
    PAGAMENTOS_BASE,
    PAGAMENTOS_LIQUIDADOS_BASE,
    PAGAMENTOS_LIQUIDADOS_TOTAIS,
    PAGAMENTOS_POR_IDS,
    PAGAMENTOS_TOTAIS,
)
from utils.filters import montar_filtros_pagamentos

logger = logging.getLogger(__name__)


def buscar_pagamentos(
    filtros: dict[str, Any],
    query_base: str = PAGAMENTOS_BASE,
) -> list[dict[str, Any]]:
    """
    Retorna lista de pagamentos com filtros dinâmicos aplicados.

    Args:
        filtros: dicionário com chaves opcionais:
            status, data_inicio, data_fim, documento_contabil
        query_base: template SQL a usar — PAGAMENTOS_BASE (padrão,
            Programados) ou PAGAMENTOS_LIQUIDADOS_BASE (Liquidados,
            ordenado por LMF.DT_LIQUIDACAO em vez de MF.DT_VENCIMENTO).

    Returns:
        Lista de dicionários — um por linha da query.
    """
    where_sql, params = montar_filtros_pagamentos(filtros)
    sql = query_base.format(filtros=where_sql)
    logger.info(
        "Buscando pagamentos — status=%s, data_inicio=%s, data_fim=%s",
        filtros.get("status"),
        filtros.get("data_inicio"),
        filtros.get("data_fim"),
    )
    return execute_query(sql, params)


def buscar_pagamentos_arquivo_txt(filtros: dict[str, Any]) -> list[dict[str, Any]]:
    """
    Retorna a base de pagamentos para geração de CNAB (aba "Arquivo TXT").

    Mesmos filtros de buscar_pagamentos — status normalmente é
    STATUS_PROGRAMADOS, já que o CNAB é gerado para pagamentos ainda
    não liquidados. Colunas bancárias vêm NULL (ver comentário em
    queries/pagamentos_queries.py::PAGAMENTOS_ARQUIVO_TXT).
    """
    where_sql, params = montar_filtros_pagamentos(filtros)
    sql = PAGAMENTOS_ARQUIVO_TXT.format(filtros=where_sql)
    logger.info(
        "Buscando base do arquivo TXT — status=%s, data_inicio=%s, data_fim=%s",
        filtros.get("status"),
        filtros.get("data_inicio"),
        filtros.get("data_fim"),
    )
    return execute_query(sql, params)


def buscar_pagamentos_por_ids(pares: list[tuple[str, int]]) -> list[dict[str, Any]]:
    """
    Busca linhas específicas (ID_AREA, NR_SEQUENCIAL_MOV) para geração
    de CNAB — usadas quando o usuário marca checkboxes na aba
    "Arquivo TXT" e clica em "Gerar CNAB".

    Monta um JOIN (VALUES ...) parametrizado — nunca concatena os IDs
    direto na query (mesmo eles vindo de um checkbox, e não de texto
    livre, seguimos a mesma regra de utils/filters.py).
    """
    if not pares:
        return []

    placeholders = []
    params: dict[str, Any] = {}
    for i, (id_area, seq) in enumerate(pares):
        params[f"id_area_{i}"] = id_area
        params[f"seq_{i}"] = seq
        placeholders.append(f"(:id_area_{i}, :seq_{i})")

    sql = PAGAMENTOS_POR_IDS.format(values_placeholder=", ".join(placeholders))
    logger.info("Buscando %d pagamento(s) selecionado(s) para CNAB", len(pares))
    return execute_query(sql, params)


def buscar_totais_pagamentos(
    filtros: dict[str, Any],
    query_totais: str = PAGAMENTOS_TOTAIS,
) -> dict[str, Any]:
    """
    Retorna totais agregados (SUM/COUNT) dos pagamentos filtrados.

    Args:
        query_totais: PAGAMENTOS_TOTAIS (padrão) ou
            PAGAMENTOS_LIQUIDADOS_TOTAIS — precisa bater com o
            query_base usado em buscar_pagamentos() para os mesmos
            filtros, senão o filtro de data (coluna_data) não casa com
            os JOINs disponíveis na query.

    Retorna dict com: total_registros, total_liquido, total_bruto.
    """
    where_sql, params = montar_filtros_pagamentos(filtros)
    sql = query_totais.format(filtros=where_sql)
    rows = execute_query(sql, params)
    if rows:
        return rows[0]
    return {"total_registros": 0, "total_liquido": 0, "total_bruto": 0}
