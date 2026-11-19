"""
services/recebimentos_service.py
────────────────────────────────
Lógica de negócio para recebimentos (arrecadações).

Responsabilidades:
  - Formatar dados brutos do repository para a resposta JSON
  - Calcular KPIs: total recebido, arrecadação previdenciária,
    taxa de carregamento, portabilidade
  - Calcular variação percentual mês atual vs anterior
  - Montar resposta {"data": [...], "kpis": {...}, "por_tipo": [...]}
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from repositories.recebimentos_repository import (
    buscar_boletos_identificados,
    buscar_depositos_a_classificar,
    buscar_kpis_recebimentos,
    buscar_recebimentos,
    buscar_total_recebimentos,
)
from utils.perfis import perfil_key

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────────────────────────────
# Helpers de formatação
# ──────────────────────────────────────────────────────────────────────


def _formatar_data(valor: date | datetime | None) -> str | None:
    """Converte date/datetime → dd/MM/yyyy."""
    if valor is None:
        return None
    if isinstance(valor, datetime):
        return valor.strftime("%d/%m/%Y")
    return valor.strftime("%d/%m/%Y")


def _formatar_valor(valor: Decimal | float | int | None) -> float:
    """Converte Decimal/None → float para serialização JSON."""
    if valor is None:
        return 0.0
    return float(valor)


def _calcular_variacao(atual: float, anterior: float) -> float | None:
    """
    Calcula variação percentual entre dois valores.
    Retorna None se o anterior for zero (evita divisão por zero).
    """
    if anterior == 0:
        return None
    return round(((atual - anterior) / anterior) * 100, 2)


def _formatar_registro_recebimento(row: dict[str, Any]) -> dict[str, Any]:
    """Formata um registro individual de recebimento para a resposta JSON."""
    return {
        "data_aplicacao": _formatar_data(row.get("DATA_APLICACAO")),
        "nm_natureza": row.get("NM_NATUREZA"),
        "id_plano": row.get("ID_PLANO"),
        "nr_documento": row.get("NR_DOCUMENTO"),
        "nm_documento": row.get("NM_DOCUMENTO"),
        "vl_bruto": _formatar_valor(row.get("VL_BRUTO")),
        "vl_liquido": _formatar_valor(row.get("VL_LIQUIDO")),
        "status_descricao": row.get("STATUS_DESCRICAO"),
        "sg_pessoa": row.get("SG_PESSOA"),
        "nm_pessoa": row.get("NM_PESSOA"),
    }


# ──────────────────────────────────────────────────────────────────────
# Funções públicas
# ──────────────────────────────────────────────────────────────────────


def get_recebimentos(
    data_inicio: str | None = None,
    data_fim: str | None = None,
    tipo: str | None = None,
    page: int = 1,
    page_size: int = 100,
    incluir_kpis: bool = False,
) -> dict[str, Any]:
    """
    Retorna lista de recebimentos com filtros aplicados e KPIs.

    Returns:
        {
            "data": [...],
            "kpis": {
                "total_recebido": float,
                "arrecadacao_previdenciaria": float,
                "taxa_carregamento": float,
                "portabilidade": float,
                "variacao_percentual": float | null
            },
            "por_tipo": [
                {"competencia": "yyyy-MM", "total_recebido": float, ...}
            ]
        }
    """
    filtros: dict[str, Any] = {
        "data_inicio": data_inicio,
        "data_fim": data_fim,
        "tipo": tipo,
    }

    logger.info("Buscando recebimentos")

    # ── Dados detalhados ────────────────────────────────────────────
    rows = buscar_recebimentos(filtros, page=page, page_size=page_size)
    data = [_formatar_registro_recebimento(r) for r in rows]

    total_registros = buscar_total_recebimentos(filtros)
    total_paginas = max((total_registros + page_size - 1) // page_size, 1) if total_registros else 0

    # ── KPIs ────────────────────────────────────────────────────────
    if incluir_kpis:
        kpis_rows = buscar_kpis_recebimentos()
        kpis_resultado = _montar_kpis(kpis_rows)
    else:
        kpis_resultado = {
            "kpis": None,
            "por_tipo": [],
        }

    return {
        "data": data,
        "kpis": kpis_resultado["kpis"],
        "por_tipo": kpis_resultado["por_tipo"],
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total_registros": total_registros,
            "total_paginas": total_paginas,
        },
    }


def get_kpis() -> dict[str, Any]:
    """
    Retorna apenas os KPIs de recebimentos (sem dados detalhados).
    Útil para o dashboard que precisa só dos indicadores.

    Returns:
        {
            "kpis": {...},
            "por_tipo": [...]
        }
    """
    logger.info("Buscando KPIs de recebimentos")
    kpis_rows = buscar_kpis_recebimentos()
    return _montar_kpis(kpis_rows)


# ──────────────────────────────────────────────────────────────────────
# Boletos e Identificados Manualmente
# ──────────────────────────────────────────────────────────────────────


def _tipo_recebimento(nm_documento_tableau: str | None) -> str:
    """
    tipo_recebimento — campo calculado no BACKEND (Python), não em SQL:

        AUTOMÁTICO  quando NM_DOCUMENTO_TABLEAU == 'RECEBIMENTOS'
        MANUAL      qualquer outro valor

    (cobre tanto 'O.B.' quanto qualquer outro rótulo — a query já
    reduz 'PAG/REC ELETRÔNICO' para 'RECEBIMENTOS' no CASE de
    NM_DOCUMENTO_TABLEAU, então na prática só sobra 'O.B.' vs
    'RECEBIMENTOS', mas a regra é genérica por segurança.)
    """
    if (nm_documento_tableau or "").strip().upper() == "RECEBIMENTOS":
        return "AUTOMÁTICO"
    return "MANUAL"


def _classificar_pga_plano(id_perfil: Any) -> str:
    """
    PGA:   ID_PERFIL == 2
    PLANO: qualquer outro ID_PERFIL (3, 4, 5, 6, 7, 8, 9, ou não mapeado)
    """
    try:
        return "PGA" if int(id_perfil) == 2 else "PLANO"
    except (TypeError, ValueError):
        return "PLANO"


def _formatar_registro_boleto_identificado(row: dict[str, Any]) -> dict[str, Any]:
    """
    Formata um registro de RECEBIMENTOS_BOLETOS_IDENTIFICADOS.

    O nome de exibição do perfil vem exclusivamente de perfil_key()
    (PERFIL_MAP oficial, utils/perfis.py) — a query não faz nenhum
    CASE de ID_PERFIL, só devolve o ID cru em ID_PERFIL.

    tipo_recebimento e pga_ou_plano também são calculados aqui, no
    Python — não em SQL — para não duplicar regra entre banco e
    backend (ver _tipo_recebimento / _classificar_pga_plano).
    """
    id_perfil = row.get("ID_PERFIL")
    nm_documento = row.get("NM_DOCUMENTO_TABLEAU")
    return {
        "sg_pessoa": row.get("SG_PESSOA"),
        "ic_origem": row.get("IC_ORIGEM"),
        "dt_liquidacao": _formatar_data(row.get("DT_LIQUIDACAO")),
        "nm_documento": nm_documento,
        "natureza_grupo": row.get("NM_NATUREZA_GRUPO_1"),
        "id_perfil": id_perfil,
        "perfil": perfil_key(id_perfil),
        "tipo_recebimento": _tipo_recebimento(nm_documento),
        "pga_ou_plano": _classificar_pga_plano(id_perfil),
        "vl_liquido": _formatar_valor(row.get("VL_LIQUIDO")),
    }


def get_boletos_identificados(
    data_inicio: str,
    data_fim: str,
    tipo_recebimento: str | None = None,
    perfis: list[str] | None = None,
) -> dict[str, Any]:
    """
    Retorna a base de "Boletos e Identificados Manualmente".

    Regras de negócio preservadas exatamente como fornecidas:
    - IC_STATUS IN (3, 4); IC_ORIGEM IN ('PRE', 'WEB')
    - Identificação por ORDEM BANCÁRIA / RECEBIMENTOS / PAG-REC ELETRÔNICO
    - DATA_APLICACAO = DT_IDENT_REC ?? DT_LIQUIDACAO
    - Classificação NM_NATUREZA_GRUPO_1 (PGA / FCBE / 0 PERFIL / PERFIS)
    - Soma de VL_LIQUIDO, agrupada por perfil

    A única mudança em relação à consulta original é a classificação
    de perfil: em vez do CASE de ID_PERFIL, o backend converte via
    PERFIL_MAP (perfil_key) — ver _formatar_registro_boleto_identificado.

    data_inicio/data_fim: obrigatórios (YYYY-MM-DD) — antes fixos no
    SQL ('2026-08-01' a '2026-09-01'), agora sempre vindos do filtro
    da tela, aplicados via parâmetro SQL (nunca concatenados na string).

    tipo_recebimento: filtro opcional, "MANUAL" ou "AUTOMÁTICO"
    (case-insensitive) — aplicado em Python sobre o campo calculado
    tipo_recebimento, não em SQL.

    perfis: filtro opcional — lista de nomes de perfil (ex.: ["PGA",
    "FCBE"]) já convertidos via PERFIL_MAP. Aplicado em Python sobre o
    campo "perfil" já formatado, para não duplicar o PERFIL_MAP em SQL.

    Os agregados por_tipo/por_perfil e os totais pga/plano são
    calculados sobre o MESMO conjunto de dados já filtrado — garante
    que tabela, totais e gráficos nunca divirjam entre si (mesma
    origem, um único cálculo).

    Returns:
        {
            "data": [...linhas filtradas...],
            "totais": {"total_registros", "geral", "pga", "plano",
                       "vl_liquido" (alias de "geral", compat.)},
            "por_tipo": [{"tipo": "AUTOMÁTICO"|"MANUAL", "valor": float}],
            "por_perfil": [{"perfil": str, "valor": float}],
        }
    """
    logger.info(
        "Buscando boletos e identificados manualmente — tipo=%s, perfis=%s",
        tipo_recebimento,
        perfis,
    )
    rows = buscar_boletos_identificados(data_inicio, data_fim)
    data = [_formatar_registro_boleto_identificado(r) for r in rows]

    if tipo_recebimento:
        alvo = tipo_recebimento.strip().upper()
        data = [d for d in data if d["tipo_recebimento"] == alvo]

    if perfis:
        alvo_perfis = {p.strip().upper() for p in perfis if p and p.strip()}
        if alvo_perfis:
            data = [d for d in data if (d["perfil"] or "").strip().upper() in alvo_perfis]

    total_geral = round(sum(d["vl_liquido"] for d in data), 2)
    total_pga = round(sum(d["vl_liquido"] for d in data if d["pga_ou_plano"] == "PGA"), 2)
    total_plano = round(sum(d["vl_liquido"] for d in data if d["pga_ou_plano"] == "PLANO"), 2)

    por_tipo_acumulado: dict[str, float] = {}
    por_perfil_acumulado: dict[str, float] = {}
    for d in data:
        por_tipo_acumulado[d["tipo_recebimento"]] = (
            por_tipo_acumulado.get(d["tipo_recebimento"], 0.0) + d["vl_liquido"]
        )
        nome_perfil = d["perfil"] or "SEM PERFIL"
        por_perfil_acumulado[nome_perfil] = (
            por_perfil_acumulado.get(nome_perfil, 0.0) + d["vl_liquido"]
        )

    por_tipo = [
        {"tipo": tipo, "valor": round(valor, 2)}
        for tipo, valor in sorted(por_tipo_acumulado.items(), key=lambda kv: -kv[1])
    ]
    por_perfil = [
        {"perfil": perfil, "valor": round(valor, 2)}
        for perfil, valor in sorted(por_perfil_acumulado.items(), key=lambda kv: -kv[1])
    ]

    return {
        "data": data,
        "totais": {
            "total_registros": len(data),
            "geral": total_geral,
            "pga": total_pga,
            "plano": total_plano,
            "vl_liquido": total_geral,  # alias — compat. com a tela já existente
        },
        "por_tipo": por_tipo,
        "por_perfil": por_perfil,
    }


# ──────────────────────────────────────────────────────────────────────
# Depósitos a Classificar
# ──────────────────────────────────────────────────────────────────────


def _formatar_registro_deposito(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "natureza": row.get("NATUREZA"),
        "dt_liquidacao": _formatar_data(row.get("DT_LIQUIDACAO")),
        "vl_liquido": _formatar_valor(row.get("VL_LIQUIDO")),
    }


def get_depositos_a_classificar(
    data_inicio: str | None = None,
    data_fim: str | None = None,
) -> dict[str, Any]:
    """
    Retorna os depósitos ainda não classificados
    (NF.NM_NATUREZA = 'R-DEPÓSITOS A CLASSIFICAR').

    Não aplica a lista de naturezas excluídas de Pagamentos — consulta
    independente, como especificado.

    data_inicio/data_fim são opcionais aqui (a consulta original não
    tinha filtro de data nenhum); quando omitidos, devolve tudo, igual
    ao comportamento original.
    """
    filtros = {"data_inicio": data_inicio, "data_fim": data_fim}
    logger.info("Buscando depósitos a classificar")
    rows = buscar_depositos_a_classificar(filtros)
    data = [_formatar_registro_deposito(r) for r in rows]
    total_liquido = round(sum(d["vl_liquido"] for d in data), 2)

    return {
        "data": data,
        "totais": {
            "total_registros": len(data),
            "vl_liquido": total_liquido,
        },
    }


# ──────────────────────────────────────────────────────────────────────
# Montagem de KPIs
# ──────────────────────────────────────────────────────────────────────


def _competencia_from_row(row: dict[str, Any]) -> str | None:
    """
    Monta a string de competência (yyyy-MM) a partir das colunas
    ano/mes retornadas por RECEBIMENTOS_KPIS (YEAR/MONTH(DATA_APLICACAO)).

    A query não retorna mais uma coluna "competencia" pronta (era
    CONVERT(VARCHAR(7), ..., 120) antes) — agora vêm ano e mes como
    inteiros separados, então montamos a string aqui.
    """
    ano = row.get("ano")
    mes = row.get("mes")
    if ano is None or mes is None:
        return None
    return f"{int(ano):04d}-{int(mes):02d}"


def _montar_kpis(kpis_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Monta a estrutura de KPIs a partir das linhas agrupadas por competência.

    A 1ª linha (ordenada DESC) é o mês mais recente.
    A 2ª linha é o mês anterior — usado para calcular variação percentual.
    """
    # Lista formatada por competência
    por_tipo = [
        {
            "competencia": _competencia_from_row(row),
            "total_recebido": _formatar_valor(row.get("total_recebido")),
            "arrecadacao_previdenciaria": _formatar_valor(
                row.get("arrecadacao_previdenciaria")
            ),
            "taxa_carregamento": _formatar_valor(row.get("taxa_carregamento")),
            "portabilidade": _formatar_valor(row.get("portabilidade")),
        }
        for row in kpis_rows
    ]

    # KPIs do mês atual (1ª linha) e variação vs anterior (2ª linha)
    if por_tipo:
        mes_atual = por_tipo[0]
        total_atual = mes_atual["total_recebido"]
        total_anterior = por_tipo[1]["total_recebido"] if len(por_tipo) > 1 else 0
        variacao = _calcular_variacao(total_atual, total_anterior)

        kpis = {
            "competencia_referencia": mes_atual["competencia"],
            "total_recebido": total_atual,
            "arrecadacao_previdenciaria": mes_atual["arrecadacao_previdenciaria"],
            "taxa_carregamento": mes_atual["taxa_carregamento"],
            "portabilidade": mes_atual["portabilidade"],
            "variacao_percentual": variacao,
        }
    else:
        kpis = {
            "competencia_referencia": None,
            "total_recebido": 0.0,
            "arrecadacao_previdenciaria": 0.0,
            "taxa_carregamento": 0.0,
            "portabilidade": 0.0,
            "variacao_percentual": None,
        }

    return {"kpis": kpis, "por_tipo": por_tipo}
