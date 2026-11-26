document.getElementById('topbar-date').textContent = new Date().toLocaleDateString('pt-BR', {
  weekday: 'short', day: '2-digit', month: 'short', year: 'numeric'
});

function formatarDataFiltro(valor) {
  const partes = String(valor || '').split('-');
  return partes.length === 3 ? `${partes[2]}/${partes[1]}/${partes[0]}` : String(valor || '');
}

function obterDataFiltro(valor) {
  const texto = String(valor || '').trim();
  const partes = texto.split('/');
  if (partes.length !== 3 || !/^\d{2}\/\d{2}\/\d{4}$/.test(texto)) return '';
  const [dia, mes, ano] = partes;
  const data = new Date(Number(ano), Number(mes) - 1, Number(dia));
  if (data.getFullYear() !== Number(ano) || data.getMonth() !== Number(mes) - 1 || data.getDate() !== Number(dia)) return '';
  return `${ano}-${mes}-${dia}`;
}

function aplicarMascaraDataFiltro(evento) {
  const numeros = evento.target.value.replace(/\D/g, '').slice(0, 8);
  evento.target.value = numeros.replace(/(\d{2})(\d{2})(\d{1,4})/, '$1/$2/$3').replace(/(\d{2})(\d{2})$/, '$1/$2');
}

function aplicarMascaraValorContingencia(evento) {
  const numeros = (evento.target.value || '').replace(/\D/g, '').slice(0, 12);
  if (!numeros) {
    evento.target.value = '';
    return;
  }

  const inteiro = (numeros.slice(0, -2) || '0').replace(/^0+(?=\d)/, '');
  const centavos = numeros.slice(-2).padStart(2, '0');
  evento.target.value = `${inteiro || '0'},${centavos}`;
}

function limparValorAoFocar(evento) {
  const valor = String(evento.target.value || '').trim();
  if (!valor || /^0+(,0+)?$/.test(valor.replace(/\./g, ''))) {
    evento.target.value = '';
  }
}

document.querySelectorAll('.campo-data-filtro').forEach((campo) => {
  campo.addEventListener('input', aplicarMascaraDataFiltro);
  const seletorData = document.createElement('input');
  seletorData.type = 'date';
  seletorData.className = 'seletor-data-nativo';
  seletorData.tabIndex = -1;
  campo.parentElement.appendChild(seletorData);

  const abrirSeletorData = () => {
    const data = obterDataFiltro(campo.value);
    seletorData.value = data;
    if (typeof seletorData.showPicker === 'function') seletorData.showPicker();
    else seletorData.focus();
  };
  campo.addEventListener('click', abrirSeletorData);
  seletorData.addEventListener('change', () => {
    campo.value = formatarDataFiltro(seletorData.value);
  });
});

document.querySelectorAll('.campo-valor-contingencia').forEach((campo) => {
  campo.addEventListener('input', aplicarMascaraValorContingencia);
  campo.addEventListener('focus', limparValorAoFocar);
});

let pagPreview = null;
let pagExclusoes = [];
let pagIdManual = 0;

function parsearValorMoeda(valor) {
  const texto = String(valor || '').replace(/\./g, '').replace(',', '.');
  const numero = Number(texto);
  return Number.isFinite(numero) ? numero : 0;
}

function showPage(id, btn) {
  document.querySelectorAll('.page').forEach((p) => p.classList.remove('active'));
  document.querySelectorAll('.nav-item').forEach((n) => n.classList.remove('active'));
  document.getElementById('page-' + id).classList.add('active');
  btn.classList.add('active');
  const paginaPagamentos = document.getElementById('page-pagamentos');
  if (paginaPagamentos) paginaPagamentos.classList.toggle('resgates-view', id === 'pagamentos' && pagModo === 'resgates');
  carregarPagina(id);
}

const paginasCarregadas = new Set();

function carregarPagina(id) {
  if (paginasCarregadas.has(id)) return;
  paginasCarregadas.add(id);

  switch (id) {
    case 'pagamentos':    return carregarPaginaPagamentos();
    case 'aplicacoes':    return carregarPaginaAplicacoes();
    case 'recebimentos':  return carregarPaginaRecebimentos();
    case 'indicadores':   return carregarPaginaIndicadores();
    default: return;
  }
}

document.getElementById('btn-toggle-sidebar')?.addEventListener('click', () => {
  document.querySelector('.sidebar')?.classList.toggle('collapsed');
});

function escapeHtml(valor) {
  if (valor === null || valor === undefined) return '';
  return String(valor).replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[c]));
}

