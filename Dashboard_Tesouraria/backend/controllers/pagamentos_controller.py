"""
controllers/pagamentos_controller.py
─────────────────────────────────────
Blueprint Flask para endpoints de pagamentos.

Rotas:
    GET /api/pagamentos/programados  → status [1, 2]
    GET /api/pagamentos/liquidados   → status [3]

Query params: data_inicio, data_fim, documento_contabil
"""

from __future__ import annotations

import io
import logging
import time
import zipfile
import os
from datetime import date

from flask import Blueprint, Response, jsonify, request

from config.paths import PASTA_EXCEL_MOVIMENTACOES
from integrations.cnab_converter import CnabIntegracaoError
from services.pagamentos_service import (
    exportar_excel_pagamentos,
    gerar_cnab,
    get_arquivo_txt,
    get_liquidados,
    get_programados,
)

logger = logging.getLogger(__name__)

pagamentos_bp = Blueprint("pagamentos", __name__, url_prefix="/api/pagamentos")


@pagamentos_bp.route("/exportar-excel", methods=["GET", "POST"])
def exportar_excel_route():
    """Exporta os pagamentos programados para a pasta de movimentações."""
    data_inicio = request.args.get("data_inicio")
    data_fim = request.args.get("data_fim")
    documento_contabil = request.args.get("documento_contabil")
    nome_arquivo = f"pagamentos_programados_{date.today().isoformat()}.xlsx"

    try:
        if request.method == "POST":
            body = request.get_json(silent=True) or {}
            preview = body.get("preview")
            if not isinstance(preview, dict) or not isinstance(preview.get("data"), list):
                return jsonify({"erro": "Pré-visualização inválida."}), 400
            conteudo = exportar_excel_pagamentos(resultado=preview)
        else:
            conteudo = exportar_excel_pagamentos(
                data_inicio=data_inicio,
                data_fim=data_fim,
                documento_contabil=documento_contabil,
            )
        os.makedirs(PASTA_EXCEL_MOVIMENTACOES, exist_ok=True)
        with open(os.path.join(PASTA_EXCEL_MOVIMENTACOES, nome_arquivo), "wb") as arquivo:
            arquivo.write(conteudo)
    except Exception as e:  # noqa: BLE001
        logger.error("Erro ao gerar Excel de Pagamentos: %s", e)
        return jsonify({"erro": "Não foi possível gerar o arquivo Excel", "detalhes": str(e)}), 500

    return Response(
        conteudo,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{nome_arquivo}"'},
    )


@pagamentos_bp.route("/programados", methods=["GET"])
def listar_programados():
    """
    GET /api/pagamentos/programados

    Query params opcionais:
        data_inicio: YYYY-MM-DD
        data_fim: YYYY-MM-DD
        documento_contabil: string
        status: 1 (NÃO AUTORIZADO) ou 2 (AUTORIZADO) — sem informar, traz os dois
        perfil: ID_PERFIL, único ou separado por vírgula (ex.: "2,4,5")
    """
    inicio = time.perf_counter()

    data_inicio = request.args.get("data_inicio")
    data_fim = request.args.get("data_fim")
    documento_contabil = request.args.get("documento_contabil")
    status_param = request.args.get("status")
    status = [int(status_param)] if status_param else None
    perfil_param = request.args.get("perfil")
    perfis = [int(p) for p in perfil_param.split(",") if p.strip()] if perfil_param else None

    logger.info(
        "GET /api/pagamentos/programados — data_inicio=%s, data_fim=%s, doc=%s, "
        "status=%s, perfis=%s",
        data_inicio,
        data_fim,
        documento_contabil,
        status,
        perfis,
    )

    resultado = get_programados(
        data_inicio=data_inicio,
        data_fim=data_fim,
        documento_contabil=documento_contabil,
        status=status,
        perfis=perfis,
    )

    elapsed = round((time.perf_counter() - inicio) * 1000, 2)
    logger.info(
        "GET /api/pagamentos/programados — %d registros em %sms",
        len(resultado["data"]),
        elapsed,
    )

    return jsonify(resultado), 200


