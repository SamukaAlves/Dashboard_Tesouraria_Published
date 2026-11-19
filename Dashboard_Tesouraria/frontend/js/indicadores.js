const _BLUE  = '#1A5FA8';
const _BLUE2 = '#3183D1';
const _BLUE3 = '#6AABEE';
const _NAVY  = '#0F2B4A';
const _UP    = '#1D6A40';
const _DN    = '#A8200C';
const _AMBER = '#C07A10';

const PALETA = [
  '#1A5FA8', '#3183D1', '#6AABEE', '#0F2B4A',
  '#0D7A6F', '#5BA89A', '#C07A10', '#E8A838',
  '#6A4AB8', '#9B78D4', '#A8200C', '#D45050',
];

const _charts = {};

function _destroyChart(id) {
  if (_charts[id]) {
    _charts[id].destroy();
    delete _charts[id];
  }
}

function _fmt(valor) {
  return 'R$ ' + (Number(valor) || 0).toLocaleString('pt-BR', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function _fmtCompacto(valor) {
  const n = Number(valor) || 0;
  if (Math.abs(n) >= 1_000_000) return 'R$ ' + (n / 1_000_000).toLocaleString('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + 'M';
  if (Math.abs(n) >= 1_000)    return 'R$ ' + (n / 1_000).toLocaleString('pt-BR', { minimumFractionDigits: 0, maximumFractionDigits: 0 }) + 'K';
  return _fmt(n);
}

const _MESES_ABREV = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];

function _labelPeriodo(d) {
  const ano = Number(d?.ano);
  const mes = Number(d?.mes);
  if (ano && mes && mes >= 1 && mes <= 12) {
    return `${_MESES_ABREV[mes - 1]}/${String(ano).slice(-2)}`;
  }
  return d?.periodo ?? '';
}

function _setState(wrapEl, tipo, msg) {
  const old = wrapEl.querySelector('.ind-state');
  if (old) old.remove();
  if (!tipo) return;
  const div = document.createElement('div');
  div.className = 'ind-state' + (tipo === 'loading' ? ' loading' : '');
  div.textContent = tipo === 'loading' ? 'Carregando...' : (msg || 'Nenhum dado para os filtros selecionados.');
  wrapEl.appendChild(div);
}

function _getWrap(id) {
  return document.getElementById(id);
}

function _lerFiltrosIndicadores() {
  return {
    dataInicio: obterDataFiltro(document.getElementById('ind-filtro-inicio')?.value),
    dataFim: obterDataFiltro(document.getElementById('ind-filtro-fim')?.value),
    documentoContabil: document.getElementById('ind-filtro-doc')?.value || '',
  };
}

function _setAllLoading() {
  const ids = [
    'ind-chart-evolucao', 'ind-chart-perfil', 'ind-chart-natureza',
    'ind-chart-documento', 'ind-chart-aplicacoes', 'ind-chart-recebimentos',
  ];
  ids.forEach((id) => {
    const el = _getWrap(id);
    if (el) _setState(el, 'loading');
  });
}

function renderCards(totais) {
  const pag = totais?.pagamentos ?? 0;
  const rec = totais?.recebimentos ?? 0;
  const apl = totais?.aplicacoes ?? 0;
  const sal = totais?.saldo ?? 0;

  const setPag = document.getElementById('ind-kpi-pagamentos');
  if (setPag) setPag.textContent = _fmt(pag);

  const setRec = document.getElementById('ind-kpi-recebimentos');
  if (setRec) setRec.textContent = _fmt(rec);

  const setApl = document.getElementById('ind-kpi-aplicacoes');
  if (setApl) setApl.textContent = _fmt(apl);

  const setSal = document.getElementById('ind-kpi-saldo');
  if (setSal) {
    setSal.textContent = _fmt(sal);
    setSal.className = 'kpi-val ' + (sal >= 0 ? 'kpi-saldo-pos' : 'kpi-saldo-neg');
  }
}

function renderGraficoEvolucao(dados) {
  const wrap = _getWrap('ind-chart-evolucao');
  if (!wrap) return;
  _destroyChart('evolucao');

  if (!dados || !dados.length) {
    _setState(wrap, 'empty');
    return;
  }
  _setState(wrap, null);

  const canvas = wrap.querySelector('canvas');
  if (!canvas) return;

  const labels = dados.map((d) => _labelPeriodo(d));
  _charts['evolucao'] = new Chart(canvas, {
    type: 'bar',
    data: {
      labels,
      datasets: [
        {
          label: 'Pagamentos',
          data: dados.map((d) => d.pagamentos),
          backgroundColor: 'rgba(26,95,168,0.75)',
          borderColor: _BLUE,
          borderWidth: 1,
          borderRadius: 3,
          order: 1,
        },
        {
          label: 'Recebimentos',
          data: dados.map((d) => d.recebimentos),
          backgroundColor: 'rgba(13,122,111,0.75)',
          borderColor: '#0D7A6F',
          borderWidth: 1,
          borderRadius: 3,
          order: 2,
        },
        {
          label: 'Aplicações',
          data: dados.map((d) => d.aplicacoes),
          backgroundColor: 'rgba(192,122,16,0.75)',
          borderColor: _AMBER,
          borderWidth: 1,
          borderRadius: 3,
          order: 3,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { position: 'bottom', labels: { font: { size: 10 }, boxWidth: 12, padding: 10 } },
        tooltip: {
          callbacks: {
            label: (ctx) => ` ${ctx.dataset.label}: ${_fmt(ctx.raw)}`,
          },
        },
      },
      scales: {
        x: { ticks: { font: { size: 10 } }, grid: { display: false } },
        y: {
          ticks: {
            font: { size: 10 },
            callback: (v) => _fmtCompacto(v),
          },
          grid: { color: 'rgba(0,0,0,0.05)' },
        },
      },
    },
  });
}

function renderGraficoPorPerfil(dados) {
  const wrap = _getWrap('ind-chart-perfil');
  if (!wrap) return;
  _destroyChart('perfil');

  if (!dados || !dados.length) {
    _setState(wrap, 'empty');
    return;
  }
  _setState(wrap, null);
  const canvas = wrap.querySelector('canvas');
  if (!canvas) return;

  const labels = dados.map((d) => d.perfil);
  const valores = dados.map((d) => d.valor);
  const total = valores.reduce((s, v) => s + v, 0) || 1;

  _charts['perfil'] = new Chart(canvas, {
    type: 'bar',
    data: {
      labels,
      datasets: [{
        label: 'Pagamentos',
        data: valores,
        backgroundColor: labels.map((_, i) => PALETA[i % PALETA.length]),
        borderWidth: 0,
        borderRadius: 3,
      }],
    },
    options: {
      indexAxis: 'y',
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label: (ctx) => ` ${_fmt(ctx.raw)}  (${(ctx.raw / total * 100).toFixed(1)}%)`,
          },
        },
      },
      scales: {
        x: {
          ticks: { font: { size: 10 }, callback: (v) => _fmtCompacto(v) },
          grid: { color: 'rgba(0,0,0,0.05)' },
        },
        y: { ticks: { font: { size: 10 } }, grid: { display: false } },
      },
    },
  });
}

