"""
services/indicadores_service.py
────────────────────────────────
Lógica de negócio para o endpoint consolidado /api/indicadores.

Responsabilidades:
  - Orquestrar chamadas ao repository de indicadores e aos services
    existentes (recebimentos) para montar a resposta completa
  - Agrupar naturezas pelos GRUPOS_NATUREZA já definidos em
    services/pagamentos_service.py (sem duplicar a lógica)
  - Calcular percentuais sobre o total
  - Retornar estrutura JSON consolidada pronta para o frontend

NÃO duplica regras de negócio:
  - Usa NATUREZA_PARA_GRUPO de pagamentos_service para agrupar naturezas
  - Usa perfil_key de utils/perfis para mapear ID_PERFIL → nome
  - Usa get_kpis de recebimentos_service para o total de recebimentos
  - Usa get_aplicacoes de aplicacoes_service para aplicações por perfil
"""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any

from queries.pagamentos_queries import STATUS_LIQUIDADOS, STATUS_PROGRAMADOS
from repositories.indicadores_repository import (
    buscar_evolucao_aplicacoes,
    buscar_evolucao_pagamentos_liquidados,
    buscar_evolucao_pagamentos_programados,
    buscar_pagamentos_por_doc_contabil,
    buscar_pagamentos_por_natureza,
    buscar_pagamentos_por_perfil,
    buscar_total_pagamentos_indicadores,
)
from services.aplicacoes_service import get_aplicacoes
from services.recebimentos_service import get_kpis
# Importa o mapa de grupos sem duplicar a definição
from services.pagamentos_service import NATUREZA_PARA_GRUPO, _normalizar_natureza
from utils.perfis import PERFIS_ORDER, perfil_key, perfil_sort_key

logger = logging.getLogger(__name__)

# Número máximo de naturezas/documentos a mostrar antes de agrupar em "Outros"
_TOP_N = 8


def _formatar_valor(valor: Decimal | float | None) -> float:
    if valor is None:
        return 0.0
    return round(float(valor), 2)


