from typing import Any
import logging

from config.database import execute_query
from queries.aplicacoes_queries import APLICACAO_INF_CONTABIL_LIKE, APLICACOES_BASE
from utils.filters import montar_filtros_aplicacoes

logger = logging.getLogger(__name__)


def buscar_aplicacoes(filtros: dict[str, Any]) -> list[dict[str, Any]]:
    where_sql, params = montar_filtros_aplicacoes(filtros)
    sql = APLICACOES_BASE.format(filtros=where_sql)
    
    # Injeta o parâmetro da informação contábil
    params["nm_inf_contabil"] = APLICACAO_INF_CONTABIL_LIKE

    logger.info(
        "Buscando aplicações — status=%s, data_inicio=%s, data_fim=%s",
        filtros.get("status"),
        filtros.get("data_inicio"),
        filtros.get("data_fim"),
    )
    return execute_query(sql, params)