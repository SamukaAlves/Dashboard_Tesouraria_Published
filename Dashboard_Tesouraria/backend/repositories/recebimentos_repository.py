"""
repositories/recebimentos_repository.py
───────────────────────────────────────
Acesso a dados de recebimentos (arrecadações).

Monta CTE + filtros e executa via database.execute_query.
"""

from __future__ import annotations

import logging
from typing import Any

from config.database import execute_query
from queries.recebimentos_queries import (
    CTE_BASE,
    RECEBIMENTOS_BOLETOS_IDENTIFICADOS,
    RECEBIMENTOS_DEPOSITOS_A_CLASSIFICAR,
    RECEBIMENTOS_KPIS,
    RECEBIMENTOS_LISTA_PAGINADA,
    RECEBIMENTOS_TOTAL,
)
from utils.filters import montar_filtros_depositos_a_classificar, montar_filtros_recebimentos

logger = logging.getLogger(__name__)


def buscar_recebimentos(
    filtros: dict[str, Any],
    page: int = 1,
    page_size: int = 100,
) -> list[dict[str, Any]]:
    """
    Retorna lista de recebimentos com filtros dinâmicos aplicados.

    Args:
        filtros: dicionário com chaves opcionais:
            data_inicio, data_fim, tipo

    Returns:
        Lista de dicionários — um por linha da CTE OPERACOES.
    """
    where_sql, params = montar_filtros_recebimentos(filtros)
    params = {
        **params,
        "offset": max(page - 1, 0) * page_size,
        "limit": page_size,
    }
    sql = RECEBIMENTOS_LISTA_PAGINADA.format(cte=CTE_BASE, filtros=where_sql)
    logger.info(
        "Buscando recebimentos — data_inicio=%s, data_fim=%s, tipo=%s, page=%s, page_size=%s",
        filtros.get("data_inicio"),
        filtros.get("data_fim"),
        filtros.get("tipo"),
        page,
        page_size,
    )
    return execute_query(sql, params)


def buscar_total_recebimentos(filtros: dict[str, Any]) -> int:
    """
    Retorna a contagem total de registros de recebimentos após aplicar os filtros.
    """
    where_sql, params = montar_filtros_recebimentos(filtros)
    sql = RECEBIMENTOS_TOTAL.format(cte=CTE_BASE, filtros=where_sql)
    rows = execute_query(sql, params)
    if rows:
        return int(rows[0].get("total_registros", 0) or 0)
    return 0


def buscar_kpis_recebimentos() -> list[dict[str, Any]]:
    """
    Retorna KPIs de recebimentos agrupados por competência (ano/mês).

    Cada linha contém:
        ano, mes, total_recebido, arrecadacao_previdenciaria,
        taxa_carregamento, portabilidade

    (RECEBIMENTOS_KPIS agrupa por YEAR(DATA_APLICACAO)/MONTH(DATA_APLICACAO)
    — não existe mais uma coluna "competencia" pronta vinda do SQL; quem
    precisar da string "yyyy-MM" monta a partir de ano/mes, ver
    services/recebimentos_service.py::_competencia_from_row.)
    """
    sql = RECEBIMENTOS_KPIS.format(cte=CTE_BASE)
    logger.info("Buscando KPIs de recebimentos")
    return execute_query(sql)


def buscar_boletos_identificados(data_inicio: str, data_fim: str) -> list[dict[str, Any]]:
    """
    Retorna a base de "Boletos e Identificados Manualmente" — consulta
    fornecida especificamente para este painel (ver
    queries/recebimentos_queries.py::RECEBIMENTOS_BOLETOS_IDENTIFICADOS).

    Diferente de CTE_BASE/OPERACOES (usado por buscar_recebimentos):
    aqui o filtro de origem/documento (ORDEM BANCÁRIA, RECEBIMENTOS,
    PAG/REC ELETRÔNICO) e a classificação NM_NATUREZA_GRUPO_1 são
    regras próprias desta consulta — não reaproveitar CTE_BASE aqui.

    data_inicio/data_fim são obrigatórios (YYYY-MM-DD) — a consulta
    original tinha o período fixo em código; agora é sempre
    parametrizado pelo backend via bind, nunca concatenado na string SQL.
    """
    params = {"data_inicio": data_inicio, "data_fim": data_fim}
    logger.info(
        "Buscando boletos e identificados manualmente — data_inicio=%s, data_fim=%s",
        data_inicio,
        data_fim,
    )
    return execute_query(RECEBIMENTOS_BOLETOS_IDENTIFICADOS, params)


def buscar_depositos_a_classificar(filtros: dict[str, Any]) -> list[dict[str, Any]]:
    """
    Retorna a base de "Depósitos a Classificar" (NF.NM_NATUREZA =
    'R-DEPÓSITOS A CLASSIFICAR'). Filtro de data opcional — ver
    utils.filters.montar_filtros_depositos_a_classificar.

    Não aplica NATUREZAS_EXCLUIDAS_PROGRAMADOS/LIQUIDADOS — consulta
    independente das regras de Pagamentos, como pedido.
    """
    where_sql, params = montar_filtros_depositos_a_classificar(filtros)
    sql = RECEBIMENTOS_DEPOSITOS_A_CLASSIFICAR.format(filtros=where_sql)
    logger.info(
        "Buscando depósitos a classificar — data_inicio=%s, data_fim=%s",
        filtros.get("data_inicio"),
        filtros.get("data_fim"),
    )
    return execute_query(sql, params)