def _agrupar_naturezas(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Agrupa naturezas pelos GRUPOS_NATUREZA definidos em pagamentos_service.
    Retorna os top N grupos + 'Outros', com percentual calculado.
    """
    grupos: dict[str, float] = {}
    for row in rows:
        nm = _normalizar_natureza(row.get("NM_NATUREZA") or row.get("nm_natureza"))
        grupo = NATUREZA_PARA_GRUPO.get(nm, "Outros")
        valor = _formatar_valor(row.get("total_liquido"))
        grupos[grupo] = grupos.get(grupo, 0.0) + valor

    # Ordena por valor decrescente
    ordenados = sorted(grupos.items(), key=lambda x: x[1], reverse=True)
    total_geral = sum(v for _, v in ordenados) or 1.0

    resultado: list[dict[str, Any]] = []
    outros = 0.0
    for i, (nome, valor) in enumerate(ordenados):
        if i < _TOP_N:
            resultado.append({
                "natureza": nome,
                "valor": round(valor, 2),
                "percentual": round(valor / total_geral * 100, 1),
            })
        else:
            outros += valor

    if outros > 0:
        resultado.append({
            "natureza": "Outros",
            "valor": round(outros, 2),
            "percentual": round(outros / total_geral * 100, 1),
        })

    return resultado


def _agrupar_documentos(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Retorna top N documentos contábeis com percentual, agrupando o restante."""
    total_geral = sum(_formatar_valor(r.get("total_liquido")) for r in rows) or 1.0
    resultado: list[dict[str, Any]] = []
    outros = 0.0

    for i, row in enumerate(rows):
        valor = _formatar_valor(row.get("total_liquido"))
        if i < _TOP_N:
            resultado.append({
                "documento": row.get("nm_doc_contabil") or "SEM DOCUMENTO",
                "valor": round(valor, 2),
                "percentual": round(valor / total_geral * 100, 1),
            })
        else:
            outros += valor

    if outros > 0:
        resultado.append({
            "documento": "Outros",
            "valor": round(outros, 2),
            "percentual": round(outros / total_geral * 100, 1),
        })

    return resultado


def _perfis_pagamentos(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Mapeia ID_PERFIL → nome e retorna lista ordenada pela ordem canônica."""
    agregado: dict[str, float] = {}
    for row in rows:
        nome = perfil_key(row.get("ID_PERFIL"))
        valor = _formatar_valor(row.get("total_liquido"))
        agregado[nome] = agregado.get(nome, 0.0) + valor

    ordenados = sorted(agregado.items(), key=lambda x: perfil_sort_key(x[0]))
    return [{"perfil": nome, "valor": round(valor, 2)} for nome, valor in ordenados]


def _periodo_from_ano_mes(row: dict[str, Any]) -> str:
    """
    Monta a chave de período "yyyy-MM" a partir das colunas ano/mes
    retornadas pelas queries de evolução (INDICADORES_EVOLUCAO_PAG_*
    e INDICADORES_EVOLUCAO_APLICACOES) — ver docstring de
    queries/indicadores_queries.py: "Retorno de evolução:
    {ano: int, mes: int, total: float}".

    Retorna "" quando ano/mes vierem nulos, para a linha ser ignorada
    no merge (mesmo comportamento que antes com "periodo" ausente).
    """
    ano = row.get("ano")
    mes = row.get("mes")
    if ano is None or mes is None:
        return ""
    return f"{int(ano):04d}-{int(mes):02d}"


def _evolucao_mensal(
    pag_prog_rows: list[dict[str, Any]],
    pag_liq_rows: list[dict[str, Any]],
    rec_por_tipo: list[dict[str, Any]],
    apl_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Combina evolução mensal de pagamentos (programados + liquidados),
    recebimentos e aplicações em uma única lista ordenada por período
    (yyyy-MM). Cada item também expõe "ano"/"mes" como inteiros, já
    que é o formato nativo devolvido pelas queries (YEAR()/MONTH()).
    """
    periodos: dict[str, dict[str, float]] = {}

    def _acumular(periodo: str, campo: str, valor: float) -> None:
        if not periodo:
            return
        if periodo not in periodos:
            periodos[periodo] = {"pagamentos": 0.0, "recebimentos": 0.0, "aplicacoes": 0.0}
        periodos[periodo][campo] += valor

    # Pagamentos = programados + liquidados somados no mesmo período
    for row in pag_prog_rows:
        _acumular(_periodo_from_ano_mes(row), "pagamentos", _formatar_valor(row.get("total")))
    for row in pag_liq_rows:
        _acumular(_periodo_from_ano_mes(row), "pagamentos", _formatar_valor(row.get("total")))

    # rec_por_tipo vem do get_kpis() → cada item tem "competencia" (yyyy-MM)
    for row in rec_por_tipo:
        _acumular(row.get("competencia") or "", "recebimentos", _formatar_valor(row.get("total_recebido")))

    for row in apl_rows:
        _acumular(_periodo_from_ano_mes(row), "aplicacoes", _formatar_valor(row.get("total")))

    resultado: list[dict[str, Any]] = []
    for periodo, valores in sorted(periodos.items()):
        if not periodo:
            continue
        ano_str, mes_str = periodo.split("-")
        resultado.append({
            "periodo": periodo,
            "ano": int(ano_str),
            "mes": int(mes_str),
            "pagamentos": round(valores["pagamentos"], 2),
            "recebimentos": round(valores["recebimentos"], 2),
            "aplicacoes": round(valores["aplicacoes"], 2),
        })
    return resultado


def get_indicadores(
    data_inicio: str | None = None,
    data_fim: str | None = None,
    documento_contabil: str | None = None,
) -> dict[str, Any]:
    """
    Retorna todos os dados consolidados para a página Indicadores.

    Returns:
        {
            "totais": {
                "pagamentos": float,
                "recebimentos": float,
                "aplicacoes": float,
                "saldo": float
            },
            "evolucao": [
                {"periodo": "yyyy-MM", "ano": int, "mes": int, "pagamentos": float,
                 "recebimentos": float, "aplicacoes": float}
            ],
            "por_perfil": [{"perfil": str, "valor": float}],
            "por_natureza": [{"natureza": str, "valor": float, "percentual": float}],
            "por_documento": [{"documento": str, "valor": float, "percentual": float}],
            "aplicacoes_por_perfil": [{"perfil": str, "valor": float}],
            "recebimentos_por_tipo": [{"tipo": str, "valor": float}]
        }
    """
    # Filtros de datas compartilhados para as queries de pagamentos
    filtros_pag_todos = {
        "status": STATUS_PROGRAMADOS + STATUS_LIQUIDADOS,
        "data_inicio": data_inicio,
        "data_fim": data_fim,
        "documento_contabil": documento_contabil,
    }
    # Evolução de pagamentos programados — mesma referência de data
    # usada em pagamentos_service.get_programados (MF.DT_VENCIMENTO,
    # coluna padrão de montar_filtros_pagamentos).
    filtros_prog_evolucao = {
        "status": STATUS_PROGRAMADOS,
        "data_inicio": data_inicio,
        "data_fim": data_fim,
        "documento_contabil": documento_contabil,
    }
    # Evolução de pagamentos liquidados — mesma referência de data
    # (DT_REF) usada em pagamentos_service.get_liquidados, para o
    # filtro bater com o agrupamento YEAR/MONTH(DT_REF) da query.
    filtros_liq = {
        "status": STATUS_LIQUIDADOS,
        "data_inicio": data_inicio,
        "data_fim": data_fim,
        "documento_contabil": documento_contabil,
        "coluna_data": "CASE WHEN LMN.DT_IDENT_REC IS NULL THEN LMF.DT_LIQUIDACAO ELSE LMN.DT_IDENT_REC END",
    }
    filtros_apl = {
        "data_inicio": data_inicio,
        "data_fim": data_fim,
    }

    logger.info(
        "Buscando indicadores — data_inicio=%s, data_fim=%s, doc=%s",
        data_inicio,
        data_fim,
        documento_contabil,
    )

    # ── Totais ───────────────────────────────────────────────────────
    # Pagamentos: usa todos os status (programados + liquidados)
    total_pagamentos = buscar_total_pagamentos_indicadores(filtros_pag_todos)

    # Recebimentos: usa KPIs existentes (sem filtro de período — agrega tudo)
    # Quando há filtros de data, os KPIs globais não refletem o período;
    # nesse caso usamos a soma da evolução mensal filtrada.
    kpis_rec = get_kpis()
    por_tipo_rec = kpis_rec.get("por_tipo", [])

    # Aplicações: usa get_aplicacoes com os filtros de data
    resultado_apl = get_aplicacoes(
        data_inicio=data_inicio,
        data_fim=data_fim,
    )
    total_aplicacoes = sum(
        v for k, v in (resultado_apl.get("totais_por_perfil") or {}).items()
        if isinstance(v, (int, float))
    )

    # ── Evolução mensal ──────────────────────────────────────────────
    pag_prog_evolucao_rows = buscar_evolucao_pagamentos_programados(filtros_prog_evolucao)
    pag_liq_evolucao_rows = buscar_evolucao_pagamentos_liquidados(filtros_liq)
    apl_evolucao_rows = buscar_evolucao_aplicacoes(filtros_apl)
    evolucao = _evolucao_mensal(
        pag_prog_evolucao_rows,
        pag_liq_evolucao_rows,
        por_tipo_rec,
        apl_evolucao_rows,
    )

    # Recebimentos total = soma da evolução mensal (filtrável por período)
    total_recebimentos = sum(r["recebimentos"] for r in evolucao)

    # ── Gráficos de pagamentos ───────────────────────────────────────
    perfil_rows = buscar_pagamentos_por_perfil(filtros_pag_todos)
    por_perfil = _perfis_pagamentos(perfil_rows)

    natureza_rows = buscar_pagamentos_por_natureza(filtros_pag_todos)
    por_natureza = _agrupar_naturezas(natureza_rows)

    doc_rows = buscar_pagamentos_por_doc_contabil(filtros_pag_todos)
    por_documento = _agrupar_documentos(doc_rows)

    # ── Aplicações por perfil ────────────────────────────────────────
    totais_por_perfil_apl = resultado_apl.get("totais_por_perfil") or {}
    aplicacoes_por_perfil = [
        {"perfil": perfil, "valor": round(float(valor), 2)}
        for perfil, valor in sorted(
            totais_por_perfil_apl.items(),
            key=lambda x: perfil_sort_key(x[0]),
        )
        if float(valor or 0) > 0
    ]

    # ── Recebimentos por tipo ────────────────────────────────────────
    # Usa o campo por_tipo dos KPIs de recebimentos — soma todas as
    # competências para obter o total por tipo de arrecadação.
    tipos_rec: dict[str, float] = {
        "Contribuições": 0.0,
        "Taxa de Carregamento": 0.0,
        "Portabilidade": 0.0,
    }
    for row in por_tipo_rec:
        tipos_rec["Contribuições"] += _formatar_valor(row.get("arrecadacao_previdenciaria"))
        tipos_rec["Taxa de Carregamento"] += _formatar_valor(row.get("taxa_carregamento"))
        tipos_rec["Portabilidade"] += _formatar_valor(row.get("portabilidade"))

    recebimentos_por_tipo = [
        {"tipo": tipo, "valor": round(valor, 2)}
        for tipo, valor in tipos_rec.items()
        if valor > 0
    ]

    # ── Saldo ────────────────────────────────────────────────────────
    saldo = round(total_recebimentos - total_pagamentos - total_aplicacoes, 2)

    return {
        "totais": {
            "pagamentos": round(total_pagamentos, 2),
            "recebimentos": round(total_recebimentos, 2),
            "aplicacoes": round(total_aplicacoes, 2),
            "saldo": saldo,
        },
        "evolucao": evolucao,
        "por_perfil": por_perfil,
        "por_natureza": por_natureza,
        "por_documento": por_documento,
        "aplicacoes_por_perfil": aplicacoes_por_perfil,
        "recebimentos_por_tipo": recebimentos_por_tipo,
    }