function formatarMoeda(valor) {
  return (Number(valor) || 0).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function formatarMoedaOuTraco(valor) {
  const num = Number(valor) || 0;
  return num === 0 ? '—' : formatarMoeda(num);
}

function pillClassePorStatus(descricao) {
  const d = (descricao || '').toUpperCase();
  if (d.includes('LIQUIDADO')) return 'pill-green';
  if (d.includes('NÃO AUTORIZADO') || d.includes('NAO AUTORIZADO')) return 'pill-amber';
  if (d.includes('AUTORIZADO')) return 'pill-blue';
  if (d.includes('CANCELADO')) return 'pill-red';
  return 'pill-gray';
}

function baixarBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

let pagModo = 'programados';
const selecaoArquivoTxt = new Set();

function mudarAbaPagamentos(modo) {
  pagModo = modo;
  const paginaPagamentos = document.getElementById('page-pagamentos');
  if (paginaPagamentos) paginaPagamentos.classList.toggle('resgates-view', modo === 'resgates');
  ['programados', 'liquidados', 'arquivo-txt', 'resgates'].forEach((m) => {
    document.getElementById(`pag-tab-${m}`).classList.toggle('active', m === modo);
  });
  const btnExcel = document.getElementById('pag-btn-excel');
  if (btnExcel) {
    btnExcel.style.display = (modo === 'programados' || modo === 'resgates') ? '' : 'none';
    btnExcel.textContent = modo === 'resgates' ? 'Exportar Excel' : 'Baixar Excel';
    btnExcel.classList.toggle('btn-primary', modo === 'resgates');
    btnExcel.classList.toggle('btn-outline', modo !== 'resgates');
  }
  const btnFiltrar = document.getElementById('pag-btn-filtrar');
  if (btnFiltrar) {
    btnFiltrar.classList.toggle('btn-primary', modo === 'resgates');
    btnFiltrar.classList.toggle('btn-outline', modo !== 'resgates');
  }
  const btnLimpar = document.getElementById('pag-btn-limpar');
  if (btnLimpar) btnLimpar.style.display = modo === 'resgates' ? '' : 'none';

  const avisoArquivoTxt = document.getElementById('pag-aviso-arquivo-txt');
  if (avisoArquivoTxt) avisoArquivoTxt.style.display = modo === 'arquivo-txt' ? 'block' : 'none';

  const campoDataExecucao = document.getElementById('pag-resgates-data-execucao');
  if (campoDataExecucao) campoDataExecucao.style.display = modo === 'resgates' ? 'grid' : 'none';
  const adicaoManual = document.getElementById('pag-adicao-manual');
  if (adicaoManual) adicaoManual.style.display = modo === 'resgates' ? 'grid' : 'none';
  const adicaoHeading = document.getElementById('pag-adicao-heading');
  if (adicaoHeading) adicaoHeading.style.display = modo === 'resgates' ? 'flex' : 'none';
  const listagemHeading = document.getElementById('pag-listagem-heading');
  if (listagemHeading) listagemHeading.style.display = modo === 'resgates' ? 'flex' : 'none';

  // Documento contábil não existe em Resgates (nem backend nem
  // frontend) — some o campo inteiro nessa aba.
  const campoDoc = document.getElementById('pag-filtro-doc-wrap');
  if (campoDoc) campoDoc.style.display = modo === 'resgates' ? 'none' : '';

  // Status só faz sentido em Programados e Resgates. Perfil também
  // pode ser usado na base do Arquivo TXT.
  const mostrarStatus = modo === 'programados' || modo === 'resgates';
  const mostrarPerfil = mostrarStatus || modo === 'arquivo-txt';
  const campoStatus = document.getElementById('pag-filtro-status-wrap');
  const campoBanco = document.getElementById('pag-filtro-banco-wrap');
  const campoPerfis = document.getElementById('pag-filtro-perfis-wrap');
  if (campoStatus) campoStatus.style.display = mostrarStatus ? '' : 'none';
  if (campoBanco) campoBanco.style.display = modo === 'resgates' ? '' : 'none';
  if (campoPerfis) campoPerfis.style.display = mostrarPerfil ? '' : 'none';

  carregarTabelaPagamentos();
}

function lerFiltrosPagamentos() {
  const perfis = Array.from(
    document.querySelectorAll('#pag-filtro-perfis input[type="checkbox"]:checked')
  ).map((el) => el.value);

  return {
    dataInicio: obterDataFiltro(document.getElementById('pag-filtro-inicio')?.value),
    dataFim: obterDataFiltro(document.getElementById('pag-filtro-fim')?.value),
    documentoContabil: document.getElementById('pag-filtro-doc')?.value || '',
    status: document.getElementById('pag-filtro-status')?.value || '',
    banco: document.getElementById('pag-filtro-banco')?.value || '',
    perfis,
  };
}

function aplicarFiltrosPagamentos() {
  carregarTabelaPagamentos();
}

function limparFiltrosPagamentos() {
  ['pag-filtro-inicio', 'pag-filtro-fim', 'pag-filtro-doc', 'pag-resgates-data-exec'].forEach((id) => {
    const campo = document.getElementById(id);
    if (campo) campo.value = '';
  });
  const status = document.getElementById('pag-filtro-status');
  if (status) status.value = '';
  const banco = document.getElementById('pag-filtro-banco');
  if (banco) banco.value = '';
  document.querySelectorAll('#pag-filtro-perfis input[type="checkbox"]').forEach((checkbox) => {
    checkbox.checked = false;
  });
  aplicarFiltrosPagamentos();
}

function mostrarAvisoTemporario(id, mensagem, erro = false) {
  const aviso = document.getElementById(id);
  if (!aviso) return;
  clearTimeout(aviso._timerOcultar);
  aviso.textContent = mensagem;
  aviso.classList.toggle('export-status-error', erro);
  aviso.classList.toggle('export-status-success', !erro);
  aviso.style.display = 'block';
  aviso._timerOcultar = setTimeout(() => {
    aviso.style.display = 'none';
  }, 4000);
}

function mostrarAvisoExportacao(mensagem, erro = false) {
  if (pagModo !== 'resgates') return;
  mostrarAvisoTemporario('pag-aviso-excel', mensagem, erro);
}

async function baixarExcelPagamentos() {
  const btn = document.getElementById('pag-btn-excel');
  const filtros = lerFiltrosPagamentos();
  const textoOriginal = btn.textContent;
  const ehResgates = pagModo === 'resgates';
  const params = new URLSearchParams();
  if (filtros.dataInicio) params.set('data_inicio', filtros.dataInicio);
  if (filtros.dataFim) params.set('data_fim', filtros.dataFim);
  // Documento contábil não existe em Resgates — nunca mandar esse
  // parâmetro nessa aba, mesmo que o campo (escondido) tenha um valor
  // de quando o usuário esteve em Programados.
  if (!ehResgates && filtros.documentoContabil) params.set('documento_contabil', filtros.documentoContabil);
  if (filtros.status) params.set('status', filtros.status);
  if (ehResgates && filtros.banco) params.set('banco', filtros.banco);
  if (filtros.perfis && filtros.perfis.length) params.set('perfil', filtros.perfis.join(','));

  if (ehResgates) {
    const dataExecucao = obterDataFiltro(document.getElementById('pag-resgates-data-exec')?.value);
    if (!dataExecucao) {
      mostrarAvisoExportacao('Informe a data do resgate antes de exportar o Excel.', true);
      return;
    }
    params.set('data_execucao', dataExecucao);
  }
  const endpoint = ehResgates ? '/api/resgates/exportar-excel' : '/api/pagamentos/exportar-excel';

  btn.disabled = true;
  btn.textContent = 'Gerando Excel...';
  try {
      const resposta = await fetch(`${endpoint}?${params.toString()}`, pagPreview && ehResgates ? {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ preview: pagPreview }),
      } : undefined);
    if (!resposta.ok) throw new Error(`HTTP ${resposta.status}`);
      const disposition = resposta.headers.get('Content-Disposition') || '';
      const match = disposition.match(/filename="?([^";]+)"?/);
      const nomeArquivo = match ? match[1] : `${ehResgates ? 'resgates' : 'pagamentos_programados'}_${new Date().toISOString().slice(0, 10)}.xlsx`;
    baixarBlob(await resposta.blob(), nomeArquivo);
    if (ehResgates) mostrarAvisoExportacao('Arquivo exportado com sucesso');
  } catch (e) {
    console.error('Erro ao exportar Excel de Pagamentos:', e);
    if (ehResgates) mostrarAvisoExportacao('Não foi possível exportar o arquivo. Tente novamente.', true);
  } finally {
    btn.disabled = false;
    btn.textContent = textoOriginal;
  }
}

