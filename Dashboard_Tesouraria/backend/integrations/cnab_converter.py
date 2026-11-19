"""
integrations/cnab_converter.py
──────────────────────────────
Ponte entre o Dashboard_Tesouraria (Flask) e o projeto cnab_converter
(conversor Excel → CNAB 240 BB, hoje um app PyQt5 standalone).

Este módulo NÃO duplica nem reescreve nada do cnab_converter — ele só:
  1. Garante que o pacote `logic` do cnab_converter esteja no sys.path
     (o pacote `logic/` não depende de PyQt5, então dá pra importar
     direto, sem precisar da GUI).
  2. Constrói um DataFrame pandas com as colunas que
     logic.excel_reader/logic.cnab_generator já esperam — as mesmas
     que eles leriam de uma planilha Excel.
  3. Chama agrupar_pagamentos() + CNABGenerator.generate() exatamente
     como logic/../gui/app.py::ConversionWorker.run() já faz.

Se o cnab_converter mudar de lugar ou de layout de pastas, ajuste
_localizar_cnab_converter() ou defina a variável de ambiente
CNAB_CONVERTER_PATH — nada aqui deveria precisar mudar por causa disso.
"""

from __future__ import annotations

import logging
import os
import sys
import shutil
import tempfile
from glob import glob
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_cnab_logic_carregado = False


def _espelhar_cnab_converter_localmente(raiz_origem: str) -> str:
    origem = Path(raiz_origem)
    espelho = Path(tempfile.gettempdir()) / "dashboard_tesouraria_cnab_converter"

    try:
        espelho.mkdir(parents=True, exist_ok=True)
        for nome_pasta in ("logic", "config"):
            origem_pasta = origem / nome_pasta
            destino_pasta = espelho / nome_pasta
            if not origem_pasta.is_dir():
                continue
            if destino_pasta.exists():
                shutil.rmtree(destino_pasta)
            shutil.copytree(origem_pasta, destino_pasta)
        logger.info("cnab_converter espelhado localmente em: %s", espelho)
        return str(espelho)
    except Exception as e:  # noqa: BLE001
        logger.warning(
            "Não foi possível espelhar cnab_converter localmente; usando o caminho original (%s): %s",
            origem,
            e,
        )
        return raiz_origem


class CnabIntegracaoError(Exception):
    """Erro de configuração/integração com o cnab_converter (não é erro de dados)."""


def _localizar_cnab_converter() -> str:

    candidatos: list[str] = []

    env = os.getenv("CNAB_CONVERTER_PATH")
    if env:
        candidatos.append(os.path.abspath(env))

    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    candidatos.extend([
        os.path.join(base_dir, "cnab_converter"),
        os.path.join(base_dir, "Dashboard_Tesouraria", "cnab_converter"),
    ])

    user_home = os.path.expanduser("~")
    candidatos.extend([
        os.path.join(user_home, "cnab_converter"),
        os.path.join(user_home, "Documents", "cnab_converter"),
        os.path.join(user_home, "Documentos", "cnab_converter"),
    ])

    # Cobre instalações em OneDrive corporativo/pessoal, incluindo
    # variantes em EN/PT-BR do diretório de documentos.
    candidatos.extend(glob(os.path.join(user_home, "OneDrive*", "Document*", "cnab_converter")))

    candidatos_unicos = list(dict.fromkeys(os.path.abspath(c) for c in candidatos))
    for candidato in candidatos_unicos:
        if os.path.isdir(os.path.join(candidato, "logic")):
            return candidato

    raise CnabIntegracaoError(
        "Não encontrei o projeto cnab_converter (pasta com logic/config_loader.py "
        "etc.). Defina a variável de ambiente CNAB_CONVERTER_PATH apontando para "
        "a raiz do projeto cnab_converter, ou coloque-o como pasta irmã de "
        "Dashboard_Tesouraria/. Caminhos tentados: " + ", ".join(candidatos_unicos)
    )


def _garantir_logic_no_path() -> None:
    """Insere a raiz do cnab_converter em sys.path uma única vez."""
    global _cnab_logic_carregado
    if _cnab_logic_carregado:
        return

    raiz_origem = _localizar_cnab_converter()
    raiz = _espelhar_cnab_converter_localmente(raiz_origem)
    if raiz not in sys.path:
        sys.path.insert(0, raiz)
    logger.info("cnab_converter localizado em: %s", raiz)

    _cnab_logic_carregado = True