@pagamentos_bp.route("/liquidados", methods=["GET"])
def listar_liquidados():
    """
    GET /api/pagamentos/liquidados

    Query params opcionais:
        data_inicio: YYYY-MM-DD
        data_fim: YYYY-MM-DD
        documento_contabil: string
    """
    inicio = time.perf_counter()

    data_inicio = request.args.get("data_inicio")
    data_fim = request.args.get("data_fim")
    documento_contabil = request.args.get("documento_contabil")

    logger.info(
        "GET /api/pagamentos/liquidados — data_inicio=%s, data_fim=%s, doc=%s",
        data_inicio,
        data_fim,
        documento_contabil,
    )

    resultado = get_liquidados(
        data_inicio=data_inicio,
        data_fim=data_fim,
        documento_contabil=documento_contabil,
    )

    elapsed = round((time.perf_counter() - inicio) * 1000, 2)
    logger.info(
        "GET /api/pagamentos/liquidados — %d registros em %sms",
        len(resultado["data"]),
        elapsed,
    )

    return jsonify(resultado), 200


@pagamentos_bp.route("/arquivo-txt", methods=["GET"])
def listar_arquivo_txt():
    """
    GET /api/pagamentos/arquivo-txt

    Base de pagamentos para geração de CNAB. Filtra por status
    programados (1, 2) — mesmos query params de /programados.

    Campos bancários (banco, agencia, conta, codigo_barras, cnpj_cpf)
    ainda vêm null: ver TODO em queries/pagamentos_queries.py.
    """
    inicio = time.perf_counter()

    data_inicio = request.args.get("data_inicio")
    data_fim = request.args.get("data_fim")
    documento_contabil = request.args.get("documento_contabil")
    perfil_param = request.args.get("perfil")
    perfis = [int(p) for p in perfil_param.split(",") if p.strip()] if perfil_param else None

    logger.info(
        "GET /api/pagamentos/arquivo-txt — data_inicio=%s, data_fim=%s, doc=%s, perfis=%s",
        data_inicio,
        data_fim,
        documento_contabil,
        perfis,
    )

    resultado = get_arquivo_txt(
        data_inicio=data_inicio,
        data_fim=data_fim,
        documento_contabil=documento_contabil,
        perfis=perfis,
    )

    elapsed = round((time.perf_counter() - inicio) * 1000, 2)
    logger.info(
        "GET /api/pagamentos/arquivo-txt — %d registros em %sms",
        len(resultado["data"]),
        elapsed,
    )

    return jsonify(resultado), 200


@pagamentos_bp.route("/gerar-cnab", methods=["POST"])
def gerar_cnab_route():
    """
    POST /api/pagamentos/gerar-cnab
    Body JSON: {"ids": ["<id_area>-<nr_sequencial_mov>", ...], "data_pagamento": "dd/mm/yyyy"?}

    Gera um arquivo CNAB por grupo classificado (TED/BOLETO_BB/
    BOLETO_OUTROS/BOLETO_ARRECADACAO) a partir das linhas selecionadas
    na aba "Arquivo TXT". Se sair mais de um grupo, devolve um .zip;
    se sair só um, devolve o .txt direto.

    Nada é gerado em disco no servidor — o conteúdo vem 100% em
    memória e vai direto na resposta HTTP como anexo para download.
    """
    body = request.get_json(silent=True) or {}
    ids = body.get("ids") or []
    data_pagamento = body.get("data_pagamento")

    if not ids:
        return jsonify({"erro": "Nenhum pagamento selecionado.", "detalhes": "'ids' vazio"}), 400

    logger.info("POST /api/pagamentos/gerar-cnab — %d id(s)", len(ids))

    try:
        arquivos = gerar_cnab(ids, data_pagamento=data_pagamento)
    except ValueError as e:
        return jsonify({"erro": "Requisição inválida", "detalhes": str(e)}), 400
    except CnabIntegracaoError as e:
        logger.error("Erro de integração com cnab_converter: %s", e)
        return jsonify({"erro": "Não foi possível gerar o CNAB", "detalhes": str(e)}), 422

    if len(arquivos) == 1:
        nome, conteudo = next(iter(arquivos.items()))
        return Response(
            conteudo,
            mimetype="text/plain",
            headers={"Content-Disposition": f'attachment; filename="{nome}"'},
        )

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for nome, conteudo in arquivos.items():
            zf.writestr(nome, conteudo)
    buffer.seek(0)

    return Response(
        buffer.getvalue(),
        mimetype="application/zip",
        headers={"Content-Disposition": 'attachment; filename="CNAB.zip"'},
    )
