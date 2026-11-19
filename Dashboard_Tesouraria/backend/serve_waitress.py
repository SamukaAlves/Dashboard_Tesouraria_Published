"""
serve_waitress.py — servidor de produção, atrás do IIS.

Uso:
    python serve_waitress.py
ou, equivalente, direto pela CLI do waitress:
    waitress-serve --host=127.0.0.1 --port=5000 app:app

O IIS termina o HTTPS público (https://getesdash.funprespjud.com.br)
e encaminha via proxy reverso (ver web.config, na raiz do projeto)
para este processo em 127.0.0.1 — por isso o bind é em loopback,
NUNCA em 0.0.0.0: a porta 5000 não deve ficar acessível de fora da
própria máquina (libere firewall só para tráfego local).

Nunca roda com debug=True — o Waitress não tem esse conceito (não é
o servidor de desenvolvimento do Flask), então isso já vem seguro por
construção.

Para manter isto no ar (reiniciar sozinho se cair, iniciar junto com o
Windows), use NSSM ou o Agendador de Tarefas com gatilho "ao iniciar o
sistema" — o Waitress em si não se instala como serviço sozinho.
"""
from __future__ import annotations

import os

from dotenv import load_dotenv
from waitress import serve

from app import create_app

load_dotenv()

app = create_app()

if __name__ == "__main__":
    host = os.getenv("WAITRESS_HOST", "127.0.0.1")
    port = int(os.getenv("PORT", 8601))
    threads = int(os.getenv("WAITRESS_THREADS", "4"))

   
    serve(
        app,
        host=host,
        port=port,
        threads=threads,
        trusted_proxy="127.0.0.1",
        trusted_proxy_headers="x-forwarded-for x-forwarded-proto x-forwarded-host",
        clear_untrusted_proxy_headers=True,
    )