def _importar_logic():
    """
    Importa os módulos do cnab_converter sob demanda (não no topo do
    arquivo) — assim o backend inteiro não quebra se o cnab_converter
    não estiver disponível; só a geração de CNAB fica indisponível,
    com uma mensagem clara em vez de um ImportError genérico no boot.
    """
    _garantir_logic_no_path()
    try:
        from logic.cnab_generator import CNABGenerator  # noqa: PLC0415
        from logic.config_loader import ConfigError, ConfigLoader  # noqa: PLC0415
        from logic.excel_reader import agrupar_pagamentos  # noqa: PLC0415
    except ImportError as e:
        raise CnabIntegracaoError(
            f"Encontrei a pasta do cnab_converter, mas não consegui importar "
            f"logic/: {e}. Confirme que pandas está instalado no mesmo "
            f"ambiente Python do backend (pip install pandas)."
        ) from e

    return CNABGenerator, ConfigLoader, ConfigError, agrupar_pagamentos


# ──────────────────────────────────────────────────────────────────────
# Adaptação: registros do Flask (dicts já formatados por
# services/pagamentos_service.py) → DataFrame no formato que
# logic.excel_reader/logic.cnab_generator esperam.
# ──────────────────────────────────────────────────────────────────────


def _montar_dataframe_pagamentos(
    registros: list[dict[str, Any]],
    data_pagamento: str | None = None,
):
    """
    Monta o DataFrame de pagamentos a partir dos registros já formatados
    por pagamentos_service._formatar_registro_arquivo_txt().

    Mapeamento de colunas (nosso campo → coluna esperada pelo
    logic.excel_reader._classify_pagamento / CNABGenerator._pag/_bol):

        contraparte     → nome
        vl_liquido      → valor
        cnpj_cpf        → cpf_cnpj
        banco           → banco
        agencia         → agencia   (logic já separa DV internamente)
        conta           → conta     (idem)
        codigo_barras   → codigo_barras
                nm_doc_contabil → doc_contabil   (usado para classificar BOLETO/TED/TRANSF)
                af              → identificador  (vira "seu número" no segmento)
                dt_vencimento   → data_pagamento/data_vencimento (fallback)

        Regra de data:
            - Se data_pagamento for informada no request, ela prevalece e é
                propagada para todo o lote.
            - Se não for informada, mantém a data de vencimento da linha.
    """
    import pandas as pd  # import local: só precisa existir quando esta função roda

    data_lote = (data_pagamento or "").strip()

    linhas = []
    for r in registros:
        data_linha = (r.get("dt_vencimento") or "").strip()
        data_efetiva = data_lote or data_linha
        linhas.append({
            "nome": r.get("contraparte") or "",
            "valor": r.get("vl_liquido") or 0,
            "cpf_cnpj": r.get("cnpj_cpf") or "",
            "banco": r.get("banco") or "",
            "agencia": r.get("agencia") or "",
            "conta": r.get("conta") or "",
            "codigo_barras": r.get("codigo_barras") or "",
            "doc_contabil": r.get("nm_doc_contabil") or "",
            "identificador": r.get("af") or "",
            "data_pagamento": data_efetiva,
            "data_vencimento": data_efetiva,
        })

    return pd.DataFrame(linhas)


def _montar_dataframe_aplicacoes(selecoes: list[dict[str, Any]]):
    """
    Monta o DataFrame para tipo_pagamento="APLICACAO".

    logic.cnab_generator.CNABGenerator._apl() só precisa de duas colunas:
    "fundo" (chave que bate com aplicacoes.contas no config.json do
    cnab_converter — ex.: "PGA", "FCBE", "HORIZONTE 2040") e "valor". A
    conta bancária do fundo vem do config.json, não da nossa base.

    `selecoes` é uma lista de {"fundo": ..., "valor": ...} que o
    frontend monta a partir da seleção do usuário na tela Aplicações
    (o usuário escolhe o fundo por linha — ver nota em
    aplicacoes_service.py sobre por que isso não é automático).
    """
    import pandas as pd

    linhas = [{"fundo": s.get("fundo") or "", "valor": s.get("valor") or 0} for s in selecoes]
    return pd.DataFrame(linhas)


# ──────────────────────────────────────────────────────────────────────
# API pública deste módulo
# ──────────────────────────────────────────────────────────────────────


@lru_cache(maxsize=1)
def listar_fundos_aplicacao() -> list[str]:
    """Retorna as chaves de fundo configuradas em aplicacoes.contas do config.json."""
    _, ConfigLoader, ConfigError, _ = _importar_logic()
    try:
        cfg = ConfigLoader()
    except ConfigError as e:
        raise CnabIntegracaoError(f"config.json do cnab_converter inválido: {e}") from e
    return list(cfg.aplicacoes_config.get("contas", {}).keys())


