"""
config/database.py
──────────────────
Engine SQLAlchemy para SQL Server com pool de conexões otimizado.

A connection string pode vir de duas formas:

1) Direto — variável de ambiente DATABASE_URL já pronta:
       mssql+pyodbc://usuario:senha@servidor/banco?driver=ODBC+Driver+17+for+SQL+Server

2) Montada a partir das variáveis separadas (usadas no .env.example):
       DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD,
       DB_DOMAIN (opcional — ativa Windows Authentication/NTLM),
       DB_ENCRYPT, DB_TRUST_SERVER_CERTIFICATE

   Se DATABASE_URL não estiver definida, essas variáveis são usadas
   para construir a connection string automaticamente.
"""

from __future__ import annotations

import logging
import os
from contextlib import contextmanager
from typing import Generator
from urllib.parse import quote_plus

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, Engine

load_dotenv()

logger = logging.getLogger(__name__)

_engine: Engine | None = None


def _bool_env(nome: str, padrao: bool = False) -> bool:
    valor = os.getenv(nome)
    if valor is None:
        return padrao
    return valor.strip().lower() in {"1", "true", "yes", "on"}


def _build_connection_string() -> str:
    """Retorna a connection string a partir do ambiente."""
    # 1) Se DATABASE_URL já foi definida diretamente, usa ela.
    url = os.getenv("DATABASE_URL")
    if url:
        return url

    # 2) Caso contrário, monta a partir das variáveis separadas.
    host = os.getenv("DB_HOST")
    nome_banco = os.getenv("DB_NAME")
    dominio = os.getenv("DB_DOMAIN")

    if not all([host, nome_banco]):
        raise RuntimeError(
            "Configuração de banco de dados ausente. Defina DATABASE_URL "
            "ou o conjunto DB_HOST, DB_NAME (+ DB_USER/DB_PASSWORD ou DB_DOMAIN) "
            "(veja backend/.env.example)."
        )

    porta = os.getenv("DB_PORT", "1433")
    driver = os.getenv("DB_DRIVER", "ODBC Driver 17 for SQL Server")
    encrypt = "yes" if _bool_env("DB_ENCRYPT", False) else "no"
    trust_cert = "yes" if _bool_env("DB_TRUST_SERVER_CERTIFICATE", False) else "no"
    driver_cod = quote_plus(driver)

    if dominio:
        # Windows Authentication (Integrated Security): usa a sessão do
        # Windows já logada (ex.: FUNPRESPJUD\samuel.alves) em vez de
        # mandar usuário/senha — que o SQL Server rejeitaria com erro 18456,
        # pois "DOMINIO\usuario" não é um login SQL válido.
        # Requer que o processo Python esteja rodando sob essa mesma conta
        # de domínio (é o caso normal ao rodar localmente no Windows).
        url = (
            f"mssql+pyodbc://@{host}:{porta}/{nome_banco}"
            f"?driver={driver_cod}&Encrypt={encrypt}&TrustServerCertificate={trust_cert}"
            f"&Trusted_Connection=yes"
        )
        logger.info(
            "DATABASE_URL montada com Windows Authentication (Trusted_Connection) "
            "— host=%s, banco=%s, domínio=%s",
            host,
            nome_banco,
            dominio,
        )
        return url

    # Autenticação SQL Server tradicional (usuário/senha)
    usuario = os.getenv("DB_USER")
    senha = os.getenv("DB_PASSWORD")
    if not all([usuario, senha]):
        raise RuntimeError(
            "DB_DOMAIN não definido e faltam DB_USER/DB_PASSWORD para "
            "autenticação SQL Server tradicional."
        )

    usuario_cod = quote_plus(usuario)
    senha_cod = quote_plus(senha)  # importante: escapa caracteres como '@' na senha

    url = (
        f"mssql+pyodbc://{usuario_cod}:{senha_cod}@{host}:{porta}/{nome_banco}"
        f"?driver={driver_cod}&Encrypt={encrypt}&TrustServerCertificate={trust_cert}"
    )
    logger.info(
        "DATABASE_URL montada com autenticação SQL (host=%s, banco=%s)",
        host,
        nome_banco,
    )
    return url


def get_engine() -> Engine:
    """Singleton da engine SQLAlchemy com pool de conexões."""
    global _engine
    if _engine is None:
        _engine = create_engine(
            _build_connection_string(),
            pool_size=5,
            max_overflow=10,
            pool_recycle=3600,
            pool_pre_ping=True,
            echo=False,
        )
        logger.info("Engine SQLAlchemy criada com pool_size=5, max_overflow=10")
    return _engine


@contextmanager
def get_connection() -> Generator[Connection, None, None]:
    """Context manager que garante liberação da conexão ao pool."""
    engine = get_engine()
    conn = engine.connect()
    try:
        yield conn
    finally:
        conn.close()


def execute_query(sql: str, params: dict | None = None) -> list[dict]:
    """
    Executa uma query parametrizada e retorna lista de dicionários.

    Toda execução SQL do projeto passa por aqui — ponto único para
    logging, métricas e tratamento de erro de conexão.
    """
    with get_connection() as conn:
        result = conn.execute(text(sql), params or {})
        columns = list(result.keys())
        rows = [dict(zip(columns, row)) for row in result.fetchall()]
        logger.debug("Query executada — %d linhas retornadas", len(rows))
        return rows
