from __future__ import annotations

import logging
import os
import sys
from datetime import datetime

from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS
from werkzeug.middleware.proxy_fix import ProxyFix


def _resolver_frontend_dist() -> str:
   
    frontend_dist_env = os.getenv("FRONTEND_DIST")
    if frontend_dist_env:
        return os.path.abspath(frontend_dist_env)

    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    candidatos = [
        os.path.join(base_dir, "frontend"),
        os.path.join(base_dir, "frontend", "dist"),
        os.path.join(base_dir, "dashboard-tesouraria-frontend", "dist"),
    ]

    for candidato in candidatos:
        if os.path.isfile(os.path.join(candidato, "index.html")):
            return candidato

    return candidatos[0]


def _configurar_logging() -> None:
    """Configura logging para console + arquivo com formato padronizado."""
    log_format = (
        "%(asctime)s | %(levelname)-8s | %(name)-35s | %(message)s"
    )
    log_level = os.getenv("LOG_LEVEL", "INFO").upper()

    handlers: list[logging.Handler] = [
        logging.StreamHandler(sys.stdout),
    ]

    # Arquivo de log (cria diretório se necessário)
    log_dir = os.path.join(os.path.dirname(__file__), "logs")
    os.makedirs(log_dir, exist_ok=True)
    log_file = os.path.join(log_dir, "tesouraria.log")
    handlers.append(
        logging.FileHandler(log_file, encoding="utf-8")
    )

    logging.basicConfig(
        level=getattr(logging, log_level, logging.INFO),
        format=log_format,
        handlers=handlers,
    )


def create_app() -> Flask:
    """Factory function — cria e configura a aplicação Flask."""

    _configurar_logging()
    logger = logging.getLogger(__name__)

    frontend_dist = _resolver_frontend_dist()
    app = Flask(__name__, static_folder=None)
    app.config["JSON_SORT_KEYS"] = False

    
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    # ── CORS ────────────────────────────────────────────────────────
    CORS(app, resources={r"/api/*": {"origins": "*"}})

    # ── Blueprints ──────────────────────────────────────────────────
    from controllers.aplicacoes_controller import aplicacoes_bp
    from controllers.indicadores_controller import indicadores_bp
    from controllers.pagamentos_controller import pagamentos_bp
    from controllers.recebimentos_controller import recebimentos_bp
    from controllers.resgates_controller import resgates_bp

    app.register_blueprint(pagamentos_bp)
    app.register_blueprint(recebimentos_bp)
    app.register_blueprint(aplicacoes_bp)
    app.register_blueprint(indicadores_bp)
    app.register_blueprint(resgates_bp)

    logger.info("Blueprints registrados: pagamentos, recebimentos, aplicacoes, indicadores, resgates")

    # ── Health check ────────────────────────────────────────────────
    @app.route("/api/health", methods=["GET"])
    def health_check():
        """Endpoint de saúde — verifica se o servidor está respondendo."""
        return jsonify({
            "status": "ok",
            "timestamp": datetime.now().isoformat(),
            "service": "dashboard-tesouraria-api",
        }), 200

    # ── Error handlers globais ──────────────────────────────────────
    @app.errorhandler(400)
    def bad_request(error):
        logger.warning("400 Bad Request: %s", error)
        return jsonify({
            "erro": "Requisição inválida",
            "detalhes": str(error),
        }), 400

    @app.errorhandler(404)
    def not_found(error):
        logger.warning("404 Not Found: %s", error)
        return jsonify({
            "erro": "Recurso não encontrado",
            "detalhes": str(error),
        }), 404

    @app.errorhandler(500)
    def internal_error(error):
        logger.error("500 Internal Server Error: %s", error, exc_info=True)
        return jsonify({
            "erro": "Erro interno do servidor",
            "detalhes": "Ocorreu um erro inesperado. Verifique os logs.",
        }), 500

    @app.errorhandler(Exception)
    def unhandled_exception(error):
        logger.error("Exceção não tratada: %s", error, exc_info=True)
        return jsonify({
            "erro": "Erro interno do servidor",
            "detalhes": "Ocorreu um erro inesperado. Verifique os logs.",
        }), 500

    # ── Frontend (HTML/CSS/JS estático) ───────────────────────────────
    if os.path.isfile(os.path.join(frontend_dist, "index.html")):
        logger.info("Servindo frontend estático de: %s", frontend_dist)
    else:
        logger.warning(
            "index.html não encontrado em %s — confirme que a pasta "
            "frontend/ (index.html, css/, js/) está no lugar esperado.",
            frontend_dist,
        )

    @app.route("/", defaults={"caminho": ""})
    @app.route("/<path:caminho>")
    def servir_frontend(caminho: str):
        """
        Serve o frontend estático (index.html, css/, js/, visual/) para
        qualquer rota que não seja /api/*.
        """
        if caminho.startswith("api/"):
            # Não deixa o catch-all engolir chamadas de API desconhecidas;
            # cai no errorhandler(404) padrão, que responde em JSON.
            return jsonify({
                "erro": "Recurso não encontrado",
                "detalhes": f"/{caminho}",
            }), 404

        caminho_absoluto = os.path.join(frontend_dist, caminho) if caminho else ""
        if caminho and os.path.isfile(caminho_absoluto):
            return send_from_directory(frontend_dist, caminho)
        return send_from_directory(frontend_dist, "index.html")

    logger.info("Aplicação Flask criada com sucesso")
    return app


# ── Execução direta ────────────────────────────────────────────────
if __name__ == "__main__":
    app = create_app()
    port = int(os.getenv("PORT", 8601))
    debug = os.getenv("FLASK_DEBUG", "false").lower() == "true"

    logging.getLogger(__name__).info(
        "Iniciando servidor em http://0.0.0.0:%d (debug=%s)", port, debug
    )
    app.run(host="0.0.0.0", port=port, debug=debug)