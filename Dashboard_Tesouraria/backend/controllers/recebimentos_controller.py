"""
controllers/recebimentos_controller.py
──────────────────────────────────────
Blueprint Flask para endpoints de recebimentos (arrecadações).

Rotas:
    GET /api/recebimentos                       → lista de recebimentos + KPIs
    GET /api/recebimentos/kpis                   → apenas KPIs agregados
    GET /api/recebimentos/boletos-identificados  → base "Boletos e Identificados Manualmente"
    GET /api/recebimentos/depositos-a-classificar → base "Depósitos a Classificar"

Query params: data_inicio, data_fim, tipo
"""

from __future__ import annotations

import logging
import time

from flask import Blueprint, jsonify, request

from services.recebimentos_service import (
    get_boletos_identificados,
    get_depositos_a_classificar,
    get_kpis,
    get_recebimentos,
)

logger = logging.getLogger(__name__)

recebimentos_bp = Blueprint(
    "recebimentos", __name__, url_prefix="/api/recebimentos"
)


@recebimentos_bp.route("", methods=["GET"])
def listar_recebimentos():
    """
    GET /api/recebimentos

    Query params opcionais:
        data_inicio: YYYY-MM-DD
        data_fim: YYYY-MM-DD
        tipo: contribuicoes | resgates | portabilidade | tributos | carregamento
    """
    inicio = time.perf_counter()

    data_inicio = request.args.get("data_inicio")
    data_fim = request.args.get("data_fim")
    tipo = request.args.get("tipo")
    page = request.args.get("page", default=1, type=int)
    page_size = request.args.get("page_size", default=100, type=int)

    if page < 1:
        page = 1
    if page_size < 1:
        page_size = 100
    if page_size > 200:
        page_size = 200

    incluir_kpis = any([data_inicio, data_fim, tipo])

    logger.info(
        "GET /api/recebimentos — data_inicio=%s, data_fim=%s, tipo=%s",
        data_inicio,
        data_fim,
        tipo,
    )

    resultado = get_recebimentos(
        data_inicio=data_inicio,
        data_fim=data_fim,
        tipo=tipo,
        page=page,
        page_size=page_size,
        incluir_kpis=incluir_kpis,
    )

    elapsed = round((time.perf_counter() - inicio) * 1000, 2)
    logger.info(
        "GET /api/recebimentos — %d registros de %d em %sms",
        len(resultado["data"]),
        resultado["pagination"]["total_registros"],
        elapsed,
    )

    return jsonify(resultado), 200


@recebimentos_bp.route("/kpis", methods=["GET"])
def listar_kpis():
    """
    GET /api/recebimentos/kpis

    Retorna apenas KPIs agregados por competência (sem dados detalhados).
    Útil para o dashboard que precisa apenas dos indicadores.
    """
    inicio = time.perf_counter()

    logger.info("GET /api/recebimentos/kpis")

    resultado = get_kpis()

    elapsed = round((time.perf_counter() - inicio) * 1000, 2)
    logger.info("GET /api/recebimentos/kpis — respondido em %sms", elapsed)

    return jsonify(resultado), 200


@recebimentos_bp.route("/boletos-identificados", methods=["GET"])
def listar_boletos_identificados():
    """
    GET /api/recebimentos/boletos-identificados

    Query params obrigatórios:
        data_inicio: YYYY-MM-DD
        data_fim: YYYY-MM-DD

    Query params opcionais:
        tipo_recebimento: "MANUAL" | "AUTOMÁTICO"
        perfil: nomes de perfil separados por vírgula, ex.:
                "PGA,FCBE,HORIZONTE 40"
    """
    inicio = time.perf_counter()

    data_inicio = request.args.get("data_inicio")
    data_fim = request.args.get("data_fim")
    tipo_recebimento = request.args.get("tipo_recebimento") or None
    perfil_param = request.args.get("perfil") or ""
    perfis = [p.strip() for p in perfil_param.split(",") if p.strip()] or None

    if not data_inicio or not data_fim:
        return jsonify({
            "erro": "Parâmetros obrigatórios ausentes",
            "detalhes": "Informe data_inicio e data_fim (YYYY-MM-DD).",
        }), 400

    logger.info(
        "GET /api/recebimentos/boletos-identificados — data_inicio=%s, data_fim=%s, tipo=%s, perfis=%s",
        data_inicio,
        data_fim,
        tipo_recebimento,
        perfis,
    )

    resultado = get_boletos_identificados(
        data_inicio=data_inicio,
        data_fim=data_fim,
        tipo_recebimento=tipo_recebimento,
        perfis=perfis,
    )

    elapsed = round((time.perf_counter() - inicio) * 1000, 2)
    logger.info(
        "GET /api/recebimentos/boletos-identificados — %d registros em %sms",
        len(resultado["data"]),
        elapsed,
    )

    return jsonify(resultado), 200


@recebimentos_bp.route("/depositos-a-classificar", methods=["GET"])
def listar_depositos_a_classificar():
    """
    GET /api/recebimentos/depositos-a-classificar

    Query params opcionais:
        data_inicio: YYYY-MM-DD
        data_fim: YYYY-MM-DD
    """
    inicio = time.perf_counter()

    data_inicio = request.args.get("data_inicio")
    data_fim = request.args.get("data_fim")

    logger.info(
        "GET /api/recebimentos/depositos-a-classificar — data_inicio=%s, data_fim=%s",
        data_inicio,
        data_fim,
    )

    resultado = get_depositos_a_classificar(data_inicio=data_inicio, data_fim=data_fim)

    elapsed = round((time.perf_counter() - inicio) * 1000, 2)
    logger.info(
        "GET /api/recebimentos/depositos-a-classificar — %d registros em %sms",
        len(resultado["data"]),
        elapsed,
    )

    return jsonify(resultado), 200