function renderGraficoPorNatureza(dados) {
  const wrap = _getWrap('ind-chart-natureza');
  if (!wrap) return;
  _destroyChart('natureza');

  if (!dados || !dados.length) {
    _setState(wrap, 'empty');
    return;
  }
  _setState(wrap, null);
  const canvas = wrap.querySelector('canvas');
  if (!canvas) return;

  const labels = dados.map((d) => d.natureza);
  const valores = dados.map((d) => d.valor);

  _charts['natureza'] = new Chart(canvas, {
    type: 'doughnut',
    data: {
      labels,
      datasets: [{
        data: valores,
        backgroundColor: labels.map((_, i) => PALETA[i % PALETA.length]),
        borderWidth: 2,
        borderColor: '#fff',
        hoverOffset: 6,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      cutout: '58%',
      plugins: {
        legend: {
          position: 'right',
          labels: { font: { size: 10 }, boxWidth: 12, padding: 8 },
        },
        tooltip: {
          callbacks: {
            label: (ctx) => {
              const item = dados[ctx.dataIndex];
              return ` ${_fmt(ctx.raw)}  (${item?.percentual ?? 0}%)`;
            },
          },
        },
      },
    },
  });
}

function renderGraficoPorDocumento(dados) {
  const wrap = _getWrap('ind-chart-documento');
  if (!wrap) return;
  _destroyChart('documento');

  if (!dados || !dados.length) {
    _setState(wrap, 'empty');
    return;
  }
  _setState(wrap, null);
  const canvas = wrap.querySelector('canvas');
  if (!canvas) return;

  const labels = dados.map((d) => d.documento);
  const valores = dados.map((d) => d.valor);
  const total = valores.reduce((s, v) => s + v, 0) || 1;

  _charts['documento'] = new Chart(canvas, {
    type: 'bar',
    data: {
      labels,
      datasets: [{
        label: 'Valor',
        data: valores,
        backgroundColor: labels.map((_, i) => PALETA[i % PALETA.length]),
        borderWidth: 0,
        borderRadius: 3,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label: (ctx) => ` ${_fmt(ctx.raw)}  (${(ctx.raw / total * 100).toFixed(1)}%)`,
          },
        },
      },
      scales: {
        x: { ticks: { font: { size: 10 }, maxRotation: 35 }, grid: { display: false } },
        y: {
          ticks: { font: { size: 10 }, callback: (v) => _fmtCompacto(v) },
          grid: { color: 'rgba(0,0,0,0.05)' },
        },
      },
    },
  });
}

function renderGraficoAplicacoes(dados) {
  const wrap = _getWrap('ind-chart-aplicacoes');
  if (!wrap) return;
  _destroyChart('aplicacoes');

  if (!dados || !dados.length) {
    _setState(wrap, 'empty');
    return;
  }
  _setState(wrap, null);
  const canvas = wrap.querySelector('canvas');
  if (!canvas) return;

  const labels = dados.map((d) => d.perfil);
  const valores = dados.map((d) => d.valor);

  _charts['aplicacoes'] = new Chart(canvas, {
    type: 'bar',
    data: {
      labels,
      datasets: [{
        label: 'Aplicações',
        data: valores,
        backgroundColor: 'rgba(192,122,16,0.8)',
        borderColor: _AMBER,
        borderWidth: 1,
        borderRadius: 3,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: (ctx) => ` ${_fmt(ctx.raw)}` } },
      },
      scales: {
        x: { ticks: { font: { size: 10 } }, grid: { display: false } },
        y: {
          ticks: { font: { size: 10 }, callback: (v) => _fmtCompacto(v) },
          grid: { color: 'rgba(0,0,0,0.05)' },
        },
      },
    },
  });
}