def gerar_arquivos_cnab_pagamentos(
    registros: list[dict[str, Any]],
    data_pagamento: str | None = None,
    tipo_pagamento: str = "PGA",
) -> dict[str, bytes]:
    """
    Gera um arquivo CNAB por grupo (tipo_pagamento, forma_lancamento) —
    exatamente o mesmo fluxo de gui/app.py::ConversionWorker.run() para
    o modo "pagamentos": classifica cada linha (BOLETO/TED/TRANSF/
    tributo), agrupa, e chama CNABGenerator.generate() uma vez por
    grupo.

    Args:
        registros: linhas já formatadas de pagamentos (ver
            _montar_dataframe_pagamentos para os campos usados).
        data_pagamento: dd/mm/yyyy — se None, cada linha usa sua
            própria data de vencimento como fallback (comportamento
            padrão do CNAB240Generator).
        tipo_pagamento: seleciona o perfil pagador no config.json
            ("PGA" → PAGADOR_BPGA). Ver ConfigLoader._select_profile.

    Returns:
        {nome_do_arquivo: conteudo_em_bytes} — um item por grupo
        classificado. Nada é gravado em disco aqui; quem chamar decide
        se serve direto como download ou zipa.

    Raises:
        CnabIntegracaoError: se o cnab_converter não for encontrado/
            importável, se config.json for inválido, ou se algum
            grupo falhar ao gerar (ex.: fundo não cadastrado).
    """
    CNABGenerator, ConfigLoader, ConfigError, agrupar_pagamentos = _importar_logic()

    df = _montar_dataframe_pagamentos(registros, data_pagamento=data_pagamento)
    if df.empty:
        raise CnabIntegracaoError("Nenhum registro válido para gerar CNAB.")

    grupos = agrupar_pagamentos(df)
    if not grupos:
        raise CnabIntegracaoError(
            "Nenhum pagamento pôde ser classificado (BOLETO/TED/TRANSF/tributo). "
            "Confira se os campos banco/agência/conta ou código de barras vieram "
            "preenchidos para as linhas selecionadas."
        )

    try:
        cfg = ConfigLoader(tipo_pagamento=tipo_pagamento)
    except ConfigError as e:
        raise CnabIntegracaoError(f"config.json do cnab_converter inválido: {e}") from e

    gen = CNABGenerator(cfg)
    agora = datetime.now().strftime("%Y%m%d_%H%M%S")
    arquivos: dict[str, bytes] = {}
    erros: list[str] = []

    for (tipo_grp, forma_grp), sub_df in grupos.items():
        if sub_df.empty:
            continue
        try:
            conteudo = gen.generate(
                sub_df,
                tipo_pagamento=tipo_pagamento,
                payment_date=data_pagamento,
                forma_lancamento=forma_grp,
            )
            nome = f"CNAB_{tipo_grp}_{agora}.txt"
            arquivos[nome] = conteudo.encode("ascii", errors="replace")
            logger.info("Grupo %s (%s registros) gerado com sucesso", tipo_grp, len(sub_df))
        except Exception as e:  # noqa: BLE001 — precisa reportar qual grupo falhou
            logger.error("Erro ao gerar grupo %s: %s", tipo_grp, e)
            erros.append(f"{tipo_grp}: {e}")

    if not arquivos:
        raise CnabIntegracaoError(
            "Nenhum arquivo pôde ser gerado. Erros: " + "; ".join(erros)
        )
    if erros:
        # Gerou pelo menos um grupo, mas outro(s) falharam — não aborta,
        # só loga; quem chamou decide se quer expor isso na resposta.
        logger.warning("Alguns grupos falharam: %s", "; ".join(erros))

    return arquivos


def gerar_arquivo_cnab_aplicacoes(
    selecoes: list[dict[str, Any]],
    data_pagamento: str | None = None,
) -> bytes:
    """
    Gera o CNAB de transferência para aplicações (fundos BTG), usando
    o perfil PAGADOR_BBJUSMP (selecionado automaticamente pelo
    ConfigLoader quando tipo_pagamento="APLICACAO").
    """
    CNABGenerator, ConfigLoader, ConfigError, _ = _importar_logic()

    df = _montar_dataframe_aplicacoes(selecoes)
    if df.empty:
        raise CnabIntegracaoError("Nenhuma aplicação selecionada para gerar CNAB.")

    try:
        cfg = ConfigLoader(tipo_pagamento="APLICACAO")
    except ConfigError as e:
        raise CnabIntegracaoError(f"config.json do cnab_converter inválido: {e}") from e

    gen = CNABGenerator(cfg)
    try:
        conteudo = gen.generate(df, tipo_pagamento="APLICACAO", payment_date=data_pagamento)
    except Exception as e:  # noqa: BLE001
        raise CnabIntegracaoError(f"Erro ao gerar CNAB de aplicações: {e}") from e

    return conteudo.encode("ascii", errors="replace")