function renderTabelaPagamentosPadrao(resultado) {
  const container = document.getElementById('pag-table');
  const linhas = resultado.data || [];
  const perfis = resultado.perfis || [];
  const totais = resultado.totais || {};

  if (!linhas.length && !pagPreview) {
    container.innerHTML = '<div class="state-msg">Nenhum registro encontrado para os filtros selecionados.</div>';
    return;
  }

  const colspanLabel = 5;

  const linhasHtml = linhas.map((l) => `
    <tr>
      <td>${escapeHtml(l.dt_vencimento ?? '')}</td>
      <td>${escapeHtml(l.af ?? '')}</td>
      <td>${escapeHtml(l.nr_doc_contabil ?? '')}</td>
      <td>${escapeHtml(l.contraparte ?? '')}</td>
      <td><span class="pill ${pillClassePorStatus(l.status_descricao)}">${escapeHtml(l.status_descricao ?? '')}</span></td>
      ${perfis.map((p) => `<td class="r">${formatarMoedaOuTraco(l[p])}</td>`).join('')}
      ${pagModo === 'programados' ? `<td class="r">${formatarMoedaOuTraco(l.vl_taxa_adm_retida)}</td>` : ''}
      ${pagModo === 'programados' ? `<td class="r">${formatarMoedaOuTraco(l.vl_iof_retencao_plano)}</td>` : ''}
      <td class="r">${formatarMoeda(l.vl_liquido_total)}</td>
    </tr>
  `).join('');

  const totaisPorPerfil = resultado.totais_por_perfil || {};
  const totalPerfisHtml = perfis.map((p) => `<td class="r tbl-total-value">${formatarMoedaOuTraco(totaisPorPerfil[p])}</td>`).join('');
  const colunaTaxaAdm = pagModo === 'programados';
  const totalTaxaAdmRetida = linhas.reduce(
    (soma, linha) => soma + (Number(linha.vl_taxa_adm_retida) || 0),
    0,
  );

  container.innerHTML = `
    <div class="table-summary">${totais.total_registros ?? linhas.length} registro(s)</div>
    <div class="tbl-wrap">
      <table class="tbl">
        <thead>
          <tr>
            <th>DATA</th>
            <th>AF</th>
            <th>PROCESSO</th>
            <th>CONTRAPARTE</th>
            <th>STATUS</th>
            ${perfis.map((p) => `<th class="r">${escapeHtml(p.toUpperCase())}</th>`).join('')}
            ${colunaTaxaAdm ? '<th class="r">TAXA ADM. RETIDA</th>' : ''}
                ${colunaTaxaAdm ? '<th class="r">IOF (RETENÇÃO PLANO)</th>' : ''}
            <th class="r">VALOR</th>
          </tr>
        </thead>
        <tbody>${linhasHtml}</tbody>
        <tfoot>
          <tr>
            <td class="tbl-total-label" colspan="${colspanLabel}">TOTAL</td>
            ${totalPerfisHtml}
            ${colunaTaxaAdm ? `<td class="r tbl-total-value">${formatarMoeda(totalTaxaAdmRetida)}</td>` : ''}
            ${colunaTaxaAdm ? `<td class="r tbl-total-value">${formatarMoeda(linhas.reduce((soma, linha) => soma + (Number(linha.vl_iof_retencao_plano) || 0), 0))}</td>` : ''}
            <td class="r tbl-total-value">${formatarMoeda(totais.total_liquido)}</td>
          </tr>
        </tfoot>
      </table>
    </div>
  `;
}

function atualizarControleExclusaoPagamento() {
  ['pag-desfazer-exclusao', 'pag-resgates-desfazer-exclusao'].forEach((id) => {
    const botao = document.getElementById(id);
    if (botao) botao.disabled = pagExclusoes.length === 0;
  });
}

function redesenharPreviaPagamentos() {
  if (pagPreview) {
    const totaisPorPerfil = {};
    (pagPreview.perfis || []).forEach((perfil) => {
      totaisPorPerfil[perfil] = pagPreview.data.reduce(
        (soma, linha) => soma + (Number(linha[perfil]) || 0),
        0,
      );
    });
    pagPreview.totais = {
      ...(pagPreview.totais || {}),
      total_registros: pagPreview.data.length,
      total_liquido: pagPreview.data.reduce((soma, linha) => soma + (Number(linha.vl_liquido_total) || 0), 0),
    };
    pagPreview.totais_por_perfil = totaisPorPerfil;
    if (pagModo === 'resgates') renderTabelaResgates(pagPreview);
    else renderTabelaPagamentosPadrao(pagPreview);
  }
  atualizarControleExclusaoPagamento();
}

function renderBancoResgate(valor) {
  const banco = String(valor || '').trim();
  if (!banco) return '<span class="bank-tag bank-tag-empty">—</span>';
  const bancoFormatado = banco.toUpperCase();
  const classe = bancoFormatado.includes('BTG') ? 'bank-tag-btg' : 'bank-tag-default';
  return `<span class="bank-tag ${classe}">${escapeHtml(bancoFormatado)}</span>`;
}

function adicionarLinhaPagamento() {
  if (!pagPreview) return;
  const prefixo = 'pag-adicao-';
  const perfil = document.getElementById(`${prefixo}perfil`)?.value;
  const banco = document.getElementById(`${prefixo}banco`)?.value || 'Banco do Brasil';
  const valor = parsearValorMoeda(document.getElementById(`${prefixo}valor`)?.value);
  const descricao = document.getElementById(`${prefixo}descricao`)?.value.trim();
  const dataTexto = document.getElementById(`${prefixo}data`)?.value;
  const data = dataTexto ? obterDataFiltro(dataTexto) : '';
  if (!perfil || valor <= 0 || !descricao || !data) {
    alert('Informe data, perfil, valor e descrição.');
    return;
  }
  const valorResgate = -valor;
  const linha = {
    _preview_id: `manual-${++pagIdManual}`,
    dt_vencimento: data ? data.split('-').reverse().join('/') : '',
    status_descricao: 'ADICIONADO',
    LEGENDA: descricao,
    BANCO: banco.toUpperCase(),
    vl_taxa_adm_retida: 0,
    vl_iof_retencao_plano: 0,
    vl_liquido_total: valorResgate,
  };
  pagPreview.perfis = Array.from(new Set([...(pagPreview.perfis || []), perfil]));
  pagPreview.data.push({ ...linha, [perfil]: valorResgate });
  document.getElementById(`${prefixo}valor`).value = '';
  document.getElementById(`${prefixo}descricao`).value = '';
  document.getElementById(`${prefixo}banco`).value = 'Banco do Brasil';
  redesenharPreviaPagamentos();
}

function excluirLinhaPagamento(id) {
  if (!pagPreview || !id) return;
  const indice = pagPreview.data.findIndex((linha) => linha._preview_id === id);
  if (indice < 0) return;
  pagExclusoes.push(pagPreview.data.splice(indice, 1)[0]);
  redesenharPreviaPagamentos();
}

