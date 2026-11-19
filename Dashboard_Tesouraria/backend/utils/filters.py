"""
utils/filters.py
────────────────
Montagem dinâmica de cláusulas WHERE para queries parametrizadas.

Cada função retorna uma tupla (where_sql, params) onde:
  - where_sql é a string SQL com placeholders nomeados (:param)
  - params é o dicionário de valores para bind

REGRA: nunca concatenar valores diretamente — tudo via parâmetros.
"""

from __future__ import annotations

from typing import Any

from queries.recebimentos_queries import GRUPOS_TIPO


def montar_filtros_pagamentos(
    filtros: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """
    Monta filtros dinâmicos para a query de pagamentos.

    Filtros suportados:
        - status: list[int]           → IC_STATUS IN (...)
        - data_inicio: str (YYYY-MM-DD)  → DT_VENCIMENTO >= ...
        - data_fim: str (YYYY-MM-DD)     → DT_VENCIMENTO <= ...
        - documento_contabil: str        → NR_DOC_CONTABIL = ...
        - excluir_naturezas: list[str]   → NF.NM_NATUREZA NOT IN (...)
          (cada tela passa sua própria lista — ver
          queries/pagamentos_queries.py::NATUREZAS_EXCLUIDAS_PROGRAMADOS
          e ::NATUREZAS_EXCLUIDAS_LIQUIDADOS)
        - apenas_naturezas: list[str]    → NF.NM_NATUREZA IN (...)
          (inclusão exclusiva — oposto de excluir_naturezas; usado por
          get_resgates() em services/pagamentos_service.py)
        - apenas_perfis: list[int]       → MFN.ID_PERFIL IN (...)
          (filtro opcional de perfil, usado por Programados e Resgates)
        - coluna_data: str               → coluna usada nos filtros de
          data acima (default "MF.DT_VENCIMENTO"; Pagamentos Liquidados
          passa "LMF.DT_LIQUIDACAO"). Definida pela camada de serviço,
          nunca vem de request/input do usuário — não é injeção de SQL.
    """
    condicoes: list[str] = []
    params: dict[str, Any] = {}
    coluna_data = filtros.get("coluna_data", "MF.DT_VENCIMENTO")

    # ── Status (lista) ──────────────────────────────────────────────
    status_list = filtros.get("status")
    if status_list:
        placeholders = []
        for i, s in enumerate(status_list):
            key = f"status_{i}"
            placeholders.append(f":{key}")
            params[key] = s
        condicoes.append(f"MF.IC_STATUS IN ({', '.join(placeholders)})")

    # ── Data início ─────────────────────────────────────────────────
    if filtros.get("data_inicio"):
        condicoes.append(
            f"CAST({coluna_data} AS DATE) >= CAST(:data_inicio AS DATE)"
        )
        params["data_inicio"] = filtros["data_inicio"]

    # ── Data fim ────────────────────────────────────────────────────
    if filtros.get("data_fim"):
        condicoes.append(
            f"CAST({coluna_data} AS DATE) <= CAST(:data_fim AS DATE)"
        )
        params["data_fim"] = filtros["data_fim"]

    # ── Documento contábil ──────────────────────────────────────────
    if filtros.get("documento_contabil"):
        condicoes.append("MF.NR_DOC_CONTABIL = :documento_contabil")
        params["documento_contabil"] = filtros["documento_contabil"]

    # ── Exclusão de naturezas (por tela — ver docstring acima) ───────
    # UPPER/LTRIM/RTRIM dos dois lados: blindagem contra diferenças de
    # caixa ou espaços em branco no dado vindo do banco (ex.: coluna
    # CHAR com padding) que fariam a comparação exata falhar
    # silenciosamente e a natureza aparecer mesmo devendo ser excluída.
    naturezas_excluidas = filtros.get("excluir_naturezas")
    if naturezas_excluidas:
        placeholders = []
        for i, nat in enumerate(naturezas_excluidas):
            key = f"nat_excl_{i}"
            placeholders.append(f":{key}")
            params[key] = nat.strip().upper()
        condicoes.append(
            f"UPPER(LTRIM(RTRIM(NF.NM_NATUREZA))) NOT IN ({', '.join(placeholders)})"
        )

    # ── Inclusão exclusiva de naturezas (ex.: aba Resgates) ──────────
    # Oposto do filtro acima: em vez de excluir uma lista, só deixa
    # passar quem está nela — usado por get_resgates() com
    # GRUPOS_NATUREZA["RESGATES"], a mesma classificação já usada em
    # grupo_natureza (_formatar_registro), sem duplicar a lista em SQL.
    naturezas_incluidas = filtros.get("apenas_naturezas")
    if naturezas_incluidas:
        placeholders = []
        for i, nat in enumerate(naturezas_incluidas):
            key = f"nat_incl_{i}"
            placeholders.append(f":{key}")
            params[key] = nat.strip().upper()
        condicoes.append(
            f"UPPER(LTRIM(RTRIM(NF.NM_NATUREZA))) IN ({', '.join(placeholders)})"
        )

    # ── Filtro por perfil (opcional, múltiplo) ───────────────────────
    # MFN.ID_PERFIL IN (...) — aplicado no WHERE, antes do pivô em
    # Python, para filtrar o quanto antes (menos linhas trafegando do
    # banco pro backend).
    perfis_filtro = filtros.get("apenas_perfis")
    if perfis_filtro:
        placeholders = []
        for i, perfil in enumerate(perfis_filtro):
            key = f"perfil_{i}"
            placeholders.append(f":{key}")
            params[key] = int(perfil)
        condicoes.append(f"MFN.ID_PERFIL IN ({', '.join(placeholders)})")

    where_sql = ""
    if condicoes:
        where_sql = "AND " + "\n    AND ".join(condicoes)

    return where_sql, params


def montar_filtros_recebimentos(
    filtros: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """
    Monta filtros dinâmicos para a query de recebimentos (sobre a CTE OPERACOES).

    Filtros suportados:
        - data_inicio: str (YYYY-MM-DD) → DATA_APLICACAO >= ...
        - data_fim: str (YYYY-MM-DD)    → DATA_APLICACAO <= ...
        - tipo: str                      → NM_NATUREZA LIKE pattern
    """
    condicoes: list[str] = []
    params: dict[str, Any] = {}

    # ── Data início ─────────────────────────────────────────────────
    if filtros.get("data_inicio"):
        condicoes.append(
            "CAST(DATA_APLICACAO AS DATE) >= CAST(:data_inicio AS DATE)"
        )
        params["data_inicio"] = filtros["data_inicio"]

    # ── Data fim ────────────────────────────────────────────────────
    if filtros.get("data_fim"):
        condicoes.append(
            "CAST(DATA_APLICACAO AS DATE) <= CAST(:data_fim AS DATE)"
        )
        params["data_fim"] = filtros["data_fim"]

    # ── Tipo (LIKE dinâmico) ────────────────────────────────────────
    tipo = filtros.get("tipo")
    if tipo and tipo in GRUPOS_TIPO:
        condicoes.append("NM_NATUREZA LIKE :tipo_like")
        params["tipo_like"] = GRUPOS_TIPO[tipo]

    where_sql = ""
    if condicoes:
        where_sql = "WHERE " + "\n      AND ".join(condicoes)

    return where_sql, params


def montar_filtros_aplicacoes(
    filtros: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """
    Monta filtros dinâmicos para a query de aplicações.

    Filtros suportados:
        - data_inicio: str (YYYY-MM-DD) → DT_VENCIMENTO >=
        - data_fim: str (YYYY-MM-DD)    → DT_VENCIMENTO <=

    Retorna (where_sql_sem_WHERE, params) — o placeholder {filtros}
    nas queries de aplicações já está dentro de um WHERE existente,
    então o fragmento começa com AND (diferente de recebimentos que
    usa CTE e começa com WHERE).
    """
    condicoes: list[str] = []
    params: dict[str, Any] = {}

    if filtros.get("data_inicio"):
        condicoes.append(
            "MF.DT_VENCIMENTO >= CAST(:data_inicio AS DATE)"
        )
        params["data_inicio"] = filtros["data_inicio"]

    if filtros.get("data_fim"):
        condicoes.append(
            "MF.DT_VENCIMENTO < DATEADD(day, 1, CAST(:data_fim AS DATE))"
        )
        params["data_fim"] = filtros["data_fim"]

    where_sql = ""
    if condicoes:
        where_sql = "AND " + "\n    AND ".join(condicoes)

    return where_sql, params


def montar_filtros_depositos_a_classificar(
    filtros: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """
    Filtro de data opcional para RECEBIMENTOS_DEPOSITOS_A_CLASSIFICAR.

    A consulta original (fornecida pelo usuário) não tinha nenhum
    filtro de data — isto só existe para permitir que a tela restrinja
    o período quando o usuário escolher, sem quebrar o caso sem filtro
    (nenhuma data informada → cláusula vazia, comportamento idêntico
    ao original).

    Filtros suportados:
        - data_inicio: str (YYYY-MM-DD) → LMF.DT_LIQUIDACAO >=
        - data_fim: str (YYYY-MM-DD)    → LMF.DT_LIQUIDACAO <=
    """
    condicoes: list[str] = []
    params: dict[str, Any] = {}

    if filtros.get("data_inicio"):
        condicoes.append(
            "CAST(LMF.DT_LIQUIDACAO AS DATE) >= CAST(:data_inicio AS DATE)"
        )
        params["data_inicio"] = filtros["data_inicio"]

    if filtros.get("data_fim"):
        condicoes.append(
            "CAST(LMF.DT_LIQUIDACAO AS DATE) <= CAST(:data_fim AS DATE)"
        )
        params["data_fim"] = filtros["data_fim"]

    where_sql = ""
    if condicoes:
        where_sql = "AND " + "\n    AND ".join(condicoes)

    return where_sql, params
