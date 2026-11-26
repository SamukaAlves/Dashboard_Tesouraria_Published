"""
controllers/aplicacoes_controller.py
──────────────────────────────────────
Blueprint Flask para a aba "Aplicações" (transferências para fundos BTG).

Rotas:
    GET  /api/aplicacoes                → lista candidatas + fundos disponíveis
    GET  /api/aplicacoes/exportar-excel → exporta a mesma listagem em .xlsx
    POST /api/aplicacoes/gerar-cnab     → gera o CNAB de transferência

Query params (GET): data_inicio, data_fim, data_execucao (exportação)
"""

from __future__ import annotations

import logging
import os
import time

from flask import Blueprint, Response, jsonify, request

from config.paths import PASTA_EXCEL_MOVIMENTACOES
from integrations.cnab_converter import CnabIntegracaoError
from services.aplicacoes_service import (
    exportar_excel,
    gerar_cnab_aplicacoes,
    get_aplicacoes,
)
from services.lote_exportacao_service import proximo_nome_arquivo

logger = logging.getLogger(__name__)

aplicacoes_bp = Blueprint("aplicacoes", __name__, url_prefix="/api/aplicacoes")

@aplicacoes_bp.route("", methods=["GET"])
def listar_aplicacoes():
    inicio = time.perf_counter()

    data_inicio = request.args.get("data_inicio")
    data_fim = request.args.get("data_fim")

    logger.info("GET /api/aplicacoes — data_inicio=%s, data_fim=%s", data_inicio, data_fim)

    resultado = get_aplicacoes(data_inicio=data_inicio, data_fim=data_fim)

    elapsed = round((time.perf_counter() - inicio) * 1000, 2)
    logger.info("GET /api/aplicacoes — %d registros em %sms", len(resultado["data"]), elapsed)

    return jsonify(resultado), 200


@aplicacoes_bp.route("/exportar-excel", methods=["GET", "POST"])
def exportar_excel_route():
    """
    GET /api/aplicacoes/exportar-excel?data_inicio=&data_fim=

    Reaproveita get_aplicacoes() (mesma query/service da tabela) —
    respeita os mesmos filtros e nunca diverge do que a tela mostra.
    """
    inicio = time.perf_counter()

    data_inicio = request.args.get("data_inicio")
    data_fim = request.args.get("data_fim")
    data_execucao = request.args.get("data_execucao")

    logger.info(
        "GET /api/aplicacoes/exportar-excel — data_inicio=%s, data_fim=%s, data_execucao=%s",
        data_inicio, data_fim, data_execucao,
    )

    try:
        preview = None
        if request.method == "POST":
            body = request.get_json(silent=True) or {}
            preview = body.get("preview")
            if not isinstance(preview, dict) or not isinstance(preview.get("data"), list):
                return jsonify({"erro": "Pré-visualização inválida."}), 400
        conteudo = exportar_excel(
            data_inicio=data_inicio,
            data_fim=data_fim,
            data_execucao=data_execucao,
            resultado=preview,
        )
        from datetime import date, datetime
        data_nome = date.today()
        if data_execucao:
            try:
                data_nome = datetime.strptime(data_execucao, "%Y-%m-%d").date()
            except ValueError:
                pass
        nome_arquivo = proximo_nome_arquivo("A", data_nome)
        os.makedirs(PASTA_EXCEL_MOVIMENTACOES, exist_ok=True)
        caminho_arquivo = os.path.join(PASTA_EXCEL_MOVIMENTACOES, nome_arquivo)
        with open(caminho_arquivo, "wb") as arquivo:
            arquivo.write(conteudo)
    except Exception as e:  # noqa: BLE001
        logger.error("Erro ao gerar Excel de Aplicações: %s", e)
        return jsonify({"erro": "Não foi possível gerar o arquivo Excel", "detalhes": str(e)}), 500

    elapsed = round((time.perf_counter() - inicio) * 1000, 2)
    logger.info("GET /api/aplicacoes/exportar-excel — gerado em %sms", elapsed)

    return Response(
        conteudo,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{nome_arquivo}"'},
    )


@aplicacoes_bp.route("/gerar-cnab", methods=["POST"])
def gerar_cnab_aplicacoes_route():
    """
    Body JSON: {"selecoes": [{"dt_vencimento": "31/07/2026"}, ...], "data_pagamento": "dd/mm/yyyy"?}

    O usuário seleciona a DATA, não o perfil — todo perfil com valor > 0
    naquele dia entra automaticamente no CNAB. O valor de cada seleção é
    recalculado no banco (não confia no que o frontend mandar) — ver
    services/aplicacoes_service.py::gerar_cnab_aplicacoes.
    """
    body = request.get_json(silent=True) or {}
    selecoes = body.get("selecoes") or []
    data_pagamento = body.get("data_pagamento")

    logger.info("POST /api/aplicacoes/gerar-cnab — %d seleção(ões)", len(selecoes))

    try:
        conteudo = gerar_cnab_aplicacoes(selecoes, data_pagamento=data_pagamento)
    except ValueError as e:
        return jsonify({"erro": "Requisição inválida", "detalhes": str(e)}), 400
    except CnabIntegracaoError as e:
        logger.error("Erro de integração com cnab_converter: %s", e)
        return jsonify({"erro": "Não foi possível gerar o CNAB", "detalhes": str(e)}), 422

    return Response(
        conteudo,
        mimetype="text/plain",
        headers={"Content-Disposition": 'attachment; filename="CNAB_APLICACOES.txt"'},
    )