function renderDetalheResgate(linha) {
  const valorOuTraco = (valor) => valor ? escapeHtml(valor) : '—';
  const manual = String(linha.status_descricao || '').toUpperCase() === 'ADICIONADO';
  if (manual) {
    return `
      <div><span>ORIGEM</span><strong>LANÇAMENTO MANUAL</strong></div>
      <div><span>LEGENDA</span><strong>${valorOuTraco(linha.LEGENDA ?? linha.legenda)}</strong></div>
      <div><span>BANCO</span><strong>${valorOuTraco(linha.BANCO ?? linha.banco)}</strong></div>
    `;
  }
  return `
    <div><span>AF</span><strong>${valorOuTraco(linha.af)}</strong></div>
    <div><span>ÁREA</span><strong>${valorOuTraco(linha.id_area)}</strong></div>
    <div><span>CONTRAPARTE</span><strong>${valorOuTraco(linha.contraparte)}</strong></div>
    <div><span>NATUREZA</span><strong>${valorOuTraco(linha.natureza)}</strong></div>
    <div><span>PROCESSO / DOCUMENTO</span><strong>${valorOuTraco(linha.nr_doc_contabil)}</strong></div>
    <div><span>COMPETÊNCIA</span><strong>${valorOuTraco(linha.dt_competencia)}</strong></div>
    <div><span>DATA DO DOCUMENTO</span><strong>${valorOuTraco(linha.dt_documento)}</strong></div>
    <div><span>DATA DE CADASTRO</span><strong>${valorOuTraco(linha.dt_cadastro)}</strong></div>
    <div><span>DATA DA VALIDAÇÃO</span><strong>${valorOuTraco(linha.dt_validacao)}</strong></div>
    <div><span>DATA DE CANCELAMENTO</span><strong>${valorOuTraco(linha.dt_cancelamento)}</strong></div>
    <div><span>USUÁRIO VALIDADOR</span><strong>${valorOuTraco(linha.id_usuario_valid)}</strong></div>
    <div><span>ASSINANTE 1</span><strong>${valorOuTraco(linha.assinante_1)}</strong></div>
    <div><span>ASSINANTE 2</span><strong>${valorOuTraco(linha.assinante_2)}</strong></div>
    <div><span>ASSINANTE 3</span><strong>${valorOuTraco(linha.assinante_3)}</strong></div>
    <div><span>VALIDAÇÃO 2</span><strong>${valorOuTraco(linha.dt_validacao_2)}</strong></div>
    <div><span>VALIDAÇÃO 3</span><strong>${valorOuTraco(linha.dt_validacao_3)}</strong></div>
    <div><span>ORIGEM</span><strong>${valorOuTraco(linha.ic_origem)}</strong></div>
    <div><span>MANUAL</span><strong>${valorOuTraco(linha.ic_manual)}</strong></div>
  `;
}

function alternarDetalhesResgate(previewId) {
  const detalhe = document.getElementById(`resgate-detalhe-${previewId}`);
  if (detalhe) detalhe.style.display = detalhe.style.display === 'none' ? 'table-row' : 'none';
}

function desfazerExclusaoPagamento() {
  if (!pagPreview || !pagExclusoes.length) return;
  pagPreview.data.push(pagExclusoes.pop());
  redesenharPreviaPagamentos();
}

