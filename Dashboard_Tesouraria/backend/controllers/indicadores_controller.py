"""
controllers/indicadores_controller.py
──────────────────────────────────────
Blueprint Flask para o endpoint consolidado de indicadores.

Rotas:
    GET /api/indicadores  → todos os dados para a página Indicadores

Query params: data_inicio, data_fim, documento_contabil
"""

from __future__ import annotations

import logging
import time

from flask import Blueprint, jsonify, request

from services.indicadores_service import get_indicadores

logger = logging.getLogger(__name__)

indicadores_bp = Blueprint("indicadores", __name__, url_prefix="/api/indicadores")


@indicadores_bp.route("", methods=["GET"])
def listar_indicadores():
    """
    GET /api/indicadores

    Query params opcionais:
        data_inicio: YYYY-MM-DD
        data_fim: YYYY-MM-DD
        documento_contabil: string

    Retorna estrutura consolidada com totais, evolução mensal,
    agrupamentos por perfil/natureza/documento e dados de aplicações
    e recebimentos — tudo em uma única resposta para minimizar
    requisições do frontend.
    """
    inicio = time.perf_counter()

    data_inicio = request.args.get("data_inicio")
    data_fim = request.args.get("data_fim")
    documento_contabil = request.args.get("documento_contabil")

    logger.info(
        "GET /api/indicadores — data_inicio=%s, data_fim=%s, doc=%s",
        data_inicio,
        data_fim,
        documento_contabil,
    )

    resultado = get_indicadores(
        data_inicio=data_inicio,
        data_fim=data_fim,
        documento_contabil=documento_contabil,
    )

    elapsed = round((time.perf_counter() - inicio) * 1000, 2)
    logger.info("GET /api/indicadores — respondido em %sms", elapsed)

    return jsonify(resultado), 200
