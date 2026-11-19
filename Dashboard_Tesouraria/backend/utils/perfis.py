"""
utils/perfis.py
─────────────────
Mapeamento de MFN.ID_PERFIL → nome de exibição, e daí para a chave de
fundo usada no config.json do cnab_converter.

Extraído de services/aplicacoes_service.py (não são códigos novos —
é a mesma lógica que já existia lá, movida para cá para ser
reaproveitada também por services/pagamentos_service.py, sem duplicar).
"""

from __future__ import annotations

from typing import Any

PERFIL_MAP: dict[str, str] = {
    "2": "PGA",
    "3": "RESERVA",
    "4": "FCBE",
    "5": "HORIZONTE 40",
    "6": "HORIZONTE 50",
    "7": "PROTEGIDO",
    "8": "HORIZONTE 40 PASSIVO",
    "9": "HORIZONTE 50 PASSIVO",
}

PERFIS_ORDER: list[str] = [
    "PGA",
    "RESERVA",
    "FCBE",
    "HORIZONTE 40",
    "HORIZONTE 50",
    "PROTEGIDO",
    "HORIZONTE 40 PASSIVO",
    "HORIZONTE 50 PASSIVO",
]

# Ponte entre o nome de exibição do perfil (PERFIL_MAP, acima) e a chave
# de fundo em aplicacoes.contas do config.json do cnab_converter — os
# nomes não batem 1:1 (ex.: "HORIZONTE 40" vs "HORIZONE 2040" no
# config.json), então mapeamos explicitamente em vez de tentar casar
# string. "RESERVA" fica de fora por não ter fundo BTG correspondente
# conhecido — selecionar esse perfil para CNAB retorna erro claro.
PERFIL_PARA_FUNDO_CNAB: dict[str, str] = {
    "PGA": "PGA",
    "FCBE": "FCBE",
    "HORIZONTE 40": "HORIZONE 2040",
    "HORIZONTE 50": "HORIZONE 2050",
    "PROTEGIDO": "HORIZONE PROTEGIDO",
    "HORIZONTE 40 PASSIVO": "HORIZONTE 40 PASSIVO",
    "HORIZONTE 50 PASSIVO": "HORIZONTE 50 PASSIVO",
}


def perfil_key(valor: Any) -> str:
    """Normaliza MFN.ID_PERFIL (int/str/Decimal/None) para o nome de exibição."""
    if valor is None:
        return "SEM_PERFIL"
    texto = str(valor).strip()
    if texto.endswith(".0"):
        texto = texto[:-2]
    return PERFIL_MAP.get(texto, texto) or "SEM_PERFIL"


def perfil_sort_key(perfil: str) -> tuple[int, Any]:
    """Ordena pela ordem canônica de PERFIS_ORDER; desconhecidos vão pro fim, em ordem alfabética."""
    try:
        return (0, PERFIS_ORDER.index(perfil))
    except ValueError:
        return (1, perfil)