function renderTabelaResgates(resultado) {
  const container = document.getElementById('pag-table');
  const linhas = resultado.data || [];
  const perfis = resultado.perfis || [];
  const totais = resultado.totais || {};

  if (!linhas.length) {
    container.innerHTML = '<div class="state-msg">Nenhum resgate encontrado para os filtros selecionados.</div>';
    return;
  }

  const linhasHtml = linhas.map((l, indice) => {
    const previewId = l._preview_id || `original-${indice}`;
    return `
      <tr>
        <td>${escapeHtml(l.dt_vencimento ?? '')}</td>
        <td class="resgates-legenda" title="${escapeHtml(l.LEGENDA ?? l.legenda ?? '')}">${escapeHtml(l.LEGENDA ?? l.legenda ?? '')}</td>
        <td>${renderBancoResgate(l.BANCO ?? l.banco)}</td>
        ${perfis.map((p) => `<td class="r ${Number(l[p]) < 0 ? 'tbl-negative-red' : ''}">${formatarMoedaOuTraco(l[p])}</td>`).join('')}
        <td>
          <button class="btn btn-outline" type="button" onclick="alternarDetalhesResgate('${escapeHtml(previewId)}')">Detalhes</button>
          <button class="btn btn-outline" type="button" onclick="excluirLinhaPagamento('${escapeHtml(previewId)}')">Excluir</button>
        </td>
      </tr>
      <tr id="resgate-detalhe-${escapeHtml(previewId)}" class="resgate-detalhe" style="display:none">
        <td colspan="${perfis.length + 4}">
          <div class="resgate-detalhes-grade">
            ${renderDetalheResgate(l)}
          </div>
        </td>
      </tr>
    `;
  }).join('');

  const totaisPorPerfil = resultado.totais_por_perfil || {};
  const totalPerfisHtml = perfis.map((p) => `<td class="r tbl-total-value ${Number(totaisPorPerfil[p]) < 0 ? 'tbl-negative-red' : ''}">${formatarMoedaOuTraco(totaisPorPerfil[p])}</td>`).join('');

  container.innerHTML = `
    <div class="table-summary">${totais.total_registros ?? linhas.length} linha(s)</div>
    <div class="tbl-wrap">
      <table class="tbl">
        <thead>
          <tr>
            <th>DATA <span class="sort-indicator" aria-hidden="true">&#8597;</span></th>
            <th class="resgates-legenda">LEGENDA <span class="sort-indicator" aria-hidden="true">&#8597;</span></th>
            <th>BANCO <span class="sort-indicator" aria-hidden="true">&#8597;</span></th>
            ${perfis.map((p) => `<th class="r">${escapeHtml(p.toUpperCase())} <span class="sort-indicator" aria-hidden="true">&#8597;</span></th>`).join('')}
            <th>AÇÕES</th>
          </tr>
        </thead>
        <tbody>${linhasHtml}</tbody>
        <tfoot>
          <tr>
            <td class="tbl-total-label">TOTAL</td>
            <td></td>
            <td></td>
            ${totalPerfisHtml}
            <td></td>
          </tr>
        </tfoot>
      </table>
    </div>
  `;
}

function renderTabelaArquivoTxt(resultado) {
  const container = document.getElementById('pag-table');
  const linhas = resultado.data || [];
  const totais = resultado.totais || {};
  const totalLiquido = totais.total_liquido ?? linhas.reduce((soma, linha) => soma + (Number(linha.vl_liquido) || 0), 0);

  selecaoArquivoTxt.clear();
  atualizarBarraSelecao();

  if (!linhas.length) {
    container.innerHTML = '<div class="state-msg">Nenhum pagamento pendente encontrado para os filtros selecionados.</div>';
    return;
  }

  const linhasHtml = linhas.map((l) => {
    const id = `${l.id_area}-${l.af}`;
    return `
      <tr>
        <td class="chk">
          <input type="checkbox" class="row-select" data-id="${escapeHtml(id)}"
                 onchange="alternarSelecaoArquivoTxt('${escapeHtml(id)}', this.checked)">
        </td>
        <td>${escapeHtml(l.dt_vencimento ?? '')}</td>
        <td>${escapeHtml(l.af ?? '')}</td>
        <td>${escapeHtml(l.nr_doc_contabil ?? '')}</td>
        <td>${escapeHtml(l.contraparte ?? '')}</td>
        <td>${escapeHtml(l.nm_doc_contabil ?? l.nr_doc_contabil ?? '')}</td>
        <td>${escapeHtml(l.banco ?? '—')}</td>
        <td>${escapeHtml(l.agencia ?? '—')}</td>
        <td>${escapeHtml(l.conta ?? '—')}</td>
        <td>${escapeHtml(l.codigo_barras ?? '—')}</td>
        <td>${escapeHtml(l.cnpj_cpf ?? '—')}</td>
        <td class="r">${formatarMoeda(l.vl_liquido)}</td>
      </tr>
    `;
  }).join('');

  container.innerHTML = `
    <div class="table-summary">${linhas.length} registro(s)</div>
    <div class="tbl-wrap">
      <table class="tbl">
        <thead>
          <tr>
            <th class="chk"><input type="checkbox" id="pag-select-all" onchange="alternarSelecaoTodos(this.checked)"></th>
            <th>DATA</th>
            <th>AF</th>
            <th>NÚMERO</th>
            <th>CONTRAPARTE</th>
            <th>DOCUMENTO CONTABIL</th>
            <th>BANCO</th>
            <th>AGÊNCIA</th>
            <th>CONTA</th>
            <th>CÓDIGO DE BARRAS</th>
            <th>CNPJ/CPF</th>
            <th class="r">VALOR</th>
          </tr>
        </thead>
        <tbody>${linhasHtml}</tbody>
        <tfoot>
          <tr>
            <td class="tbl-total-label" colspan="11">TOTAL</td>
            <td class="r tbl-total-value">${formatarMoeda(totalLiquido)}</td>
          </tr>
        </tfoot>
      </table>
    </div>
  `;
}

function alternarSelecaoArquivoTxt(id, marcado) {
  if (marcado) selecaoArquivoTxt.add(id); else selecaoArquivoTxt.delete(id);
  atualizarBarraSelecao();
}

function alternarSelecaoTodos(marcado) {
  document.querySelectorAll('#pag-table .row-select').forEach((chk) => {
    chk.checked = marcado;
    if (marcado) selecaoArquivoTxt.add(chk.dataset.id); else selecaoArquivoTxt.delete(chk.dataset.id);
  });
  atualizarBarraSelecao();
}

function atualizarBarraSelecao() {
  const barra = document.getElementById('pag-selection-bar');
  if (!barra) return;
  if (selecaoArquivoTxt.size === 0) {
    barra.style.display = 'none';
    return;
  }
  barra.style.display = 'flex';
  document.getElementById('pag-selection-count').textContent = `${selecaoArquivoTxt.size} selecionado(s)`;
}

async function gerarCnab() {
  if (selecaoArquivoTxt.size === 0) return;

  const btn = document.getElementById('pag-btn-gerar-cnab');
  const dataPagamento = document.getElementById('pag-data-pagamento')?.value || '';
  const dataPagamentoBr = dataPagamento ? dataPagamento.split('-').reverse().join('/') : '';

  const textoOriginal = btn.textContent;
  btn.disabled = true;
  btn.textContent = 'Gerando...';

  try {
    const { blob, filename } = await Api.gerarCnab(Array.from(selecaoArquivoTxt), dataPagamentoBr);
    baixarBlob(blob, filename);
  } catch (e) {
    alert(`Não foi possível gerar o CNAB: ${e.message}`);
    console.error('Erro ao gerar CNAB:', e);
  } finally {
    btn.disabled = false;
    btn.textContent = textoOriginal;
  }
}

async function carregarTabelaPagamentos() {
  const container = document.getElementById('pag-table');
  container.innerHTML = '<div class="state-msg">Carregando...</div>';

  const barra = document.getElementById('pag-selection-bar');
  if (barra) barra.style.display = 'none';
  pagPreview = null;
  pagExclusoes = [];
  atualizarControleExclusaoPagamento();

  try {
    const filtros = lerFiltrosPagamentos();
    let resultado;
    if (pagModo === 'programados') {
      resultado = await Api.getPagamentosProgramados(filtros);
    } else if (pagModo === 'liquidados') {
      resultado = await Api.getPagamentosLiquidados(filtros);
    } else if (pagModo === 'resgates') {
      resultado = await Api.getResgates(filtros);
    } else {
      resultado = await Api.getPagamentosArquivoTxt(filtros);
    }

    if (pagModo === 'programados' || pagModo === 'resgates') {
      pagPreview = { ...resultado, data: (resultado.data || []).map((linha, indice) => ({
        ...linha,
        _preview_id: `original-${indice}`,
      })) };
    }

    if (pagModo === 'arquivo-txt') {
      renderTabelaArquivoTxt(resultado);
    } else if (pagModo === 'resgates') {
      renderTabelaResgates(pagPreview);
    } else {
      renderTabelaPagamentosPadrao(resultado);
    }
  } catch (e) {
    container.innerHTML = '<div class="state-msg">Não foi possível carregar os dados.</div>';
    console.error('Erro ao carregar Pagamentos:', e);
  }
}

function carregarPaginaPagamentos() {
  carregarTabelaPagamentos();
}

let fundosAplicacaoDisponiveis = [];
const selecaoAplicacoes = new Set(); // dt_vencimento selecionadas
let aplicacoesRequisicaoAtual = 0;
let aplPreview = null;
let aplAdicoes = [];

function lerFiltrosAplicacoes() {
  return {
    dataInicio: obterDataFiltro(document.getElementById('apl-filtro-inicio')?.value),
    dataFim: obterDataFiltro(document.getElementById('apl-filtro-fim')?.value),
  };
}

function aplicarFiltrosAplicacoes() {
  carregarTabelaAplicacoes();
}

async function baixarExcelAplicacoes() {
  const btn = document.getElementById('apl-btn-excel');
  const aviso = document.getElementById('apl-aviso-excel');
  const filtros = lerFiltrosAplicacoes();
  const textoOriginal = btn.textContent;

  btn.disabled = true;
  btn.textContent = 'Gerando Excel...';
  if (aviso) aviso.style.display = 'none';

  try {
    const params = new URLSearchParams();
    if (filtros.dataInicio) params.set('data_inicio', filtros.dataInicio);
    if (filtros.dataFim) params.set('data_fim', filtros.dataFim);
    const dataExecucao = document.getElementById('apl-data-exec')?.value;
    if (dataExecucao) params.set('data_execucao', dataExecucao);

    const resposta = await fetch(`/api/aplicacoes/exportar-excel?${params.toString()}`, aplPreview ? {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ preview: aplPreview }),
    } : undefined);
    if (!resposta.ok) throw new Error(`HTTP ${resposta.status}`);

    const disposition = resposta.headers.get('Content-Disposition') || '';
    const match = disposition.match(/filename="?([^";]+)"?/);
    const nomeArquivo = match ? match[1] : `aplicacoes_${new Date().toISOString().slice(0, 10)}.xlsx`;

    baixarBlob(await resposta.blob(), nomeArquivo);

    if (aviso) {
      mostrarAvisoTemporario('apl-aviso-excel', 'Arquivo exportado com sucesso');
    }
  } catch (e) {
    console.error('Erro ao exportar Excel de Aplicações:', e);
    btn.textContent = textoOriginal;
    if (aviso) {
      mostrarAvisoTemporario('apl-aviso-excel', 'Não foi possível exportar o arquivo. Tente novamente.', true);
    }
  } finally {
    setTimeout(() => {
      btn.disabled = false;
      btn.textContent = textoOriginal;
    }, 2000);
  }
}

function celulaAplicacao(linha, perfil) {
  const valor = Number(linha[perfil]) || 0;
  if (valor === 0) {
    return '<td class="r apl-celula-vazia">—</td>';
  }
  return `<td class="r">${formatarMoeda(valor)}</td>`;
}

function renderTabelaAplicacoes(resultado) {
  const container = document.getElementById('apl-table');
  const linhas = aplPreview?.data || resultado.data || [];
  const perfis = aplPreview?.perfis || resultado.perfis || [];
  const totaisPorPerfil = aplPreview?.totais_por_perfil || resultado.totais_por_perfil || {};
  fundosAplicacaoDisponiveis = resultado.fundos || [];

  selecaoAplicacoes.clear();
  atualizarBarraSelecaoAplicacoes();

  const avisoFundos = document.getElementById('apl-aviso-sem-fundos');
  if (avisoFundos) {
    avisoFundos.style.display = fundosAplicacaoDisponiveis.length === 0 ? 'block' : 'none';
  }

  if (!linhas.length || !perfis.length) {
    container.innerHTML = '<div class="state-msg">Nenhuma aplicação encontrada para os filtros selecionados.</div>';
    return;
  }

  const linhasHtml = linhas.map((linha) => {
    const totalLinha = linha.vl_total ?? perfis.reduce((soma, p) => soma + (Number(linha[p]) || 0), 0);
    return `
    <tr>
      <td class="chk">
        <input type="checkbox" class="row-select-apl" data-dt="${escapeHtml(linha.dt_vencimento)}"
               onchange="alternarSelecaoAplicacao('${escapeHtml(linha.dt_vencimento)}', this.checked)">
      </td>
      <td>${escapeHtml(linha.dt_vencimento ?? '')}</td>
      ${perfis.map((p) => celulaAplicacao(linha, p)).join('')}
      <td class="r apl-coluna-total">${formatarMoeda(totalLinha)}</td>
    </tr>
  `;
  }).join('');

  const totalHtml = perfis.map((p) => `<td class="r tbl-total-value">${formatarMoedaOuTraco(totaisPorPerfil[p])}</td>`).join('');
  const totalGeral = Object.values(totaisPorPerfil).reduce((soma, v) => soma + (Number(v) || 0), 0);

  container.innerHTML = `
    <div class="table-summary">${linhas.length} data(s) — marque a data para incluir todos os perfis com valor no CNAB</div>
    <div class="tbl-wrap">
      <table class="tbl">
        <thead>
          <tr>
            <th class="chk"><input type="checkbox" id="apl-select-all" onchange="alternarSelecaoTodasAplicacoes(this.checked)"></th>
            <th>DATA</th>
            ${perfis.map((p) => `<th class="r">${escapeHtml(p.toUpperCase())}</th>`).join('')}
            <th class="r">TOTAL</th>
          </tr>
        </thead>
        <tbody>${linhasHtml}</tbody>
        <tfoot>
          <tr>
            <td class="tbl-total-label" colspan="2">TOTAL</td>
            ${totalHtml}
            <td class="r tbl-total-value">${formatarMoeda(totalGeral)}</td>
          </tr>
        </tfoot>
      </table>
    </div>
  `;
}

function alternarSelecaoAplicacao(dtVencimento, marcado) {
  if (marcado) {
    selecaoAplicacoes.add(dtVencimento);
  } else {
    selecaoAplicacoes.delete(dtVencimento);
  }
  atualizarBarraSelecaoAplicacoes();
}

function alternarSelecaoTodasAplicacoes(marcado) {
  if (typeof marcado !== 'boolean') {
    const linhas = document.querySelectorAll('#apl-table .row-select-apl');
    const marcadas = document.querySelectorAll('#apl-table .row-select-apl:checked');
    marcado = linhas.length > 0 && linhas.length !== marcadas.length;
  }
  document.querySelectorAll('#apl-table .row-select-apl').forEach((checkbox) => {
    checkbox.checked = marcado;
    if (marcado) selecaoAplicacoes.add(checkbox.dataset.dt);
    else selecaoAplicacoes.delete(checkbox.dataset.dt);
  });
  atualizarBarraSelecaoAplicacoes();
}

function atualizarBarraSelecaoAplicacoes() {
  const btn = document.getElementById('apl-btn-gerar-cnab');
  const contagem = document.getElementById('apl-selection-count');
  const n = selecaoAplicacoes.size;

  if (contagem) contagem.textContent = `${n} selecionado(s)`;
  if (btn) {
    btn.disabled = n === 0;
  }
  const todas = document.querySelectorAll('#apl-table .row-select-apl');
  const marcadas = document.querySelectorAll('#apl-table .row-select-apl:checked');
  const master = document.getElementById('apl-select-all');
  if (master) master.checked = todas.length > 0 && todas.length === marcadas.length;
  const botaoTodos = document.getElementById('apl-btn-selecionar-todos');
  if (botaoTodos) botaoTodos.textContent = todas.length > 0 && todas.length === marcadas.length ? 'Desmarcar tudo' : 'Selecionar tudo';
}

async function gerarCnabAplicacoes() {
  if (selecaoAplicacoes.size === 0) return;

  const btn = document.getElementById('apl-btn-gerar-cnab');
  const dataPagamento = document.getElementById('apl-data-pagamento')?.value || '';
  const dataPagamentoBr = dataPagamento ? dataPagamento.split('-').reverse().join('/') : '';

  const selecoes = Array.from(selecaoAplicacoes).map((dt) => ({ dt_vencimento: dt }));
  const textoOriginal = btn.textContent;
  btn.disabled = true;
  btn.textContent = 'Gerando...';

  try {
    const { blob, filename } = await Api.gerarCnabAplicacoes(selecoes, dataPagamentoBr);
    baixarBlob(blob, filename);
  } catch (e) {
    alert(`Não foi possível gerar o CNAB: ${e.message}`);
    console.error('Erro ao gerar CNAB de aplicações:', e);
  } finally {
    atualizarBarraSelecaoAplicacoes();
  }
}

async function carregarTabelaAplicacoes() {
  const container = document.getElementById('apl-table');
  const numeroRequisicao = ++aplicacoesRequisicaoAtual;
  container.innerHTML = '<div class="state-msg">Carregando...</div>';
  atualizarBarraSelecaoAplicacoes();
  aplPreview = null;
  aplAdicoes = [];
  const desfazer = document.getElementById('apl-desfazer-adicao');
  if (desfazer) desfazer.disabled = true;

  try {
    const filtros = lerFiltrosAplicacoes();
    const resultado = await Api.getAplicacoes(filtros);
    if (numeroRequisicao !== aplicacoesRequisicaoAtual) return;
    aplPreview = {
      ...resultado,
      data: (resultado.data || []).map((linha) => ({ ...linha })),
    };
    if (resultado.perfis?.length) {
      aplPreview.totais_por_perfil = { ...(resultado.totais_por_perfil || {}) };
    }
    renderTabelaAplicacoes(resultado);
  } catch (e) {
    if (numeroRequisicao !== aplicacoesRequisicaoAtual) return;
    container.innerHTML = '<div class="state-msg">Não foi possível carregar os dados.</div>';
    console.error('Erro ao carregar Aplicações:', e);
  }
}

function carregarPaginaAplicacoes() {
  carregarTabelaAplicacoes();
}

function adicionarValorAplicacao() {
  if (!aplPreview) return;
  const dataTexto = document.getElementById('apl-adicao-data')?.value;
  const data = dataTexto ? obterDataFiltro(dataTexto) : '';
  const perfil = document.getElementById('apl-adicao-perfil')?.value || '';
  const valor = parsearValorMoeda(document.getElementById('apl-adicao-valor')?.value);
  if (!data || !perfil || valor <= 0) {
    alert('Informe data, perfil e valor da aplicação.');
    return;
  }

  const dtVencimento = data.split('-').reverse().join('/');
  let linha = aplPreview.data.find((item) => item.dt_vencimento === dtVencimento);
  if (!linha) {
    linha = { dt_vencimento: dtVencimento, vl_total: 0 };
    aplPreview.data.push(linha);
  }
  linha[perfil] = (Number(linha[perfil]) || 0) + valor;
  linha.vl_total = (Number(linha.vl_total) || 0) + valor;
  if (!aplPreview.perfis.includes(perfil)) aplPreview.perfis.push(perfil);
  const ordemAplicacoes = [
    'PGA', 'RESERVA', 'FCBE', 'HORIZONTE 40', 'HORIZONTE 50',
    'PROTEGIDO', 'HORIZONTE 40 PASSIVO', 'HORIZONTE 50 PASSIVO',
  ];
  aplPreview.perfis.sort((a, b) => ordemAplicacoes.indexOf(a) - ordemAplicacoes.indexOf(b));
  aplPreview.totais_por_perfil = aplPreview.totais_por_perfil || {};
  aplPreview.totais_por_perfil[perfil] =
    (Number(aplPreview.totais_por_perfil[perfil]) || 0) + valor;

  aplPreview.data.sort((a, b) =>
    datetimeAplicacao(a.dt_vencimento) - datetimeAplicacao(b.dt_vencimento)
  );
  aplAdicoes.push({ dtVencimento, perfil, valor });
  document.getElementById('apl-adicao-valor').value = '';
  const desfazer = document.getElementById('apl-desfazer-adicao');
  if (desfazer) desfazer.disabled = false;
  renderTabelaAplicacoes(aplPreview);
}

function datetimeAplicacao(valor) {
  const partes = String(valor || '').split('/');
  if (partes.length !== 3) return 0;
  return new Date(Number(partes[2]), Number(partes[1]) - 1, Number(partes[0])).getTime();
}

function desfazerAdicaoAplicacao() {
  if (!aplPreview || !aplAdicoes.length) return;
  const adicao = aplAdicoes.pop();
  const linha = aplPreview.data.find((item) => item.dt_vencimento === adicao.dtVencimento);
  if (linha) {
    linha[adicao.perfil] = (Number(linha[adicao.perfil]) || 0) - adicao.valor;
    linha.vl_total = (Number(linha.vl_total) || 0) - adicao.valor;
    if (Math.abs(Number(linha[adicao.perfil]) || 0) < 0.0001) delete linha[adicao.perfil];
    if (Object.keys(linha).every((chave) =>
      chave === 'dt_vencimento' || chave === 'vl_total' || Number(linha[chave]) === 0
    )) {
      aplPreview.data.splice(aplPreview.data.indexOf(linha), 1);
    }
  }
  aplPreview.totais_por_perfil[adicao.perfil] =
    (Number(aplPreview.totais_por_perfil[adicao.perfil]) || 0) - adicao.valor;
  const desfazer = document.getElementById('apl-desfazer-adicao');
  if (desfazer) desfazer.disabled = aplAdicoes.length === 0;
  renderTabelaAplicacoes(aplPreview);
}

let recModo = 'boletos';

function mudarAbaRecebimentos(modo) {
  recModo = modo;
  ['boletos', 'depositos'].forEach((m) => {
    document.getElementById(`rec-tab-${m}`).classList.toggle('active', m === modo);
  });

  const somenteBoletos = modo === 'boletos';
  const elTipo = document.getElementById('rec-filtro-tipo-wrap');
  const elPerfis = document.getElementById('rec-filtro-perfis-wrap');
  if (elTipo) elTipo.style.display = somenteBoletos ? '' : 'none';
  if (elPerfis) elPerfis.style.display = somenteBoletos ? '' : 'none';
  if (!somenteBoletos) {
    document.getElementById('rec-resumo-pga-plano').style.display = 'none';
    document.getElementById('rec-graficos').style.display = 'none';
  }

  carregarTabelaRecebimentos();
}

function lerFiltrosRecebimentos() {
  const perfis = Array.from(
    document.querySelectorAll('#rec-filtro-perfis input[type="checkbox"]:checked')
  ).map((el) => el.value);

  return {
    dataInicio: obterDataFiltro(document.getElementById('rec-filtro-inicio')?.value),
    dataFim: obterDataFiltro(document.getElementById('rec-filtro-fim')?.value),
    tipoRecebimento: document.getElementById('rec-filtro-tipo')?.value || '',
    perfis,
  };
}

function aplicarFiltrosRecebimentos() {
  carregarTabelaRecebimentos();
}

function renderResumoPgaPlano(totais) {
  const el = document.getElementById('rec-resumo-pga-plano');
  if (!el) return;
  el.style.display = 'flex';
  el.innerHTML = `
    <div class="summary-chip"><span class="summary-chip-label">Geral</span><span class="summary-chip-value">${formatarMoeda(totais.geral)}</span></div>
    <div class="summary-chip"><span class="summary-chip-label">PGA</span><span class="summary-chip-value">${formatarMoeda(totais.pga)}</span></div>
    <div class="summary-chip"><span class="summary-chip-label">Plano</span><span class="summary-chip-value">${formatarMoeda(totais.plano)}</span></div>
  `;
}

function renderMiniBarras(containerId, itens, chaveLabel) {
  const el = document.getElementById(containerId);
  if (!el) return;
  if (!itens.length) {
    el.innerHTML = '<div class="state-msg">Sem dados.</div>';
    return;
  }
  const maxValor = Math.max(...itens.map((i) => i.valor), 0.01);
  el.innerHTML = itens.map((i) => `
    <div class="mini-bar-row">
      <span class="mini-bar-label">${escapeHtml(i[chaveLabel])}</span>
      <div class="mini-bar-track">
        <div class="mini-bar-fill" style="width:${Math.max(2, (i.valor / maxValor) * 100)}%"></div>
      </div>
      <span class="mini-bar-value">${formatarMoeda(i.valor)}</span>
    </div>
  `).join('');
}

function renderTabelaBoletosIdentificados(resultado) {
  const container = document.getElementById('rec-table');
  const linhas = resultado.data || [];
  const totais = resultado.totais || {};

  renderResumoPgaPlano(totais);
  document.getElementById('rec-graficos').style.display = 'flex';
  renderMiniBarras('rec-grafico-tipo', resultado.por_tipo || [], 'tipo');
  renderMiniBarras('rec-grafico-perfil', resultado.por_perfil || [], 'perfil');

  if (!linhas.length) {
    container.innerHTML = '<div class="state-msg">Nenhum registro encontrado para os filtros selecionados.</div>';
    return;
  }

  const linhasHtml = linhas.map((l) => `
    <tr>
      <td>${escapeHtml(l.dt_liquidacao ?? '')}</td>
      <td>${escapeHtml(l.sg_pessoa ?? '')}</td>
      <td>${escapeHtml(l.ic_origem ?? '')}</td>
      <td>${escapeHtml(l.nm_documento ?? '')}</td>
      <td>${escapeHtml(l.tipo_recebimento ?? '')}</td>
      <td>${escapeHtml(l.natureza_grupo ?? '')}</td>
      <td>${escapeHtml(l.perfil ?? '')}</td>
      <td class="r">${formatarMoeda(l.vl_liquido)}</td>
    </tr>
  `).join('');

  container.innerHTML = `
    <div class="table-summary">${totais.total_registros ?? linhas.length} registro(s)</div>
    <div class="tbl-wrap">
      <table class="tbl">
        <thead>
          <tr>
            <th>DATA LIQUIDAÇÃO</th>
            <th>PESSOA</th>
            <th>ORIGEM</th>
            <th>DOCUMENTO</th>
            <th>TIPO</th>
            <th>GRUPO NATUREZA</th>
            <th>PERFIL</th>
            <th class="r">VALOR</th>
          </tr>
        </thead>
        <tbody>${linhasHtml}</tbody>
        <tfoot>
          <tr>
            <td class="tbl-total-label" colspan="7">TOTAL</td>
            <td class="r tbl-total-value">${formatarMoeda(totais.geral ?? totais.vl_liquido)}</td>
          </tr>
        </tfoot>
      </table>
    </div>
  `;
}

function renderTabelaDepositosAClassificar(resultado) {
  const container = document.getElementById('rec-table');
  const linhas = resultado.data || [];
  const totais = resultado.totais || {};

  if (!linhas.length) {
    container.innerHTML = '<div class="state-msg">Nenhum depósito a classificar encontrado para os filtros selecionados.</div>';
    return;
  }

  const linhasHtml = linhas.map((l) => `
    <tr>
      <td>${escapeHtml(l.dt_liquidacao ?? '')}</td>
      <td>${escapeHtml(l.natureza ?? '')}</td>
      <td class="r">${formatarMoeda(l.vl_liquido)}</td>
    </tr>
  `).join('');

  container.innerHTML = `
    <div class="table-summary">${totais.total_registros ?? linhas.length} registro(s)</div>
    <div class="tbl-wrap">
      <table class="tbl">
        <thead>
          <tr>
            <th>DATA LIQUIDAÇÃO</th>
            <th>NATUREZA</th>
            <th class="r">VALOR</th>
          </tr>
        </thead>
        <tbody>${linhasHtml}</tbody>
        <tfoot>
          <tr>
            <td class="tbl-total-label" colspan="2">TOTAL</td>
            <td class="r tbl-total-value">${formatarMoeda(totais.vl_liquido)}</td>
          </tr>
        </tfoot>
      </table>
    </div>
  `;
}

async function carregarTabelaRecebimentos() {
  const container = document.getElementById('rec-table');
  const avisoDatas = document.getElementById('rec-aviso-datas');
  const filtros = lerFiltrosRecebimentos();

  if (recModo === 'boletos' && (!filtros.dataInicio || !filtros.dataFim)) {
    if (avisoDatas) avisoDatas.style.display = 'block';
    document.getElementById('rec-resumo-pga-plano').style.display = 'none';
    document.getElementById('rec-graficos').style.display = 'none';
    container.innerHTML = '<div class="state-msg">Selecione data início e data fim para carregar.</div>';
    return;
  }
  if (avisoDatas) avisoDatas.style.display = 'none';

  container.innerHTML = '<div class="state-msg">Carregando...</div>';

  try {
    if (recModo === 'boletos') {
      const resultado = await Api.getBoletosIdentificados(filtros);
      renderTabelaBoletosIdentificados(resultado);
    } else {
      document.getElementById('rec-resumo-pga-plano').style.display = 'none';
      document.getElementById('rec-graficos').style.display = 'none';
      const resultado = await Api.getDepositosAClassificar(filtros);
      renderTabelaDepositosAClassificar(resultado);
    }
  } catch (e) {
    container.innerHTML = '<div class="state-msg">Não foi possível carregar os dados.</div>';
    console.error('Erro ao carregar Recebimentos:', e);
  }
}

function carregarPaginaRecebimentos() {
  const campoInicio = document.getElementById('rec-filtro-inicio');
  const campoFim = document.getElementById('rec-filtro-fim');
  if (campoInicio && !campoInicio.value) {
    const hoje = new Date();
    const inicioMes = new Date(hoje.getFullYear(), hoje.getMonth(), 1);
    campoInicio.value = formatarDataFiltro(`${inicioMes.getFullYear()}-${String(inicioMes.getMonth() + 1).padStart(2, '0')}-${String(inicioMes.getDate()).padStart(2, '0')}`);
  }
  if (campoFim && !campoFim.value) {
    const hoje = new Date();
    campoFim.value = formatarDataFiltro(`${hoje.getFullYear()}-${String(hoje.getMonth() + 1).padStart(2, '0')}-${String(hoje.getDate()).padStart(2, '0')}`);
  }
  carregarTabelaRecebimentos();
}
