"""
services/pagamentos_service.py
──────────────────────────────
Lógica de negócio para pagamentos programados e liquidados.

Responsabilidades:
  - Definir quais status filtrar (programados vs liquidados)
  - Formatar datas e valores no Python (sem FORMAT no SQL)
  - Montar a resposta final {"data": [...], "totais": {...}}
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from integrations.cnab_converter import gerar_arquivos_cnab_pagamentos
from queries.pagamentos_queries import (
    NATUREZAS_EXCLUIDAS,
    PAGAMENTOS_LIQUIDADOS_BASE,
    PAGAMENTOS_LIQUIDADOS_TOTAIS,
    STATUS_DESCRICAO,
    STATUS_LIQUIDADOS,
    STATUS_PROGRAMADOS,
)
from repositories.pagamentos_repository import (
    buscar_pagamentos,
    buscar_pagamentos_arquivo_txt,
    buscar_pagamentos_por_ids,
    buscar_totais_pagamentos,
)
from utils.perfis import perfil_key, perfil_sort_key

logger = logging.getLogger(__name__)


def _normalizar_natureza(valor: str | None) -> str:
    if not valor:
        return ""
    return " ".join(str(valor).upper().split())


GRUPOS_NATUREZA: dict[str, set[str]] = {
    "BENEFÍCIOS DE PESSOAL": {
        "P-AUXÍLIO CRECHE - P. PRÓPRIO",
        "P-CONTRIBUIÇÃO PLANO DE SAÚDE - P. PRÓPRIO",
        "P-DESP. AUXÍLIO FLEXÍVEL (DIRIGENTES)",
        "P-DESP. AUXÍLIO FLEXÍVEL (P.CEDIDO)",
        "P-DESP. AUXÍLIO FLEXÍVEL (P.PRÓPRIO)",
        "P-DESP. C/ AUXÍLIO ODONTOLÓGICO - P . PRÓPRIO",
        "P-DESP. C/ AUXÍLIO ODONTOLÓGICO - P. PRÓPRIO",
        "P-DESP. C/ AUXÍLIO SAÚDE - COMPETÊNCIA ANTERIOR",
        "P-DESP. C/ AUXÍLIO SAÚDE (DIRIGENTES)",
        "P-DESP. C/ AUXÍLIO SAÚDE (DIRIGENTES) - INVEST",
        "P-DESP. C/ AUXÍLIO SAÚDE (P. CEDIDO)",
        "P-DESP. C/ AUXÍLIO SAÚDE (P. CEDIDO) - INVEST",
        "P-DESP. C/ AUXÍLIO SAÚDE (P. PRÓPRIO)",
        "P-DESP. C/ AUXÍLIO SAÚDE (P. PRÓPRIO) - INVEST",
        "P-DESP. C/ PATROCÍNIO PREVID - CEDIDOS",
        "P-DESP. C/ PATROCÍNIO PREVID - DIRIGENTES",
        "P-DESP. C/ PATROCÍNIO PREVID - P. PROPRIO",
        "P-DESP. C/ SAÚDE E BEM-ESTAR - RETENÇÃO",
        "P-DESP. C/ SAÚDE E BEM-ESTAR (P.PRÓPRIO)",
        "P-DESP. C/ SEGURO DE VIDA P. PRÓPRIO",
        "P-DESP. C/ VALE REFEIÇÃO - DIRIGENTE",
        "P-DESP. C/ VALE REFEIÇÃO - P. CEDIDO",
        "P-DESP. C/ VALE REFEIÇÃO - P. PRÓPRIO",
        "P-DESP. C/ VALE REFEIÇÃO - P. PRÓPRIO - INVEST",
        "P-DESP. C/ VALE REFEIÇÃO DIRIGENTE - INVEST",
        "P-DESP. C/ VALE REFEIÇÃO P. CEDIDO - INVEST",
        "P-SEGURO INVALIDEZ - PREVID COMPL (P.PRÓPRIO)",
        "P-SEGURO VIDA - PREVID COMPL (P.PRÓPRIO)",
    },
    "CAPACITAÇÕES E CONGRESSOS": {
        "P-DESP. C/ BOLSA DE ESTUDO",
        "P-DESP. C/ CAPACITAÇÃO (CONSELHEIROS)",
        "P-DESP. C/ CAPACITAÇÃO (DIRIGENTES)",
        "P-DESP. C/ CAPACITAÇÃO (P. CEDIDO)",
        "P-DESP. C/ CAPACITAÇÃO (P. PRÓPRIO)",
        "P-DESP. C/ CERTIFICAÇÕES",
        "P-DESP. C/ CERTIFICAÇÕES - INVEST",
        "P-DESP. C/ PASSAGENS TREINAMENTOS",
        "P-DESP. C/ PASSAGENS TREINAMENTOS - INVEST",
        "P-DESP. C/ TREINAMENTO PRESENCIAIS - C/ ENCARGOS",
        "P-DESP. C/ TREINAMENTOS/CONGRESSOS - ONLINE (EAD)",
        "P-DESP. C/ TREINAMENTOS/CONGRESSOS - ONLINE (EAD) - INVEST",
        "P-DESP. C/ TREINAMENTOS/CONGRESSOS PRESENCIAIS",
        "P-DESP. C/ TREINAMENTOS/CONGRESSOS PRESENCIAIS - INVEST",
        "P-DEV.DIRETA SEGURO PARTICIPANTE - INVALIDEZ",
        "P-DEVOLUÇÃO EMPRÉSTIMO PATROCINADOR",
    },
    "CONCESSÕES DE EMPRÉSTIMOS": {
        "P-CONCESSÃO DE EMPRÉSTIMO",
        "P-IOF - CONCESSAO DE EMPRESTIMO",
        "P-SEGURO - CONCESSAO DE EMPRESTIMO",
        "P-TAXA ADM PGA - CONCESSAO DE EMPRESTIMO",
    },
    "DESPESAS DIRETAS DE INVESTIMENTOS": {
        "P- LIQUIDAÇÃO CUSTODIANTE",
        "P-DESP. C/ CUSTODIANTE",
        "P-DESP. C/ CUSTODIANTE - PB",
        "P-DESP. CBLC - TARIFA BANCÁRIA",
        "P-DESP. CETIP - CADASTRO",
        "P-DESP. CETIP - TARIFA BANCÁRIA",
        "P-DESP. INVESTIMENTO - IOF",
        "P-DESP. SELIC - CADASTRO",
        "P-DESP. SELIC -TARIFA BANCÁRIA",
        "R-RESSARCIMENTO CETIP",
    },
    "DEVOLUÇÕES": {
        "P-DEV. CONTR FACULTATIVA - TX CARREG PARTICIPANTE",
        "P-DEV. CONTR NORMAL - TX CARREG AUTOPATROCINADO",
        "P-DEV. CONTR NORMAL - TX CARREG PARTICIPANTE",
        "P-DEV. CONTR NORMAL - TX CARREG PATROCINADOR",
        "P-DEV. CONTR VINCULADA - TX CARREG AUTOPATROCINADO",
        "P-DEV. CONTR VINCULADA - TX CARREG PARTICIPANTE",
        "P-DEV. CONTRIBUIÇÃO INDEVIDA",
        "P-DEV. DE CONTR FACUL GRAT NATALINA - RAS - PARTICIPANTE",
        "P-DEV. DE CONTRIB FACULTATIVA PARTICIPANTE - RAS",
        "P-DEV. DE CONTRIB NORMAL PARTICIPANTE - FCBE",
        "P-DEV. DE CONTRIB NORMAL PARTICIPANTE - RAN",
        "P-DEV. DE CONTRIB NORMAL PATROCINADOR - FCBE",
        "P-DEV. DE CONTRIB NORMAL PATROCINADOR - RAN",
        "P-DEV. DE CONTRIB VINCULADA PARTICIPANTE - RAS",
        "P-DEV. SEGURO PARTICIPANTE - INVALIDEZ",
        "P-DEVOL. CONTRIBUIÇÃO INDEVIDA - PGA",
        "P-DEVOLUÇÃO ADESÃO AUTOMÁTICA",
        "P-DEVOLUÇÃO DEP. INDEVIDOS - PGA",
        "P-DEVOLUÇÃO PORTABILIDADE (SAÍDA) -  EFPC",
        "P-DEVOLUÇÃO RECEITA CONCURSO - OUTRAS REC ADM",
        "P-DEVOLUÇÃO REENQUADRAMENTO",
    },
    "DIF. RENTABILIDADE - PB X PGA": {
        "P-TRANSF DIF. RENTABILIDADE - PB X PGA",
    },
    "ESTAGIÁRIOS": {
        "P-DESP. C/ BOLSA ESTÁGIO",
        "P-DESP. C/ BOLSA ESTAGIO - INVEST",
        "P-DESP. C/ VALE REFEIÇÃO - ESTAGIÁRIOS",
        "P-DESP. C/ VALE REFEIÇÃO ESTAGIÁRIO - INVEST",
        "P-DESP. C/ VALE TRANSPORTE - ESTAGIÁRIOS",
        "P-DESP. C/ VALE TRANSPORTE ESTAGIÁRIO - INVEST",
    },
    "FOLHA DE BENEFICIÁRIOS": {
        "P - BENEFÍCIOS DE PRESTAÇÃO ÚNICA - APOSENTADORIA NORMAL",
        "P - BENEFÍCIOS DE PRESTAÇÃO ÚNICA - INVALIDEZ",
        "P - BENEFÍCIOS DE PRESTAÇÃO ÚNICA - SUPLEMENTAR",
        "P-APOSENTADORIA NORMAL",
        "P-APOSENTADORIA POR INVALIDEZ",
        "P-BENEFÍCIO SUPLEMENTAR",
        "P-BENEFÍCIOS DE PRESTAÇÃO ÚNICA - MORTE",
        "P-IRRF S/ BENEFÍCIOS",
        "P-IRRF S/ BENEFÍCIOS PAGOS EXTERIOR",
        "P-PENSÃO POR MORTE",
    },
    "FOLHA DE PESSOAL": {
        "P-ADIANTAMENTO 13º - PENSÃO - P.CEDIDO INVEST",
        "P-ADIANTAMENTO 13º - PENSÃO - P.PROPRIO PREV",
        "P-ADIANTAMENTO DE 13º - P. PRÓPRIO - INVEST",
        "P-ADIANTAMENTO DE 13º - P. PRÓPRIO - PREVID",
        "P-ADIANTAMENTO DE 13º - PESSOAL CEDIDO - INVEST",
        "P-ADIANTAMENTO DE 13º - PESSOAL CEDIDO - PREVID",
        "P-ADIANTAMENTO DE 13º -DIRIGENTES - INVEST",
        "P-ADIANTAMENTO DE 13º -DIRIGENTES - PREVID",
        "P-ADIANTAMENTO FÉRIAS - DIRIGENTES",
        "P-ADIANTAMENTO FÉRIAS - DIRIGENTES - INVEST",
        "P-ADIANTAMENTO FÉRIAS - P.CEDIDO",
        "P-ADIANTAMENTO FÉRIAS - P.PRÓPRIO",
        "P-ADIANTAMENTO FÉRIAS - P.PRÓPRIO - INVEST",
        "P-CAPITAL SOCIAL - SICOOB",
        "P-CONTRAPARTIDA PLANO DE SAÚDE - P. PRÓPRIO",
        "P-CONTRAPARTIDA PREVIDENCIA - DIRIGENTES",
        "P-CONTRAPARTIDA PREVIDENCIA - P. PROPRIO",
        "P-CONTRIBUIÇÃO SINDICAL",
        "P-DESP ABONO PECUNIARIO - P.PROPRIO",
        "P-DESP. C/ FOLHA DE PAGAMENTO DE PESSOAL",
        "P-DESP. C/ INDENIZ FERIAS NAO GOZADAS - DIRIGENTES - PREV",
        "P-DESP. C/ PENSÃO ALIM - P.PRÓPRIO - PREV",
        "P-DESP. C/ PENSÃO ALIM - PESSOAL CEDIDO - INVEST",
        "P-DESP. C/ PENSÃO ALIM S/ FÉRIAS",
        "P-DESP. C/ PESSOAL PRÓPRIO",
        "P-DESP. C/ RESSARCIMENTO DIRIGENTE - COMP ANTERIOR",
        "P-DESP. C/ RESSARCIMENTO DIRIGENTE INVEST - COMP ANTERIOR",
        "P-DESP. C/ RESSARCIMENTO DIRIGENTES",
        "P-DESP. C/ RESSARCIMENTO DIRIGENTES - INVEST",
        "P-DESP. C/ RESSARCIMENTO P. CEDIDO",
        "P-DESP. C/ RESSARCIMENTO P. CEDIDO - COMP ANTERIOR",
        "P-DESP. C/ RESSARCIMENTO P. CEDIDO - INVEST",
        "P-DESP. C/ RESSARCIMENTO P. CEDIDO INVEST - COMP ANTERIOR",
        "P-DESP. C/ SALÁRIO - COMITÊ DE AUDITORIA - PREV",
        "P-DESP. C/ SALÁRIO - CONSELHEIROS - PREV",
        "P-DESP. C/ SALÁRIO - CONSELHO DELIBERATIVO",
        "P-DESP. C/ SALÁRIO - CONSELHO FISCAL",
        "P-DESP. C/ SALÁRIO - DIRIGENTES - INVEST",
        "P-DESP. C/ SALÁRIO - DIRIGENTES - PREV",
        "P-DESP. C/ SALÁRIO - PESSOAL CEDIDO - INVEST",
        "P-DESP. C/ SALÁRIO - PESSOAL CEDIDO - PREV",
        "P-DESP. C/ SALÁRIO - SALÁRIO P.PRÓPRIO - INVEST",
        "P-DESP. C/ SALÁRIO - SALÁRIO P.PRÓPRIO - PREV",
        "P-EMPRÉSTIMO - E-CONSIGNADO",
        "P-EMPRÉSTIMO CONSIGNADO - SICOOB",
        "P-EMPRÉSTIMO CONSIGNADO - VIVA PREVIDENCIA",
        "P-ENCARGO (FGTS) - DIRIGENTES - PREV",
        "P-ENCARGO (FGTS) - P. PRÓPRIO - INVEST",
        "P-ENCARGO (FGTS) - P. PRÓPRIO - PREVIDENCIAL",
        "P-FÉRIAS P.PRÓPRIO - PREV",
        "P-INSS (PATRONAL) COMITÊ DE AUDITORIA - PREV",
        "P-INSS (PATRONAL) DIRIGENTES - PREV",
        "P-INSS (PATRONAL) P. PRÓPRIO - INVEST",
        "P-INSS (PATRONAL) P. PRÓPRIO - PREV",
        "P-INSS RET. S/ FÉRIAS - PREVID",
        "P-PGTO 13º - DIRIGENTES - INVEST.",
        "P-PGTO 13º - DIRIGENTES - INVEST",
        "P-PGTO 13º - DIRIGENTES - PREVID",
        "P-PGTO 13º - P.PRÓPRIO - INVEST",
        "P-PGTO 13º - P.PRÓPRIO - PREVID",
        "P-PGTO 13º -P. CEDIDO - INVEST.",
        "P-PGTO 13º -P. CEDIDO - INVEST",
        "P-PGTO 13º -P. CEDIDO - PREVID",
        "P-PGTO 13º -PENSÃO ALIMENTÍCIA - PREVID",
        "P-PGTO ENCARGO FGTS - 13º",
        "P-PGTO ENCARGO INSS - 13º",
        "P-PGTO RESCISÃO - IRRF 13º",
        "P-RESCISÃO - FGTS",
        "P-RESCISÃO - PAGAMENTO",
        "P-RETENÇÃO INSS COAUD- RETIDO",
        "P-RETENÇÃO INSS DIRIGENTES - RETIDO",
        "P-RETENÇÃO INSS P. PROPRIO - RETIDO",
        "P-RETENÇÃO IRRF COMITE DE AUDITORIA",
        "P-RETENÇÃO IRRF CONSELHEIRO - PREV",
        "P-RETENÇÃO IRRF CONSELHO DELIBERATIVO",
        "P-RETENÇÃO IRRF CONSELHO FISCAL",
        "P-RETENÇÃO IRRF DIRIGENTES - PREV",
        "P-RETENÇÃO IRRF P. CEDIDO - PREV",
        "P-RETENÇÃO IRRF P. PRÓPRIO - PREV",
    },
    "PORTABILIDADES": {
        "P-PORTABILIDADE (SAÍDA) -  EAPC",
        "P-PORTABILIDADE (SAÍDA) -  EFPC",
    },
    "PROVISÕES CONTINGENCIAIS": {
        "P-CONTINGÊNCIAS JUDICIAIS",
        "P-DESP. C/ PROCESSOS JUDICIAIS",
    },
    "REENQUADRAMENTOS": {
        "P - JUSMPREV - MOVIMENTAÇÃO CONTAS - PB",
        "P-ACERTO INVESTIMENTOS PB X PGA",
        "P-MIGRAÇÃO DE PERFIS DE INVESTIMENTO",
        "P-MULTA DE CONTRIBUIÇÃO EM ATRASO - AUTOPATROCINADOS",
        "P-MULTA DE CONTRIBUIÇÃO EM ATRASO - PARTICIPANTE",
        "P-MULTA DE CONTRIBUIÇÃO EM ATRASO - PATROCINADOR",
        "P-RESSARC RENDIMENTO PGA",
        "P-TAXA CARREGAMENTO AUTO - JUROS CONTR ATRASO",
        "P-TAXA CARREGAMENTO PARTICIPANTE - JUROS CONTR ATRASO",
        "P-TAXA CARREGAMENTO PATROCINADOR - JUROS CONTR ATRASO",
        "P-TAXA DE CARREGAMENTO AUTOPATROCINADO",
        "P-TAXA DE CARREGAMENTO PARTICIPANTE",
        "P-TAXA DE CARREGAMENTO PATROCINADOR",
        "P-TX CARREG GRAT NATALINA - PARTICIPANTE",
        "P-TX CARREG GRAT NATALINA - PATROCINADOR",
        "R-MIGRAÇÃO DE PERFIS DE INVESTIMENTO",
    },
    "REPASSE CAR": {
        "P-DEV. SEGURO MORTE - VIA MAPA",
        "P-DEV. SEGURO PARTICIPANTE - MORTE",
        "P-REPASSE SEGURADORA - INVALIDEZ",
        "P-REPASSE SEGURADORA - MORTE",
    },
    "RESGATES": {
        "P-IRRF S/ RESGATES",
        "P-IRRF S/ RESGATES PAGOS EXTERIOR",
        "P-RESGATE DE CONTRIBUIÇÃO",
    },
    "TRIBUTOS": {
        "P-DESP. C/ IPTU",
        "P-DESP. C/ TRIBUTOS (COFINS)",
        "P-DESP. C/ TRIBUTOS (COFINS) - DEP. JUDICIAL",
        "P-DESP. C/ TRIBUTOS (PIS)",
        "P-DESP. C/ TRIBUTOS (PIS) - DEP. JUDICIAL",
        "P-DESP. C/ TRIBUTOS (PIS/COFINS)",
        "P-DESP. C/ TRIBUTOS (TAFIC)",
        "P-TARIFA BANCÁRIA - PB",
    },
    "TX CARREGAMENTO": {
        "P-TX CARREG ASSISTIDOS",
        "P-TX CARREG BPD PARTIC",
        "R-CONTRIBUIÇÃO P/ CUSTEIO - ASSISTIDOS",
    },
    "VIAGENS E ESTADIAS": {
        "P-DESP. C/ DIÁRIAS (CONSELHEIROS)",
        "P-DESP. C/ DIÁRIAS (DIRIGENTES)",
        "P-DESP. C/ DIÁRIAS (P. CEDIDO)",
        "P-DESP. C/ DIÁRIAS (P. PRÓPRIO)",
        "P-DESP. C/ DIÁRIAS (P. PRÓPRIO) - INVEST",
        "P-DESP. C/ DIÁRIAS CONVIDADOS",
        "P-DESP. C/ DIÁRIAS TREINAMENTOS",
        "P-DESP. C/ DIÁRIAS TREINAMENTOS - INVEST",
        "P-DESP. C/ PASSAGENS",
        "P-DESP. C/ PASSAGENS CONVIDADOS",
    },
    "TERCEIROS": {
        "P- MENSALIDADE CONVENIO - SESC",
        "P-AQUISIÇÃO DE EQUIP. INFORMATICA - SEM DEPRE",
        "P-AQUISIÇÃO DE EQUIPAMENTOS",
        "P-AQUISIÇÃO DE MÓVEIS",
        "P-DESP. BLOOMBERG - ENCARGO PIS/COFINS",
        "P-DESP. BLOOMBERG - LÍQUIDO",
        "P-DESP. BLOOMBERG - TRIBUTO",
        "P-DESP. C/ ADMINISTRADOR - VALE REFEIÇÃO E ALIMENTAÇÃO",
        "P-DESP. C/ ASSINATURAS/PUBLICAÇÕES/PERIÓDICOS C/ RETENÇÕES",
        "P-DESP. C/ AUDITORIA CONTÁBIL",
        "P-DESP. C/ CESSÃO DE USO DE EQUIPAMENTOS DE INFORMÁTICA",
        "P-DESP. C/ COMERCIALIZAÇÃO DE PLANOS",
        "P-DESP. C/ COMUNICAÇÃO E MARKETING",
        "P-DESP. C/ COMUNICAÇÃO E MARKETING - COMP. ANTERIOR",
        "P-DESP. C/ COMUNICAÇÃO E MARKETING-EPP/ME",
        "P-DESP. C/ COMUNICAÇÃO E MARKETING-EPP/ME - COMP ANTERIOR",
        "P-DESP. C/ CONCURSOS E SELEÇÕES",
        "P-DESP. C/ CONCURSOS E SELEÇÕES - COMP. ANTERIOR",
        "P-DESP. C/ CONSULTORIA ATUARIAL",
        "P-DESP. C/ CONSULTORIA CONTÁBIL",
        "P-DESP. C/ CONSULTORIA E ASSESSORIA DE GESTÃO",
        "P-DESP. C/ CONSULTORIA GESTÃO/PLANEJAMENTO",
        "P-DESP. C/ CONSULTORIA IMOBILIÁRIA",
        "P-DESP. C/ COPEIRA (STF) - COMPETÊNCIA ANTERIOR",
        "P-DESP. C/ DESENVOLVIMENTO DE SOFTWARE - ME",
        "P-DESP. C/ EDUCAÇÃO FINANCEIRA E PREVIDENCIAL",
        "P-DESP. C/ FRETES E CARRETOS",
        "P-DESP. C/ LICENCIAMENTO DE SOFTWARE",
        "P-DESP. C/ LICENCIAMENTO DE SOFTWARE - COMP. ANTERIOR",
        "P-DESP. C/ LICENCIAMENTO DE SOFTWARE - ME",
        "P-DESP. C/ LOCAÇÃO DE EQUIPAMENTOS",
        "P-DESP. C/ MATERIAL DE LIMPEZA",
        "P-DESP. C/ MEDICINA DO TRABALHO",
        "P-DESP. C/ MENSAGEIRO (STF) - COMPETÊNCIA ANTERIOR",
        "P-DESP. C/ PAGAMENTO SEGUROS DIVERSOS",
        "P-DESP. C/ PESQUISA DE MERCADO E OPINIAO PUBLICA",
        "P-DESP. C/ PGTO DIRETO - TERCEIRIZAÇÃO DE MÃO DE OBRA",
        "P-DESP. C/ PREMIAÇÕES E CONCURSOS",
        "P-DESP. C/ RECEPCIONISTA (STF) - COMPETÊNCIA ANTERIOR",
        "P-DESP. C/ RECURSOS HUMANOS",
        "P-DESP. C/ RECURSOS HUMANOS - ME",
        "P-DESP. C/ RESSARCIMENTO AO STF",
        "P-DESP. C/ RESSARCIMENTO AO STF - COMPETÊNCIA ANTERIOR",
        "P-DESP. C/ RETENÇÕES A RECOLHER (IRRF)",
        "P-DESP. C/ SEGURO D&O",
        "P-DESP. C/ SEGURO DE IMÓVEL",
        "P-DESP. C/ SERVENTE (STF) - COMPETÊNCIA ANTERIOR",
        "P-DESP. C/ TERCEIRIZAÇÃO DE MÃO DE OBRA",
        "P-DESP. C/ TREINAMENTO IN COMPANY",
        "P-DESP. C/ TREINAMENTO IN COMPANY S/RETENÇÃO",
        "P-DEVOLUÇÃO DEPÓSITO CAUÇÃO",
        "P-INSS 11% S/SERV.  TERC.",
        "P-IOF EMPRESTIMO A RECOLHER",
        "P-IR A RECOLHER P. FÍSICA",
        "P-IR A RECOLHER P. FÍSICA - PREMIO",
        "P-IR A RECOLHER-COINF",
        "P-PAGAMENTO TRIBUTOS PLANO - COINF",
        "P-PAGAMENTO TRIBUTOS PLANO - GEABE",
        "P-PIS/COFINS/CSLL A RECOLHER-COINF",
        "P-RESSARCIMENTO CETIP",
        "P-RESSARCIMENTO CETIP - FCBE",
        "P-RESSARCIMENTO SELIC",
        "R-RESSARC.  TRIBUTOS - DCTFWEB",
    },
    "DESPESAS GERAIS": {
        "P-ADIANTAMENTO DE ALUGUEIS",
        "P-ADIANTAMENTO DE CONDOMÍNIO",
        "P-CAUÇÃO ALUGUEIS",
        "P-DEPOSITO CAUCAO - ALUGUEL",
        "P-DESP. C/ ÁGUA E ESGOTO",
        "P-DESP. C/ ALUGUEL",
        "P-DESP. C/ AQUISIÇÃO DE CERTIF/ASSINATURAS DIGITAIS",
        "P-DESP. C/ AQUISIÇÃO LICENÇA DE SOFTWARE",
        "P-DESP. C/ ASSINATURAS/PUBLICAÇÕES/PERIÓDICOS",
        "P-DESP. C/ ASSINATURAS/PUBLICAÇÕES/PERIÓDICOS - INVEST",
        "P-DESP. C/ ASSINATURAS/PUBLICAÇÕES/PERIÓDICOS - INVEST PGA",
        "P-DESP. C/ BRINDES",
        "P-DESP. C/ CARTÓRIO",
        "P-DESP. C/ CONDOMÍNIO",
        "P-DESP. C/ CONTRIBUIÇÕES ASSOCIAÇÕES/ENTIDADES/SINDICATOS",
        "P-DESP. C/ CÓPIAS E IMPRESSÕES",
        "P-DESP. C/ CORREIOS",
        "P-DESP. C/ DESLOCAMENTO DE PESSOAL",
        "P-DESP. C/ ENERGIA ELÉTRICA",
        "P-DESP. C/ EVENTOS INSTITUCIONAIS INTERNOS/EXTERNOS",
        "P-DESP. C/ INFRAESTRUTURA - SEDE",
        "P-DESP. C/ INFRAESTRUTURA - SEDE - COMP. ANTERIOR",
        "P-DESP. C/ INFRAESTRUTURA - SEDE -  RETENÇÃO",
        "P-DESP. C/ INTERNET",
        "P-DESP. C/ MANUTENÇÃO DE EQUIPAMENTOS",
        "P-DESP. C/ MANUTENÇÃO PREDIAL",
        "P-DESP. C/ MATERIAL DE EXPEDIENTE",
        "P-DESP. C/ MATERIAL DE INFORMÁTICA",
        "P-DESP. C/ MATERIAL GRÁFICO",
        "P-DESP. C/ RELACIONAMENTO PÚBLICO (INTERNO E EXTERNO)",
        "P-DESP. C/ SERVIÇOS CONTRATADOS",
        "P-DESP. C/ SERVIÇOS CONTRATADOS C/RETENÇÕES",
        "P-DESP. C/ TARIFA BANCÁRIA - PB",
        "P-DESP. C/ TARIFAS BANCÁRIAS",
        "P-DESP. C/ TELEFONIA FIXA",
        "P-DESP. C/ TELEFONIA MÓVEL",
        "P-DESP. C/ TELEFONIA MÓVEL - INVEST",
        "P-DEV. ADES. AUTOMÁTICA - RENT. NEGATIVA - PGA",
        "P-DEV. CONTR. INDEVIDA - RENT. NEGATIVA - PGA",
        "P-DEV. DE CONTRIB CUSTEIO PARTICIPANTE",
        "P-DEV. DE CONTRIB CUSTEIO PARTICIPANTE FCBE",
        "P-DEV. DE CONTRIB CUSTEIO PATROCINADOR",
        "P-DEV. DE CONTRIB CUSTEIO PATROCINADOR FCBE",
        "P-IR A RECOLHER",
        "P-OUTRAS DESPESAS",
        "P-PIS/COFINS/CSLL A RECOLHER",
    },
}

NATUREZA_PARA_GRUPO: dict[str, str] = {
    _normalizar_natureza(natureza): grupo
    for grupo, naturezas in GRUPOS_NATUREZA.items()
    for natureza in naturezas
}


# ──────────────────────────────────────────────────────────────────────
# Helpers de formatação
# ──────────────────────────────────────────────────────────────────────


def _formatar_data(valor: date | datetime | None) -> str | None:
    """Converte date/datetime → dd/MM/yyyy. Retorna None se nulo."""
    if valor is None:
        return None
    if isinstance(valor, datetime):
        return valor.strftime("%d/%m/%Y")
    return valor.strftime("%d/%m/%Y")


def _formatar_valor(valor: Decimal | float | None) -> float:
    """Converte Decimal/None → float para serialização JSON."""
    if valor is None:
        return 0.0
    return float(valor)


def _status_int(valor: Any) -> int | None:
    """
    Normaliza IC_STATUS para int antes de consultar STATUS_DESCRICAO.

    O driver ODBC/pyodbc pode retornar IC_STATUS como str (ex.: "2"),
    Decimal ou int, dependendo do tipo da coluna no SQL Server. Sem essa
    normalização, STATUS_DESCRICAO.get("2") nunca bate com a chave int 2
    e o resultado cai sempre no fallback "DESCONHECIDO".
    """
    if valor is None:
        return None
    try:
        return int(valor)
    except (TypeError, ValueError):
        logger.warning("IC_STATUS com valor não conversível para int: %r", valor)
        return None


def _formatar_registro(row: dict[str, Any]) -> dict[str, Any]:
    """Formata um registro individual de pagamento para a resposta JSON."""
    status = _status_int(row.get("IC_STATUS"))
    nm_natureza = _normalizar_natureza(row.get("NM_NATUREZA"))
    return {
        "id_area": row.get("ID_AREA"),
        "status": status,
        "status_descricao": STATUS_DESCRICAO.get(status, "DESCONHECIDO"),
        "nr_sequencial_mov": row.get("NR_SEQUENCIAL_MOV"),
        "dt_vencimento": _formatar_data(row.get("DT_VENCIMENTO")),
        "dt_competencia": _formatar_data(row.get("DT_COMPETENCIA")),
        "contraparte": row.get("CONTRAPARTE"),
        "id_plano": row.get("ID_PLANO"),
        "grupo_natureza": NATUREZA_PARA_GRUPO.get(nm_natureza, "Outros"),
        "vl_liquido": _formatar_valor(row.get("VL_LIQUIDO")),
        "vl_bruto": _formatar_valor(row.get("VL_BRUTO")),
        "nr_doc_contabil": row.get("NR_DOC_CONTABIL"),
    }


def _pivotar_pagamentos_por_perfil(
    rows: list[dict[str, Any]],
    coluna_data_row: str = "DT_VENCIMENTO",
    coluna_valor_row: str = "VL_LIQUIDO",
) -> tuple[list[dict[str, Any]], list[str], dict[str, float]]:
    """
    Agrupa as linhas de pagamento por AF (ID_AREA + NR_SEQUENCIAL_MOV),
    somando o valor por perfil em colunas dinâmicas.

    Args:
        coluna_data_row: coluna do row bruto usada como data de exibição.
            "DT_VENCIMENTO" (padrão, Programados) ou "DT_REF" (Liquidados
            — CASE WHEN LMN.DT_IDENT_REC IS NULL THEN LMF.DT_LIQUIDACAO
            ELSE LMN.DT_IDENT_REC END, alinhado ao Tableau).
        coluna_valor_row: coluna do row bruto usada como valor monetário.
            "VL_LIQUIDO" (padrão, Programados) ou "VL_REAL" (Liquidados
            — COALESCE(LMN.VL_LIQUIDACAO, MFN.VL_LIQUIDO)).
    """
    perfis: set[str] = set()
    por_af: dict[tuple[Any, Any], dict[str, Any]] = {}
    ordem_af: list[tuple[Any, Any]] = []
    totais_por_perfil: dict[str, float] = {}

    for row in rows:
        chave = (row.get("ID_AREA"), row.get("NR_SEQUENCIAL_MOV"))
        perfil = perfil_key(row.get("ID_PERFIL"))
        valor = _formatar_valor(row.get(coluna_valor_row))
        perfis.add(perfil)

        if chave not in por_af:
            status = _status_int(row.get("IC_STATUS"))
            por_af[chave] = {
                "id_area": row.get("ID_AREA"),
                "af": row.get("NR_SEQUENCIAL_MOV"),
                "dt_vencimento": _formatar_data(row.get(coluna_data_row)),
                "dt_competencia": _formatar_data(row.get("DT_COMPETENCIA")),
                "dt_cadastro": _formatar_data(row.get("DT_CADASTRO")),
                "dt_documento": _formatar_data(row.get("DT_DOCUMENTO")),
                "dt_validacao": _formatar_data(row.get("DT_VALIDACAO")),
                "dt_cancelamento": _formatar_data(row.get("DT_CANCELAMENTO")),
                "id_usuario_valid": row.get("ID_USUARIO_VALID"),
                "assinante_1": row.get("ID_ASSINANTE_1"),
                "assinante_2": row.get("ID_ASSINANTE_2"),
                "assinante_3": row.get("ID_ASSINANTE_3"),
                "dt_validacao_2": _formatar_data(row.get("DT_VALIDACAO_2")),
                "dt_validacao_3": _formatar_data(row.get("DT_VALIDACAO_3")),
                "ic_origem": row.get("IC_ORIGEM"),
                "ic_manual": row.get("IC_MANUAL"),
                "nm_inf_contabil": row.get("NM_INF_CONTABIL"),
                "contraparte": row.get("CONTRAPARTE"),
                "natureza": row.get("NM_NATUREZA"),
                "nr_doc_contabil": row.get("NR_DOC_CONTABIL"),
                "legenda": row.get("LEGENDA"),
                "banco": _derivar_banco_origem(
                    row.get("CONTRAPARTE"), row.get("NM_NATUREZA")
                ),
                "status": status,
                "status_descricao": STATUS_DESCRICAO.get(status, "DESCONHECIDO"),
                "_perfis": {},
                "vl_liquido_total": 0.0,
                "vl_taxa_adm_retida": 0.0,
                "vl_iof_retencao_plano": 0.0,
            }
            ordem_af.append(chave)

        linha = por_af[chave]
        if _derivar_banco_origem(row.get("CONTRAPARTE"), row.get("NM_NATUREZA")) == "BTG-PACTUAL":
            linha["banco"] = "BTG-PACTUAL"
        linha["_perfis"][perfil] = linha["_perfis"].get(perfil, 0.0) + valor
        linha["vl_liquido_total"] += valor
        taxa_adm_retida = min(
            linha["vl_taxa_adm_retida"],
            _formatar_valor(row.get("VL_TAXA_ADM_RETIDA")),
        )
        linha["vl_liquido_total"] += taxa_adm_retida - linha["vl_taxa_adm_retida"]
        linha["vl_taxa_adm_retida"] = taxa_adm_retida
        iof_retencao_plano = min(
            linha["vl_iof_retencao_plano"],
            _formatar_valor(row.get("VL_IOF_RETENCAO_PLANO")),
        )
        linha["vl_liquido_total"] += iof_retencao_plano - linha["vl_iof_retencao_plano"]
        linha["vl_iof_retencao_plano"] = iof_retencao_plano
        totais_por_perfil[perfil] = totais_por_perfil.get(perfil, 0.0) + valor

    perfis_ordenados = sorted(perfis, key=perfil_sort_key)

    data: list[dict[str, Any]] = []
    for chave in ordem_af:
        linha = por_af[chave]
        perfis_dict = linha.pop("_perfis")
        for perfil in perfis_ordenados:
            linha[perfil] = _formatar_valor(perfis_dict.get(perfil, 0.0))
        linha["vl_liquido_total"] = _formatar_valor(linha["vl_liquido_total"])
        linha["vl_taxa_adm_retida"] = _formatar_valor(linha["vl_taxa_adm_retida"])
        linha["vl_iof_retencao_plano"] = _formatar_valor(linha["vl_iof_retencao_plano"])
        data.append(linha)

    totais_por_perfil = {p: _formatar_valor(totais_por_perfil.get(p, 0.0)) for p in perfis_ordenados}

    return data, perfis_ordenados, totais_por_perfil


def _formatar_registro_arquivo_txt(row: dict[str, Any]) -> dict[str, Any]:
    """
    Formata uma linha da aba "Arquivo TXT" (base para geração de CNAB).

    banco/agencia/conta/codigo_barras/cnpj_cpf vêm None enquanto a
    query não tiver a origem real desses dados (ver TODO em
    queries/pagamentos_queries.py::PAGAMENTOS_ARQUIVO_TXT) — o
    frontend já sabe exibir "—" nesse caso.
    """
    status = _status_int(row.get("IC_STATUS"))
    return {
        "id_area": row.get("ID_AREA"),
        "status": status,
        "status_descricao": STATUS_DESCRICAO.get(status, "DESCONHECIDO"),
        "af": row.get("NR_SEQUENCIAL_MOV"),
        "dt_vencimento": _formatar_data(row.get("DT_VENCIMENTO")),
        "contraparte": row.get("CONTRAPARTE"),
        "nr_doc_contabil": row.get("NR_DOC_CONTABIL"),
        "nm_doc_contabil": row.get("NM_DOC_CONTABIL"),
        "vl_liquido": _formatar_valor(row.get("VL_LIQUIDO")),
        "banco": row.get("BANCO"),
        "agencia": row.get("AGENCIA"),
        "conta": row.get("CONTA"),
        "codigo_barras": row.get("CODIGO_BARRAS"),
        "cnpj_cpf": row.get("CNPJ_CPF"),
    }


def _formatar_totais(totais: dict[str, Any]) -> dict[str, Any]:
    """Formata os totais agregados para a resposta JSON."""
    return {
        "total_registros": totais.get("total_registros", 0),
        "total_liquido": _formatar_valor(totais.get("total_liquido")),
        "total_bruto": _formatar_valor(totais.get("total_bruto")),
    }


# ──────────────────────────────────────────────────────────────────────
# Funções públicas
# ──────────────────────────────────────────────────────────────────────


def get_programados(
    data_inicio: str | None = None,
    data_fim: str | None = None,
    documento_contabil: str | None = None,
    status: list[int] | None = None,
    perfis: list[int] | None = None,
) -> dict[str, Any]:
    """
    Retorna pagamentos programados (status 1=NÃO AUTORIZADO, 2=AUTORIZADO).

    Exclui as naturezas em NATUREZAS_EXCLUIDAS — mesma lista
    compartilhada usada por get_liquidados(), para os dois painéis
    ficarem sempre espelhados nessa regra.

    status: filtro opcional — restringe a [1,2] default para um
    subconjunto (ex.: [2] só Autorizado). perfis: filtro opcional por
    MFN.ID_PERFIL (ex.: [2,4,5]) — aplicado no WHERE, antes do pivô.

    Returns:
        {"data": [...uma linha por AF, com uma coluna por perfil...],
         "perfis": [...nomes de coluna de perfil presentes...],
         "totais": {"total_registros", "total_liquido", "total_bruto"},
         "totais_por_perfil": {"PGA": 1234.56, "FCBE": 0.0, ...}}
    """
    filtros: dict[str, Any] = {
        "status": status or STATUS_PROGRAMADOS,
        "data_inicio": data_inicio,
        "data_fim": data_fim,
        "documento_contabil": documento_contabil,
        "excluir_naturezas": NATUREZAS_EXCLUIDAS,
        "apenas_perfis": perfis,
    }

    logger.info("Buscando pagamentos programados")
    rows = buscar_pagamentos(filtros)
    totais = buscar_totais_pagamentos(filtros)
    data, perfis, totais_por_perfil = _pivotar_pagamentos_por_perfil(rows)
    totais["total_liquido"] = _formatar_valor(totais.get("total_liquido")) + sum(
        _formatar_valor(linha.get("vl_taxa_adm_retida"))
        + _formatar_valor(linha.get("vl_iof_retencao_plano"))
        for linha in data
    )

    return {
        "data": data,
        "perfis": perfis,
        "totais": _formatar_totais(totais),
        "totais_por_perfil": totais_por_perfil,
    }


# Naturezas que, quando a contraparte é PACTUAL, indicam que a
# operação passou pelo custodiante BTG-Pactual em vez do fluxo padrão
# via Banco do Brasil — usado só para exibição (banco_origem), não
# altera nenhum valor financeiro.
NATUREZAS_BTG_PACTUAL: set[str] = {
    "P-DESP. CETIP - TARIFA BANCÁRIA",
    "P-DESP. SELIC -TARIFA BANCÁRIA",
    "R-RESSARCIMENTO CETIP",
    "P-DESP. C/ CUSTODIANTE",
    "P-DESP. C/ CUSTODIANTE - PB",
}


def _derivar_banco_origem(contraparte: str | None, nm_natureza: str | None) -> str:
    """
    banco_origem — campo derivado (display only), não é uma nova regra
    financeira: só rotula de onde a operação efetivamente saiu, para o
    resumo simplificado de Resgates (get_resgates()).

        PACTUAL + natureza em NATUREZAS_BTG_PACTUAL → 'BTG-PACTUAL'
        qualquer outro caso                          → 'BANCO DO BRASIL'
    """
    if (contraparte or "").strip().upper() == "PACTUAL" and (
        (nm_natureza or "").strip().upper() in {n.upper() for n in NATUREZAS_BTG_PACTUAL}
    ):
        return "BTG-PACTUAL"
    return "BANCO DO BRASIL"


_PERFIS_RESGATES_ORDEM = [
    "PGA",
    "FCBE",
    "HORIZONTE 40",
    "HORIZONTE 50",
    "PROTEGIDO",
    "HORIZONTE 40 PASSIVO",
    "HORIZONTE 50 PASSIVO",
]


def get_resgates(
    data_inicio: str | None = None,
    data_fim: str | None = None,
    status: list[int] | None = None,
    perfis: list[int] | None = None,
    banco: str | None = None,
) -> dict[str, Any]:
    """Adapta a resposta de Programados para a tabela de Resgates.

    A consulta, os filtros de status/perfil/data e o pivô são exatamente os
    mesmos de ``get_programados``. Resgates só omite documento_contabil.
    """
    resultado = get_programados(
        data_inicio=data_inicio,
        data_fim=data_fim,
        documento_contabil=None,
        status=status,
        perfis=perfis,
    )
    resultado["perfis"] = _PERFIS_RESGATES_ORDEM.copy()
    resultado["totais_por_perfil"] = {
        perfil: resultado["totais_por_perfil"].get(perfil, 0.0)
        for perfil in resultado["perfis"]
    }
    for linha in resultado["data"]:
        linha["BANCO"] = linha.get("banco", "BANCO DO BRASIL")
        linha["LEGENDA"] = linha.get("legenda")
    if banco:
        banco_normalizado = banco.strip().upper()
        resultado["data"] = [
            linha for linha in resultado["data"]
            if str(linha.get("BANCO") or "").strip().upper() == banco_normalizado
        ]
        resultado["perfis"] = _PERFIS_RESGATES_ORDEM.copy()
        resultado["totais"] = {
            "total_registros": len(resultado["data"]),
            "total_liquido": _formatar_valor(sum(
                _formatar_valor(linha.get("vl_liquido_total"))
                for linha in resultado["data"]
            )),
            "total_bruto": _formatar_valor(sum(
                _formatar_valor(linha.get("vl_bruto_total"))
                for linha in resultado["data"]
            )),
        }
        resultado["totais_por_perfil"] = {
            perfil: _formatar_valor(sum(
                _formatar_valor(linha.get(perfil))
                for linha in resultado["data"]
            ))
            for perfil in resultado["perfis"]
        }
    return resultado


def exportar_excel_resgates(
    data_inicio: str | None = None,
    data_fim: str | None = None,
    data_execucao: str | None = None,
    status: list[int] | None = None,
    perfis: list[int] | None = None,
    banco: str | None = None,
    resultado: dict[str, Any] | None = None,
) -> tuple[bytes, str]:
    """
    Gera o Excel de Resgates com a mesma resposta filtrada da tabela,
    acrescida das colunas "BANCO" e "LEGENDA"
    (MF.NM_INF_ADICIONAL) e do nome de arquivo no formato de lote
    (NN_R_DDMMYYYY.xlsx — ver services/lote_exportacao_service.py).

    Usa get_resgates(), que por sua vez reutiliza integralmente
    get_programados(), para que tela e Excel tenham os mesmos dados.

    SEM filtro de documento contábil — removido de Resgates por
    completo (backend e frontend).

    data_execucao (YYYY-MM-DD), se informada:
    - sobrescreve a coluna DATA de TODAS as linhas do Excel (exibição
      apenas — nunca é gravada de volta no banco)
    - vira a data usada no nome do arquivo (DDMMYYYY)
    Sem data_execucao, usa a data de vencimento de cada linha (como em
    Programados) e a data de hoje no nome do arquivo.

    Returns:
        (conteudo_xlsx, nome_arquivo) — nome_arquivo já vem pronto no
        padrão NN_R_DDMMYYYY.xlsx, com o sequencial do lote do dia.
    """
    from io import BytesIO

    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    from services.lote_exportacao_service import proximo_nome_arquivo

    if resultado is None:
        resultado = get_resgates(
            data_inicio=data_inicio,
            data_fim=data_fim,
            status=status,
            perfis=perfis,
            banco=banco,
        )
    linhas = resultado["data"]
    perfis = resultado["perfis"]
    if banco:
        banco_normalizado = banco.strip().upper()
        linhas = [
            linha for linha in linhas
            if str(linha.get("BANCO") or linha.get("banco") or "").strip().upper() == banco_normalizado
        ]
    data_override: datetime | None = None
    if data_execucao:
        try:
            data_override = datetime.strptime(data_execucao, "%Y-%m-%d")
        except ValueError:
            logger.warning("data_execucao inválida, ignorando override: %s", data_execucao)

    colunas = [
        "DATA", "LEGENDA", "BANCO", *[p.upper() for p in perfis],
    ]

    wb = Workbook()
    ws = wb.active
    ws.title = "Resgates"
    fonte_padrao = Font(name="Arial", size=10)
    fonte_header = Font(name="Arial", size=10, bold=True, color="FFFFFF")
    ws.append(colunas)
    for celula in ws[1]:
        celula.font = fonte_header
        celula.fill = PatternFill(
            start_color="1F4E78", end_color="1F4E78", fill_type="solid"
        )
        celula.alignment = Alignment(horizontal="center")

    for linha in linhas:
        if data_override is not None:
            data_valor = data_override
        else:
            data_str = linha.get("dt_vencimento") or ""
            try:
                data_valor = datetime.strptime(data_str, "%d/%m/%Y") if data_str else None
            except ValueError:
                data_valor = data_str
        ws.append([
            data_valor,
            linha.get("LEGENDA"),
            linha.get("BANCO"),
            *[_formatar_valor(linha.get(perfil, 0.0)) for perfil in perfis],
        ])

    linha_total = len(linhas) + 2
    ws.cell(row=linha_total, column=1, value="TOTAL")
    for celula in ws[linha_total]:
        celula.font = Font(name="Arial", size=10, bold=True)

    primeira_coluna_monetaria = 4
    ultima_coluna = len(colunas)
    for coluna in range(primeira_coluna_monetaria, ultima_coluna):
        letra = get_column_letter(coluna)
        formula = f"=SUM({letra}2:{letra}{len(linhas) + 1})" if linhas else 0
        celula = ws.cell(row=linha_total, column=coluna, value=formula)
        celula.number_format = "R$ #,##0.00"

    larguras = {1: 14, 2: 32, 3: 20}
    for coluna in range(1, ultima_coluna + 1):
        ws.column_dimensions[get_column_letter(coluna)].width = larguras.get(coluna, 16)
        for linha_excel in ws.iter_rows(
            min_row=2, max_row=len(linhas) + 1, min_col=coluna, max_col=coluna
        ):
            for celula in linha_excel:
                celula.font = fonte_padrao
                if coluna == 1 and isinstance(celula.value, datetime):
                    celula.number_format = "DD/MM/YYYY"
                elif coluna >= primeira_coluna_monetaria and coluna < ultima_coluna:
                    celula.number_format = "R$ #,##0.00"

    ws.freeze_panes = "A2"
    buffer = BytesIO()
    wb.save(buffer)

    data_para_nome = data_override.date() if data_override else date.today()
    nome_arquivo = proximo_nome_arquivo(tipo="R", data_arquivo=data_para_nome)

    return buffer.getvalue(), nome_arquivo


def exportar_excel_pagamentos(
    data_inicio: str | None = None,
    data_fim: str | None = None,
    documento_contabil: str | None = None,
    resultado: dict[str, Any] | None = None,
) -> bytes:
    """Gera o Excel a partir da prévia ou, por compatibilidade, dos filtros."""
    from io import BytesIO

    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    if resultado is None:
        resultado = get_programados(
            data_inicio=data_inicio,
            data_fim=data_fim,
            documento_contabil=documento_contabil,
        )
    linhas = resultado["data"]
    perfis = resultado["perfis"]
    colunas = [
        "DATA", "AF", "PROCESSO", "CONTRAPARTE", "STATUS",
        *[p.upper() for p in perfis], "TAXA ADM. RETIDA",
        "IOF (RETENÇÃO PLANO)", "TOTAL",
    ]

    wb = Workbook()
    ws = wb.active
    ws.title = "Pagamentos Programados"
    fonte_padrao = Font(name="Arial", size=10)
    fonte_header = Font(name="Arial", size=10, bold=True, color="FFFFFF")
    ws.append(colunas)
    for celula in ws[1]:
        celula.font = fonte_header
        celula.fill = PatternFill(
            start_color="1F4E78", end_color="1F4E78", fill_type="solid"
        )
        celula.alignment = Alignment(horizontal="center")

    for linha in linhas:
        data_str = linha.get("dt_vencimento") or ""
        try:
            data_valor = datetime.strptime(data_str, "%d/%m/%Y") if data_str else None
        except ValueError:
            data_valor = None
        ws.append([
            data_valor or data_str,
            linha.get("af"),
            linha.get("nr_doc_contabil"),
            linha.get("contraparte"),
            linha.get("status_descricao"),
            *[_formatar_valor(linha.get(perfil, 0.0)) for perfil in perfis],
            _formatar_valor(linha.get("vl_taxa_adm_retida")),
            _formatar_valor(linha.get("vl_iof_retencao_plano")),
            _formatar_valor(linha.get("vl_liquido_total")),
        ])

    linha_total = len(linhas) + 2
    ws.cell(row=linha_total, column=1, value="TOTAL")
    for celula in ws[linha_total]:
        celula.font = Font(name="Arial", size=10, bold=True)

    primeira_coluna_monetaria = 6
    ultima_coluna = len(colunas)
    for coluna in range(primeira_coluna_monetaria, ultima_coluna + 1):
        letra = get_column_letter(coluna)
        formula = f"=SUM({letra}2:{letra}{len(linhas) + 1})" if linhas else 0
        celula = ws.cell(row=linha_total, column=coluna, value=formula)
        celula.number_format = "R$ #,##0.00"

    larguras = {1: 14, 2: 14, 3: 16, 4: 28, 5: 18}
    for coluna in range(1, ultima_coluna + 1):
        ws.column_dimensions[get_column_letter(coluna)].width = larguras.get(coluna, 16)
        for linha_excel in ws.iter_rows(
            min_row=2, max_row=len(linhas) + 1, min_col=coluna, max_col=coluna
        ):
            for celula in linha_excel:
                celula.font = fonte_padrao
                if coluna == 1 and isinstance(celula.value, datetime):
                    celula.number_format = "DD/MM/YYYY"
                elif coluna >= primeira_coluna_monetaria:
                    celula.number_format = "R$ #,##0.00"

    ws.freeze_panes = "A2"
    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def get_liquidados(
    data_inicio: str | None = None,
    data_fim: str | None = None,
    documento_contabil: str | None = None,
) -> dict[str, Any]:
    """
    Retorna pagamentos liquidados (status 3=LIQUIDADO).

    Regras alinhadas ao Tableau:
    - Data de referência = DT_REF (CASE: LMN.DT_IDENT_REC ?? LMF.DT_LIQUIDACAO)
    - Valor exibido = VL_REAL (COALESCE: LMN.VL_LIQUIDACAO ?? MFN.VL_LIQUIDO)
    - JOIN em LIQUIDA_MOV_NATUREZA (LMN) com as 6 chaves corretas
    - Exclui as naturezas em NATUREZAS_EXCLUIDAS — mesma lista
      compartilhada de get_programados (centralizada em
      queries/pagamentos_queries.py, não duplicada aqui)

    Returns:
        {"data": [...uma linha por AF, com uma coluna por perfil...],
         "perfis": [...nomes de coluna de perfil presentes...],
         "totais": {"total_registros", "total_liquido", "total_bruto"},
         "totais_por_perfil": {"PGA": 1234.56, "FCBE": 0.0, ...}}
    """
    filtros: dict[str, Any] = {
        "status": STATUS_LIQUIDADOS,  # [3]
        "data_inicio": data_inicio,
        "data_fim": data_fim,
        "documento_contabil": documento_contabil,
        "coluna_data": "CASE WHEN LMN.DT_IDENT_REC IS NULL THEN LMF.DT_LIQUIDACAO ELSE LMN.DT_IDENT_REC END",
        "excluir_naturezas": NATUREZAS_EXCLUIDAS,
    }

    logger.info("Buscando pagamentos liquidados (referência: DT_REF = DT_IDENT_REC ?? DT_LIQUIDACAO)")
    rows = buscar_pagamentos(filtros, query_base=PAGAMENTOS_LIQUIDADOS_BASE)
    totais = buscar_totais_pagamentos(filtros, query_totais=PAGAMENTOS_LIQUIDADOS_TOTAIS)
    data, perfis, totais_por_perfil = _pivotar_pagamentos_por_perfil(
        rows,
        coluna_data_row="DT_REF",
        coluna_valor_row="VL_REAL",
    )

    return {
        "data": data,
        "perfis": perfis,
        "totais": _formatar_totais(totais),
        "totais_por_perfil": totais_por_perfil,
    }


def get_arquivo_txt(
    data_inicio: str | None = None,
    data_fim: str | None = None,
    documento_contabil: str | None = None,
    perfis: list[int] | None = None,
) -> dict[str, Any]:
    """
    Retorna a base de pagamentos para geração de CNAB (aba "Arquivo TXT").

    Usa o mesmo filtro de status dos programados (1=NÃO AUTORIZADO,
    2=AUTORIZADO) — faz sentido gerar remessa apenas para pagamentos
    ainda não liquidados. Se precisar incluir liquidados também, ajustar
    aqui (não na query).

    BUG CORRIGIDO: esta função não aplicava excluir_naturezas — e a
    query PAGAMENTOS_ARQUIVO_TXT nem sequer fazia JOIN com
    NATUREZA_FINANC, então naturezas excluídas em Programados/Liquidados
    continuavam aparecendo aqui (e indo para o CNAB gerado a partir
    desta aba). Corrigido: JOIN adicionado na query + mesma lista
    NATUREZAS_EXCLUIDAS aplicada aqui, para as 3 abas ficarem
    consistentes entre si.

    Returns:
        {"data": [...]}  — sem "totais": a soma de valor é feita no
        frontend a partir da seleção de linhas marcadas pelo usuário,
        não do total geral da lista.
    """
    filtros: dict[str, Any] = {
        "status": STATUS_PROGRAMADOS,
        "data_inicio": data_inicio,
        "data_fim": data_fim,
        "documento_contabil": documento_contabil,
        "excluir_naturezas": NATUREZAS_EXCLUIDAS,
        "apenas_perfis": perfis,
    }

    logger.info("Buscando base do arquivo TXT (CNAB)")
    rows = buscar_pagamentos_arquivo_txt(filtros)

    return {"data": [_formatar_registro_arquivo_txt(r) for r in rows]}


def gerar_cnab(
    ids: list[str],
    data_pagamento: str | None = None,
) -> dict[str, bytes]:
    """
    Gera os arquivos CNAB para os pagamentos selecionados na aba
    "Arquivo TXT".

    Args:
        ids: lista de strings "{id_area}-{nr_sequencial_mov}" — o mesmo
            formato usado como `data-id` dos checkboxes no frontend
            (ver js/app.js::renderTabelaArquivoTxt).
        data_pagamento: dd/mm/yyyy opcional. Se não informado, cada
            pagamento usa sua própria data de vencimento.

    Returns:
        {nome_do_arquivo: conteudo_em_bytes} — um arquivo por grupo
        (TED/BOLETO_BB/BOLETO_OUTROS/BOLETO_ARRECADACAO) classificado
        automaticamente a partir do DOCUMENTO_CONTABIL de cada linha.

    Raises:
        ValueError: id em formato inválido.
        CnabIntegracaoError: cnab_converter não encontrado, config.json
            inválido, ou nenhum grupo pôde ser gerado (ver mensagem).
    """
    pares: list[tuple[str, int]] = []
    for id_str in ids:
        try:
            # Divide da direita para a esquerda para suportar ID_AREA com hífen.
            id_area_str, seq_str = id_str.rsplit("-", 1)
            if not id_area_str:
                raise ValueError("id_area vazio")
            pares.append((id_area_str, int(seq_str)))
        except (ValueError, AttributeError) as e:
            raise ValueError(
                f"ID inválido: {id_str!r} (esperado 'id_area-nr_sequencial_mov')"
            ) from e

    if not pares:
        raise ValueError("Nenhum pagamento selecionado.")

    logger.info("Gerando CNAB para %d pagamento(s) selecionado(s)", len(pares))
    rows = buscar_pagamentos_por_ids(pares)
    registros = [_formatar_registro_arquivo_txt(r) for r in rows]

    return gerar_arquivos_cnab_pagamentos(registros, data_pagamento=data_pagamento)
