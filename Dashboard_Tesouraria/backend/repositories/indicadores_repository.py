"""
repositories/indicadores_repository.py
────────────────────────────────────────
Acesso a dados para o endpoint /api/indicadores.

Executa as queries agregadas de indicadores_queries.py via
config.database.execute_query — mesma interface dos demais
repositories. Os filtros de pagamentos são montados por
utils.filters.montar_filtros_pagamentos (já existente).
"""

from __future__ import annotations

import logging
from typing import Any

from config.database import execute_query
from queries.aplicacoes_queries import APLICACAO_INF_CONTABIL_LIKE
from queries.indicadores_queries import (
    INDICADORES_EVOLUCAO_APLICACOES,
    INDICADORES_EVOLUCAO_PAG_LIQUIDADOS,
    INDICADORES_EVOLUCAO_PAG_PROGRAMADOS,
    INDICADORES_POR_DOC_CONTABIL,
    INDICADORES_POR_NATUREZA,
    INDICADORES_POR_PERFIL,
    INDICADORES_TOTAIS_PAGAMENTOS,
)
from utils.filters import montar_filtros_aplicacoes, montar_filtros_pagamentos

logger = logging.getLogger(__name__)


def buscar_total_pagamentos_indicadores(filtros: dict[str, Any]) -> float:
    """Retorna soma de VL_LIQUIDO dos pagamentos filtrados."""
    where_sql, params = montar_filtros_pagamentos(filtros)
    sql = INDICADORES_TOTAIS_PAGAMENTOS.format(filtros=where_sql)
    logger.info(
        "Indicadores — total pagamentos: status=%s, data_inicio=%s, data_fim=%s",
        filtros.get("status"),
        filtros.get("data_inicio"),
        filtros.get("data_fim"),
    )
    rows = execute_query(sql, params)
    if rows:
        return float(rows[0].get("total_liquido") or 0.0)
    return 0.0


def buscar_evolucao_pagamentos_programados(filtros: dict[str, Any]) -> list[dict[str, Any]]:
    """
    Retorna evolução mensal de pagamentos PROGRAMADOS (ano, mes, total).
    Agrupado por YEAR/MONTH(MF.DT_VENCIMENTO) — ver INDICADORES_EVOLUCAO_PAG_PROGRAMADOS.
    """
    where_sql, params = montar_filtros_pagamentos(filtros)
    sql = INDICADORES_EVOLUCAO_PAG_PROGRAMADOS.format(filtros=where_sql)
    logger.info("Indicadores — evolução pagamentos programados mensal")
    return execute_query(sql, params)


def buscar_evolucao_pagamentos_liquidados(filtros: dict[str, Any]) -> list[dict[str, Any]]:
    """
    Retorna evolução mensal de pagamentos LIQUIDADOS (ano, mes, total).
    Agrupado por YEAR/MONTH(DT_REF), alinhado ao Tableau — ver
    INDICADORES_EVOLUCAO_PAG_LIQUIDADOS. `filtros` deve trazer
    coluna_data apontando para a mesma expressão DT_REF usada por
    services.pagamentos_service.get_liquidados, para o filtro de
    data bater com o agrupamento.
    """
    where_sql, params = montar_filtros_pagamentos(filtros)
    sql = INDICADORES_EVOLUCAO_PAG_LIQUIDADOS.format(filtros=where_sql)
    logger.info("Indicadores — evolução pagamentos liquidados mensal")
    return execute_query(sql, params)


def buscar_pagamentos_por_perfil(filtros: dict[str, Any]) -> list[dict[str, Any]]:
    """Retorna soma de pagamentos agrupado por ID_PERFIL."""
    where_sql, params = montar_filtros_pagamentos(filtros)
    sql = INDICADORES_POR_PERFIL.format(filtros=where_sql)
    logger.info("Indicadores — pagamentos por perfil")
    return execute_query(sql, params)


def buscar_pagamentos_por_natureza(filtros: dict[str, Any]) -> list[dict[str, Any]]:
    """Retorna soma de pagamentos agrupado por NM_NATUREZA."""
    where_sql, params = montar_filtros_pagamentos(filtros)
    sql = INDICADORES_POR_NATUREZA.format(filtros=where_sql)
    logger.info("Indicadores — pagamentos por natureza")
    return execute_query(sql, params)


def buscar_pagamentos_por_doc_contabil(filtros: dict[str, Any]) -> list[dict[str, Any]]:
    """Retorna soma de pagamentos agrupado por NM_DOC_CONTABIL."""
    where_sql, params = montar_filtros_pagamentos(filtros)
    sql = INDICADORES_POR_DOC_CONTABIL.format(filtros=where_sql)
    logger.info("Indicadores — pagamentos por documento contábil")
    return execute_query(sql, params)


def buscar_evolucao_aplicacoes(filtros: dict[str, Any]) -> list[dict[str, Any]]:
    """Retorna evolução mensal de aplicações (yyyy-MM → valor)."""
    where_sql, params = montar_filtros_aplicacoes(filtros)
    params["nm_inf_contabil"] = APLICACAO_INF_CONTABIL_LIKE
    sql = INDICADORES_EVOLUCAO_APLICACOES.format(filtros=where_sql)
    logger.info("Indicadores — evolução aplicações mensal")
    return execute_query(sql, params)
