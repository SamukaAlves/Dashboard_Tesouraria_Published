const API_BASE = '/api';

async function apiGet(caminho, params = {}) {
  const query = new URLSearchParams();
  Object.entries(params).forEach(([chave, valor]) => {
    if (valor !== undefined && valor !== null && valor !== '') {
      query.set(chave, valor);
    }
  });
  const texto = query.toString();
  const resposta = await fetch(`${API_BASE}${caminho}${texto ? `?${texto}` : ''}`);

  let corpo = null;
  try {
    corpo = await resposta.json();
  } catch (_) {
  }

  if (!resposta.ok) {
    const mensagem = corpo?.erro || corpo?.detalhes || `Erro ${resposta.status} ao consultar ${caminho}`;
    throw new Error(mensagem);
  }
  return corpo;
}

async function apiPostForFile(caminho, body) {
  const resposta = await fetch(`${API_BASE}${caminho}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });

  if (!resposta.ok) {
    let corpo = null;
    try { corpo = await resposta.json(); } catch (_) { /* corpo vazio */ }
    const mensagem = corpo?.detalhes || corpo?.erro || `Erro ${resposta.status} ao consultar ${caminho}`;
    throw new Error(mensagem);
  }

  const disposition = resposta.headers.get('Content-Disposition') || '';
  const match = disposition.match(/filename="?([^"]+)"?/);
  const filename = match ? match[1] : 'arquivo.txt';
  const blob = await resposta.blob();
  return { blob, filename };
}

const Api = {
  getPagamentosProgramados(filtros = {}) {
    return apiGet('/pagamentos/programados', {
      data_inicio: filtros.dataInicio,
      data_fim: filtros.dataFim,
      documento_contabil: filtros.documentoContabil,
      status: filtros.status,
      banco: filtros.banco,
      perfil: (filtros.perfis && filtros.perfis.length) ? filtros.perfis.join(',') : undefined,
    });
  },
  getPagamentosLiquidados(filtros = {}) {
    return apiGet('/pagamentos/liquidados', {
      data_inicio: filtros.dataInicio,
      data_fim: filtros.dataFim,
      documento_contabil: filtros.documentoContabil,
    });
  },
  getPagamentosArquivoTxt(filtros = {}) {
    return apiGet('/pagamentos/arquivo-txt', {
      data_inicio: filtros.dataInicio,
      data_fim: filtros.dataFim,
      documento_contabil: filtros.documentoContabil,
      perfil: (filtros.perfis && filtros.perfis.length) ? filtros.perfis.join(',') : undefined,
    });
  },
  getResgates(filtros = {}) {
    // SEM documento_contabil — removido de Resgates por completo
    // (backend nem aceita esse parâmetro nessa rota).
    return apiGet('/resgates', {
      data_inicio: filtros.dataInicio,
      data_fim: filtros.dataFim,
      status: filtros.status,
      banco: filtros.banco,
      perfil: (filtros.perfis && filtros.perfis.length) ? filtros.perfis.join(',') : undefined,
    });
  },
  gerarCnab(ids, dataPagamento) {
    return apiPostForFile('/pagamentos/gerar-cnab', { ids, data_pagamento: dataPagamento || undefined });
  },

  getAplicacoes(filtros = {}) {
    return apiGet('/aplicacoes', {
      data_inicio: filtros.dataInicio,
      data_fim: filtros.dataFim,
    });
  },
  gerarCnabAplicacoes(selecoes, dataPagamento) {
    return apiPostForFile('/aplicacoes/gerar-cnab', {
      selecoes,
      data_pagamento: dataPagamento || undefined,
    });
  },

  getRecebimentos(filtros = {}) {
    return apiGet('/recebimentos', {
      data_inicio: filtros.dataInicio,
      data_fim: filtros.dataFim,
      tipo: filtros.tipo,
    });
  },
  getRecebimentosKpis() {
    return apiGet('/recebimentos/kpis');
  },

  getBoletosIdentificados(filtros = {}) {
    return apiGet('/recebimentos/boletos-identificados', {
      data_inicio: filtros.dataInicio,
      data_fim: filtros.dataFim,
      tipo_recebimento: filtros.tipoRecebimento,
      perfil: (filtros.perfis && filtros.perfis.length) ? filtros.perfis.join(',') : undefined,
    });
  },
  getDepositosAClassificar(filtros = {}) {
    return apiGet('/recebimentos/depositos-a-classificar', {
      data_inicio: filtros.dataInicio,
      data_fim: filtros.dataFim,
    });
  },

  getIndicadores(filtros = {}) {
    return apiGet('/indicadores', {
      data_inicio: filtros.dataInicio,
      data_fim: filtros.dataFim,
      documento_contabil: filtros.documentoContabil,
    });
  },
};
