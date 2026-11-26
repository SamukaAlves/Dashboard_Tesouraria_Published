"""
controllers/resgates_controller.py
────────────────────────────────────
Blueprint Flask para a aba "Resgates" (dentro de Pagamentos no
frontend, mas com rota própria no backend — /api/resgates, não
/api/pagamentos/resgates, conforme pedido original).

O painel usa a MESMA base de dados de Programados (PAGAMENTOS_BASE via
buscar_pagamentos), sem filtro de documento contábil (removido daqui
por completo — nem backend, nem frontend) e com uma visão simplificada
por DATA + BANCO + perfil, com LEGENDA (ver
services.pagamentos_service.get_resgates e _derivar_banco_origem).

Rotas:
    GET /api/resgates                → mesmos registros de Programados,
                                        com BANCO e LEGENDA
    GET /api/resgates/exportar-excel → Excel da mesma tabela filtrada
                                        (NN_R_DDMMYYYY.xlsx)

Query params: data_inicio, data_fim, status, perfil
(exportar-excel também aceita data_execucao, YYYY-MM-DD)
"""

from __future__ import annotations

import logging
import os
import time
from datetime import datetime

from flask import Blueprint, Response, jsonify, request

from config.paths import PASTA_EXCEL_MOVIMENTACOES
from services.pagamentos_service import exportar_excel_resgates, get_resgates

logger = logging.getLogger(__name__)

resgates_bp = Blueprint("resgates", __name__, url_prefix="/api/resgates")


def _ler_status_e_perfis() -> tuple[list[int] | None, list[int] | None]:
    status_param = request.args.get("status")
    status = [int(status_param)] if status_param else None
    perfil_param = request.args.get("perfil")
    perfis = [int(p) for p in perfil_param.split(",") if p.strip()] if perfil_param else None
    return status, perfis


@resgates_bp.route("", methods=["GET"])
def listar_resgates():
    """
    GET /api/resgates

    Query params opcionais:
        data_inicio: YYYY-MM-DD
        data_fim: YYYY-MM-DD
        status: 1 (NÃO AUTORIZADO) ou 2 (AUTORIZADO) — sem informar, traz os dois
        perfil: ID_PERFIL, único ou separado por vírgula (ex.: "2,4,5")

    SEM documento_contabil — removido desta aba por completo.
    """
    inicio = time.perf_counter()

    data_inicio = request.args.get("data_inicio")
    data_fim = request.args.get("data_fim")
    status, perfis = _ler_status_e_perfis()
    banco = request.args.get("banco")

    logger.info(
        "GET /api/resgates — data_inicio=%s, data_fim=%s, status=%s, perfis=%s",
        data_inicio,
        data_fim,
        status,
        perfis,
    )

    resultado = get_resgates(
        data_inicio=data_inicio,
        data_fim=data_fim,
        status=status,
        perfis=perfis,
        banco=banco,
    )

    elapsed = round((time.perf_counter() - inicio) * 1000, 2)
    logger.info("GET /api/resgates — %d linha(s) em %sms", len(resultado["data"]), elapsed)

    return jsonify(resultado), 200


@resgates_bp.route("/exportar-excel", methods=["GET", "POST"])
def exportar_excel_route():
    """
    GET /api/resgates/exportar-excel

    Query params opcionais:
        data_inicio, data_fim, status, perfil — mesmos de /resgates,
        filtram os mesmos DADOS exibidos na tabela.
        data_execucao (YYYY-MM-DD) — sobrescreve só a coluna DATA
        exibida no Excel e a data usada no nome do arquivo; nunca é
        gravada no banco.

    SEM documento_contabil — removido desta aba por completo.

    Arquiva uma cópia em PASTA_EXCEL_MOVIMENTACOES (mesmo padrão de
    /api/pagamentos/exportar-excel) — é dessa pasta que o sequencial
    do lote (NN_R_DDMMYYYY) é calculado, ver
    services/lote_exportacao_service.py.
    """
    data_inicio = request.args.get("data_inicio")
    data_fim = request.args.get("data_fim")
    data_execucao = request.args.get("data_execucao")
    if not data_execucao:
        return jsonify({"erro": "A Data do Resgate é obrigatória para exportar o Excel."}), 400
    try:
        datetime.strptime(data_execucao, "%Y-%m-%d")
    except ValueError:
        return jsonify({"erro": "A Data do Resgate deve estar no formato YYYY-MM-DD."}), 400
    status, perfis = _ler_status_e_perfis()
    logger.info(
        "GET /api/resgates/exportar-excel — data_inicio=%s, data_fim=%s, "
        "data_execucao=%s, status=%s, perfis=%s",
        data_inicio, data_fim, data_execucao, status, perfis,
    )

    try:
        preview = None
        if request.method == "POST":
            body = request.get_json(silent=True) or {}
            preview = body.get("preview")
            if not isinstance(preview, dict) or not isinstance(preview.get("data"), list):
                return jsonify({"erro": "Pré-visualização inválida."}), 400
        conteudo, nome_arquivo = exportar_excel_resgates(
            data_inicio=data_inicio,
            data_fim=data_fim,
            data_execucao=data_execucao,
            status=status,
            perfis=perfis,
            banco=banco,
            resultado=preview,
        )
        os.makedirs(PASTA_EXCEL_MOVIMENTACOES, exist_ok=True)
        with open(os.path.join(PASTA_EXCEL_MOVIMENTACOES, nome_arquivo), "wb") as arquivo:
            arquivo.write(conteudo)
    except Exception as e:  # noqa: BLE001
        logger.error("Erro ao gerar Excel de Resgates: %s", e)
        return jsonify({"erro": "Não foi possível gerar o arquivo Excel", "detalhes": str(e)}), 500

    return Response(
        conteudo,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{nome_arquivo}"'},
    )