function renderGraficoRecebimentos(dados) {
  const wrap = _getWrap('ind-chart-recebimentos');
  if (!wrap) return;
  _destroyChart('recebimentos');

  if (!dados || !dados.length) {
    _setState(wrap, 'empty');
    return;
  }
  _setState(wrap, null);
  const canvas = wrap.querySelector('canvas');
  if (!canvas) return;

  const labels = dados.map((d) => d.tipo);
  const valores = dados.map((d) => d.valor);

  _charts['recebimentos'] = new Chart(canvas, {
    type: 'bar',
    data: {
      labels,
      datasets: [{
        label: 'Recebimentos',
        data: valores,
        backgroundColor: 'rgba(13,122,111,0.8)',
        borderColor: '#0D7A6F',
        borderWidth: 1,
        borderRadius: 3,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: (ctx) => ` ${_fmt(ctx.raw)}` } },
      },
      scales: {
        x: { ticks: { font: { size: 10 } }, grid: { display: false } },
        y: {
          ticks: { font: { size: 10 }, callback: (v) => _fmtCompacto(v) },
          grid: { color: 'rgba(0,0,0,0.05)' },
        },
      },
    },
  });
}

function _setErrorAll(msg) {
  const ids = [
    'ind-chart-evolucao', 'ind-chart-perfil', 'ind-chart-natureza',
    'ind-chart-documento', 'ind-chart-aplicacoes', 'ind-chart-recebimentos',
  ];
  ids.forEach((id) => {
    const el = _getWrap(id);
    if (el) _setState(el, 'error', msg || 'Não foi possível carregar os dados.');
  });
}

async function carregarIndicadores() {
  _setAllLoading();

  const filtros = _lerFiltrosIndicadores();

  try {
    const dados = await Api.getIndicadores(filtros);

    renderCards(dados.totais);
    renderGraficoEvolucao(dados.evolucao);
    renderGraficoPorPerfil(dados.por_perfil);
    renderGraficoPorNatureza(dados.por_natureza);
    renderGraficoPorDocumento(dados.por_documento);
    renderGraficoAplicacoes(dados.aplicacoes_por_perfil);
    renderGraficoRecebimentos(dados.recebimentos_por_tipo);
  } catch (e) {
    console.error('Erro ao carregar Indicadores:', e);
    renderCards({ pagamentos: 0, recebimentos: 0, aplicacoes: 0, saldo: 0 });
    _setErrorAll('Não foi possível carregar os dados. Verifique a conexão com o servidor.');
  }
}

function carregarPaginaIndicadores() {
  carregarIndicadores();
}
