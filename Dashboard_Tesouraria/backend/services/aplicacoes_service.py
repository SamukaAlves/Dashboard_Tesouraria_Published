"""
services/aplicacoes_service.py
────────────────────────────────
Lógica de negócio para a aba "Aplicações" (transferências para fundos BTG).
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from integrations.cnab_converter import (
    gerar_arquivo_cnab_aplicacoes,
    listar_fundos_aplicacao,
)
from queries.pagamentos_queries import STATUS_DESCRICAO
from repositories.aplicacoes_repository import buscar_aplicacoes
from utils.perfis import PERFIL_PARA_FUNDO_CNAB, PERFIS_ORDER, perfil_key, perfil_sort_key

logger = logging.getLogger(__name__)


def _formatar_data(valor: date | datetime | None) -> str | None:
    if valor is None:
        return None
    return valor.strftime("%d/%m/%Y")


def _formatar_valor(valor: Decimal | float | None) -> float:
    if valor is None:
        return 0.0
    return float(valor)


def _status_int(valor: Any) -> int | None:
    if valor is None:
        return None
    try:
        return int(valor)
    except (TypeError, ValueError):
        logger.warning("IC_STATUS com valor não conversível para int: %r", valor)
        return None


def _pivotar_aplicacoes_por_perfil(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str], dict[str, float]]:
    perfis: set[str] = set()
    por_data: dict[str, dict[str, float]] = {}
    totais: dict[str, float] = {}

    for row in rows:
        dt_venc = _formatar_data(row.get("DT_VENCIMENTO")) or ""
        perfil = perfil_key(row.get("ID_PERFIL"))
        # VL_TOTAL = COALESCE(LMN.VL_LIQUIDACAO, MFN.VL_LIQUIDO)
        vl_total = _formatar_valor(row.get("VL_TOTAL"))
        vl_aplicado = _formatar_valor(row.get("VL_APLICADO"))
        vl_liquidado = _formatar_valor(row.get("VL_LIQUIDADO"))

        perfis.add(perfil)
        if dt_venc not in por_data:
            por_data[dt_venc] = {"dt_vencimento": dt_venc}
        por_data[dt_venc][perfil] = _formatar_valor(por_data[dt_venc].get(perfil, 0.0)) + vl_total
        # Totais extras por data (para coluna TOTAL na tabela)
        por_data[dt_venc].setdefault(f"__apl_{perfil}", 0.0)
        por_data[dt_venc].setdefault(f"__liq_{perfil}", 0.0)
        por_data[dt_venc][f"__apl_{perfil}"] += vl_aplicado
        por_data[dt_venc][f"__liq_{perfil}"] += vl_liquidado
        totais[perfil] = _formatar_valor(totais.get(perfil, 0.0)) + vl_total

    perfis_ordenados = sorted(perfis, key=perfil_sort_key)

    data = []
    for dt, linha in sorted(por_data.items(), key=lambda item: datetime.strptime(item[0], "%d/%m/%Y") if item[0] else datetime.min):
        linha_pivot = {"dt_vencimento": dt}
        total_dia = 0.0
        for perfil in perfis_ordenados:
            v = _formatar_valor(linha.get(perfil, 0.0))
            linha_pivot[perfil] = v
            total_dia += v
        # Coluna TOTAL da linha (soma de todos os perfis naquele dia)
        linha_pivot["vl_total"] = round(total_dia, 2)
        data.append(linha_pivot)

    totais_fmt = {perfil: _formatar_valor(totais.get(perfil, 0.0)) for perfil in perfis_ordenados}
    return data, perfis_ordenados, totais_fmt


def get_aplicacoes(
    data_inicio: str | None = None,
    data_fim: str | None = None,
) -> dict[str, Any]:
    """
    Returns:
        {"data": [...], "fundos": [...]}

        "fundos" vem do config.json do cnab_converter
        (aplicacoes.contas) — é a lista que o frontend usa para montar
        o <select> de "Fundo BTG" por linha, na hora de gerar o CNAB.
        Se o cnab_converter não estiver disponível, "fundos" volta
        vazio e o frontend deve avisar que a geração de CNAB está
        indisponível (mas a listagem em si continua funcionando).
    """
    filtros: dict[str, Any] = {"data_inicio": data_inicio, "data_fim": data_fim}

    logger.info("Buscando aplicações")
    rows = buscar_aplicacoes(filtros)

    try:
        fundos = listar_fundos_aplicacao()
    except Exception as e:  # noqa: BLE001 — não deixa a listagem cair por causa disso
        logger.warning("Não foi possível listar fundos do cnab_converter: %s", e)
        fundos = []

    data, perfis, totais_por_perfil = _pivotar_aplicacoes_por_perfil(rows)

    return {
        "data": data,
        "perfis": perfis,
        "totais_por_perfil": totais_por_perfil,
        "fundos": fundos,
    }


def exportar_excel(
    data_inicio: str | None = None,
    data_fim: str | None = None,
    data_execucao: str | None = None,
    resultado: dict[str, Any] | None = None,
) -> bytes:
    """
    Gera o .xlsx de Aplicações — reaproveita get_aplicacoes() (mesma
    query/service que alimenta a tabela da tela), então nunca diverge
    do que o usuário está vendo, e respeita os mesmos filtros de data.

    Preserva:
        - todas as linhas (não só a página visível — get_aplicacoes()
          já devolve o conjunto completo, sem paginação de backend)
        - colunas e nomes de coluna (DATA + um por perfil + TOTAL)
        - valores numéricos como número (não texto) — formato de
          moeda aplicado via number_format, não string formatada
        - datas como datas (célula tipo Date do Excel, não string
          "dd/mm/yyyy")
        - linha de totalização — replicada aqui como fórmula
          =SUM(...) por coluna, mesmos valores de totais_por_perfil

    Returns:
        bytes do arquivo .xlsx pronto para download.
    """
    from io import BytesIO

    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    if resultado is None:
        resultado = get_aplicacoes(data_inicio=data_inicio, data_fim=data_fim)
    linhas = resultado["data"]
    perfis = resultado["perfis"]
    totais_por_perfil = resultado["totais_por_perfil"]

    wb = Workbook()
    ws = wb.active
    ws.title = "Aplicações"

    fonte_padrao = Font(name="Arial", size=10)
    fonte_header = Font(name="Arial", size=10, bold=True, color="FFFFFF")

    colunas = ["DATA", *[p.upper() for p in perfis], "TOTAL"]
    ws.append(colunas)
    for col_idx in range(1, len(colunas) + 1):
        cel = ws.cell(row=1, column=col_idx)
        cel.font = fonte_header
        cel.fill = PatternFill(
            start_color="1F4E78", end_color="1F4E78", fill_type="solid"
        )
        cel.alignment = Alignment(horizontal="center")

    data_override = None
    if data_execucao:
        try:
            data_override = datetime.strptime(data_execucao, "%Y-%m-%d")
        except ValueError:
            logger.warning("data_execucao inválida, ignorando override: %s", data_execucao)

    for linha in linhas:
        dt_str = linha.get("dt_vencimento") or ""
        try:
            dt_valor = datetime.strptime(dt_str, "%d/%m/%Y") if dt_str else None
        except ValueError:
            dt_valor = None
        if data_override is not None:
            dt_valor = data_override

        row_values = [dt_valor if dt_valor else dt_str]
        for perfil in perfis:
            row_values.append(_formatar_valor(linha.get(perfil, 0.0)))
        row_values.append(_formatar_valor(linha.get("vl_total", 0.0)))
        ws.append(row_values)

    n_linhas = len(linhas)
    linha_total_idx = n_linhas + 2  # +1 header, +1 (1-indexed, próxima linha)

    ws.cell(row=linha_total_idx, column=1, value="TOTAL").font = Font(
        name="Arial", size=10, bold=True
    )
    for i, perfil in enumerate(perfis, start=2):
        col_letra = get_column_letter(i)
        formula = f"=SUM({col_letra}2:{col_letra}{n_linhas + 1})" if n_linhas else 0
        cel = ws.cell(row=linha_total_idx, column=i, value=formula)
        cel.font = Font(name="Arial", size=10, bold=True)
        cel.number_format = "R$ #,##0.00"

    col_total_letra = get_column_letter(len(perfis) + 2)
    formula_total = (
        f"=SUM({col_total_letra}2:{col_total_letra}{n_linhas + 1})" if n_linhas else 0
    )
    cel_total = ws.cell(row=linha_total_idx, column=len(perfis) + 2, value=formula_total)
    cel_total.font = Font(name="Arial", size=10, bold=True)
    cel_total.number_format = "R$ #,##0.00"

    # ── Formatação de colunas (data + moeda) e largura ────────────────
    ws.column_dimensions["A"].width = 14
    for row in ws.iter_rows(min_row=2, max_row=n_linhas + 1, min_col=1, max_col=1):
        for cel in row:
            if isinstance(cel.value, datetime):
                cel.number_format = "DD/MM/YYYY"
            cel.font = fonte_padrao

    for i in range(2, len(perfis) + 3):
        col_letra = get_column_letter(i)
        ws.column_dimensions[col_letra].width = 16
        for row in ws.iter_rows(min_row=2, max_row=n_linhas + 1, min_col=i, max_col=i):
            for cel in row:
                cel.number_format = "R$ #,##0.00"
                cel.font = fonte_padrao

    ws.freeze_panes = "A2"

    logger.info(
        "Exportando Aplicações para Excel — %d linha(s), %d perfil(is)",
        n_linhas,
        len(perfis),
    )

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def gerar_cnab_aplicacoes(
    selecoes: list[dict[str, Any]],
    data_pagamento: str | None = None,
) -> bytes:
    """
    Args:
        selecoes: [{"dt_vencimento": "31/07/2026"}, ...] — datas
            marcadas pelo usuário na tabela pivotada. Não recebe mais
            "perfil": para cada data, todo perfil com valor > 0
            naquele dia entra automaticamente no CNAB — o usuário não
            escolhe perfil a perfil.

    O valor NUNCA vem do frontend: para cada data, refaz a mesma
    consulta/agregação de get_aplicacoes() filtrada por aquele dia e
    usa os valores por perfil recém-calculados no banco, não o que a
    tela mostrava no momento do clique.

    Perfis sem fundo BTG mapeado (ver utils/perfis.py::PERFIL_PARA_FUNDO_CNAB
    — hoje só "RESERVA" está nessa situação) são ignorados com um aviso
    no log, em vez de bloquear a geração dos demais fundos daquela data.
    """
    if not selecoes:
        raise ValueError("Nenhuma aplicação selecionada.")

    agregados: dict[str, float] = {}  # fundo cnab -> valor acumulado
    perfis_ignorados: set[str] = set()

    for sel in selecoes:
        dt_vencimento = sel.get("dt_vencimento")
        if not dt_vencimento:
            raise ValueError(f"Seleção inválida: {sel!r} (esperado dt_vencimento).")

        # dt_vencimento vem como dd/mm/yyyy (mesmo formato que a tabela exibe) —
        # convertida para yyyy-mm-dd só para filtrar a query, que espera esse formato.
        try:
            data_sql = datetime.strptime(dt_vencimento, "%d/%m/%Y").strftime("%Y-%m-%d")
        except ValueError as e:
            raise ValueError(f"Data inválida em seleção: {dt_vencimento!r}") from e

        rows = buscar_aplicacoes({"data_inicio": data_sql, "data_fim": data_sql})
        dados_dia, perfis_do_dia, _ = _pivotar_aplicacoes_por_perfil(rows)
        linha_dia = next((linha for linha in dados_dia if linha["dt_vencimento"] == dt_vencimento), None)

        if not linha_dia:
            raise ValueError(
                f"Não encontrei nenhuma aplicação no banco em {dt_vencimento} "
                f"— a seleção pode estar desatualizada, atualize a página e tente de novo."
            )

        for perfil in perfis_do_dia:
            valor_real = float(linha_dia.get(perfil, 0.0))
            if valor_real <= 0:
                continue  # perfil sem valor nesse dia — não entra no CNAB

            fundo = PERFIL_PARA_FUNDO_CNAB.get(perfil)
            if not fundo:
                perfis_ignorados.add(perfil)
                logger.warning(
                    "Perfil %r tem valor em %s mas não tem fundo BTG configurado — ignorado.",
                    perfil, dt_vencimento,
                )
                continue

            agregados[fundo] = agregados.get(fundo, 0.0) + valor_real

    if not agregados:
        detalhe = ""
        if perfis_ignorados:
            detalhe = f" (perfis sem fundo BTG configurado: {', '.join(sorted(perfis_ignorados))})"
        raise ValueError(f"Nenhum valor com fundo BTG configurado nas datas selecionadas.{detalhe}")

    selecoes_cnab = [{"fundo": fundo, "valor": valor} for fundo, valor in agregados.items()]

    logger.info(
        "Gerando CNAB de aplicações para %d fundo(s) (revalidado no banco): %s%s",
        len(selecoes_cnab),
        {s["fundo"] for s in selecoes_cnab},
        f" — perfis ignorados: {sorted(perfis_ignorados)}" if perfis_ignorados else "",
    )
    return gerar_arquivo_cnab_aplicacoes(selecoes_cnab, data_pagamento=data_pagamento)
