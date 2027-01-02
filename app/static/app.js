const $ = id => document.getElementById(id);
let state;
let chapter = 'valoracion';
let section = 'portfolio';
const sections = {
  portfolio: 'Portafolio', research: 'Revisión de acciones',
  optimization: 'Optimización futura', repository: 'Repositorio', governance: 'Versiones'
};
let savedRequests = [];
try { savedRequests = JSON.parse(sessionStorage.getItem('pending-requests') || '[]'); } catch (error) {}
const pending = new Map(savedRequests);
function rememberPending() {
  try { sessionStorage.setItem('pending-requests', JSON.stringify([...pending])); } catch (error) {}
}
const money = value => value == null || value === '' ? '—' :
  Number(value).toLocaleString('en-US', {style: 'currency', currency: 'USD', currencyDisplay: 'narrowSymbol', minimumFractionDigits: 2, maximumFractionDigits: 2});
const quantityText = value => value == null || value === '' ? '—' :
  Number(value).toLocaleString('en-US', {maximumFractionDigits: 6, useGrouping: false});
const unitPrice = money;
const symbol = value => value.trim().toUpperCase();
const instrumentSymbol = value => {
  const ticker = symbol(value);
  return state?.instrument_aliases?.[ticker] || ticker;
};
const today = () => new Intl.DateTimeFormat('en-CA', {
  timeZone: 'America/Bogota', year: 'numeric', month: '2-digit', day: '2-digit'
}).formatToParts(new Date()).reduce((parts, part) => {
  parts[part.type] = part.value; return parts;
}, {});
const date = today();
function currentDay() {
  const parts = today();
  return `${parts.year}-${parts.month}-${parts.day}`;
}
document.querySelectorAll('input[type=date]').forEach(input => {
  input.value = `${date.year}-${date.month}-${date.day}`;
});
function resetForm(form) {
  form.reset();
  form.querySelectorAll('input[type=date]').forEach(input => { input.value = currentDay(); });
}

function node(tag, text) {
  const element = document.createElement(tag);
  element.textContent = text;
  return element;
}
function message(text) { $('message').textContent = text; }
async function load() {
  const response = await fetch('/api/state');
  if (!response.ok) throw Error('No se pudo cargar el repositorio');
  state = await response.json();
  $('app-version').textContent = 'v' + state.version;
  render();
}
async function post(path, payload) {
  const key = path + JSON.stringify(payload);
  const requestId = pending.get(key) || crypto.randomUUID();
  pending.set(key, requestId);
  rememberPending();
  const response = await fetch(path, {
    method: 'POST',
    headers: {'Content-Type': 'application/json', 'X-Local-Token': state.token, 'X-Request-ID': requestId},
    body: JSON.stringify(payload)
  });
  const result = await response.json();
  if (!response.ok) {
    pending.delete(key);
    rememberPending();
    throw Error(result.error || 'Error al guardar');
  }
  pending.delete(key);
  rememberPending();
  try { await load(); } catch (error) { message('Guardado. Recarga la página para actualizar la vista.'); }
}
function switchSection(id) {
  section = id;
  Object.keys(sections).forEach(key => { $(key).hidden = key !== id; });
  document.querySelectorAll('#navigation button').forEach(button => {
    button.classList.toggle('active', button.dataset.id === id);
  });
}
function renderNavigation() {
  $('navigation').replaceChildren();
  Object.entries(sections).forEach(([id, title]) => {
    const button = node('button', title);
    button.dataset.id = id;
    button.onclick = () => switchSection(id);
    $('navigation').append(button);
  });
  switchSection(section);
  $('chapters').replaceChildren();
  Object.entries(state.chapters).forEach(([id, title]) => {
    const button = node('button', title);
    button.dataset.id = id;
    button.onclick = () => { chapter = id; renderStudies(); };
    $('chapters').append(button);
  });
}
function tableRow(root, values) {
  const row = document.createElement('tr');
  values.forEach(value => row.append(node('td', value)));
  root.append(row);
}
function renderPortfolio() {
  $('performance').textContent = 'Ganancia / pérdida realizada en ventas ' + money(state.performance.realized) +
    ' · Dividendos recibidos ' + money(state.performance.dividends);
  const cash = state.cash;
  $('cash-summary').textContent = cash
    ? 'Aportes externos ' + money(cash.contributed) + ' · Dividendos reinvertidos ' + money(cash.reinvested) +
      ' · Dividendos en efectivo ' + money(cash.dividend_cash) + ' · Ventas en efectivo ' + money(cash.sale_cash)
    : '';
  const dividendTicker = $('dividend-ticker');
  const selectedTicker = dividendTicker.value;
  dividendTicker.replaceChildren(new Option('Selecciona una acción', ''));
  state.positions.forEach(position => dividendTicker.add(new Option(position.ticker, position.ticker)));
  if (state.positions.some(position => position.ticker === selectedTicker)) dividendTicker.value = selectedTicker;
  const prices = Object.fromEntries(state.online_quotes.map(quote => [quote.ticker, quote]));
  const values = state.positions.map(position => {
    const quote = prices[position.ticker];
    const value = position.quantity != null && quote ? Number(position.quantity) * Number(quote.price) : null;
    return {...position, quote, value, pnl: value == null ? null : value - Number(position.cost)};
  });
  const complete = values.length > 0 && values.every(position => position.value != null);
  const total = values.reduce((sum, position) => sum + (position.value ?? 0), 0);
  const pnl = values.reduce((sum, position) => sum + (position.pnl ?? 0), 0);
  $('unrealized').textContent = complete
    ? 'Valor de mercado ' + money(total) + ' · Ganancia / pérdida no realizada ' + money(pnl)
    : 'Actualiza los precios para calcular el resultado completo.';
  $('positions').replaceChildren();
  const annualized = state.annualized;
  $('annualized').textContent = annualized?.rate != null
    ? 'Rentabilidad anualizada · ' + (100 * annualized.rate).toFixed(2) + '% · al ' + annualized.date
    : 'Rentabilidad anualizada · ' + (annualized?.reason || 'Sin datos');
  values.forEach(position => {
    const row = document.createElement('tr');
    [position.ticker, quantityText(position.quantity), unitPrice(position.average_cost), money(position.cost),
     unitPrice(position.quote?.price), money(position.value), money(position.pnl),
     position.quote?.market_date || '—',
     complete && total > 0 ? (100 * position.value / total).toFixed(2) + '%' : '—']
      .forEach(value => row.append(node('td', value)));
    if (position.pnl != null) row.children[6].className = position.pnl >= 0 ? 'gain' : 'loss';
    if (position.quote) row.children[8].title = position.quote.source;
    $('positions').append(row);
  });
  renderTrades();
}
function renderTrades() {
  const trades = filterTrades(state.trades, $('trade-type-filter').value);
  $('trades').replaceChildren();
  $('trades-empty').hidden = trades.length > 0;
  trades.reverse().forEach(trade => {
    const row = document.createElement('tr');
    const quantity = trade.quantity ?? (['Compra', 'Venta'].includes(trade.type) && trade.price ? Number(trade.amount) / Number(trade.price) : null);
    [trade.date, trade.ticker, trade.type, trade.type === 'Desdoblamiento' ? trade.amount + '×' : money(trade.amount), unitPrice(trade.price), quantityText(quantity)]
      .forEach(value => row.append(node('td', value)));
    const cell = document.createElement('td');
    if (trade.void_date) cell.textContent = 'Anulado · ' + trade.void_reason;
    else {
      const button = node('button', 'Anular con motivo');
      button.onclick = async () => {
        const reason = prompt('Motivo de la corrección');
        if (!reason || !confirm('¿Anular este movimiento conservando el histórico?')) return;
        try { await post('/api/void', {id: trade.id, reason, confirmed: true}); message('Movimiento anulado.'); }
        catch (error) { message(error.message); }
      };
      cell.append(button);
    }
    row.append(cell); $('trades').append(row);
  });
}
$('trade-type-filter').onchange = () => { if (state) renderTrades(); };
function renderStudies() {
  if (!state) return;
  const ticker = instrumentSymbol($('research-ticker').value);
  const isFund = Boolean(state.funds?.[ticker]);
  $('study-form').hidden = isFund;
  $('research-ticker').setCustomValidity(isFund ? 'Este instrumento se sigue en el portafolio' : '');
  if (isFund) {
    $('chapter-title').textContent = 'Instrumento de portafolio';
    $('references').replaceChildren();
    $('study-history').replaceChildren(node('p', 'Los fondos y trusts se siguen en el portafolio.'));
    return;
  }
  $('chapter-title').textContent = state.chapters[chapter];
  document.querySelectorAll('#chapters button').forEach(button => {
    button.classList.toggle('active', button.dataset.id === chapter);
  });
  const related = state.studies.filter(study => study.ticker === ticker);
  const references = $('references');
  references.replaceChildren();
  related.forEach(study => {
    const option = node('option', `${state.chapters[study.chapter]} · ${study.series} · r${study.revision} · ${study.content.title}`);
    option.value = study.id;
    references.append(option);
  });
  const history = $('study-history');
  history.replaceChildren();
  const records = related.filter(study => study.chapter === chapter);
  if (!records.length) history.append(node('p', 'Sin revisiones para esta acción y capítulo.'));
  records.forEach(study => {
    const article = document.createElement('article');
    const content = study.content;
    article.append(node('h3', `${content.title} · ${study.series} · r${study.revision}`),
      node('p', `Corte ${content.cutoff} · Registrado ${study.created}`),
      node('p', content.notes),
      node('p', `Metodología: ${methodLabel(content.method_id)}\nFuentes: ${content.sources || '—'}\nCódigo: ${content.code_version || '—'}\nMercado: ${money(content.market_price)} · Objetivo: ${money(content.target_price)}\nReferencias: ${content.references.join(', ') || '—'}`));
    if (study.reviewer) {
      article.append(node('p', `${study.legacy_approval ? 'Aprobación histórica por' : 'Aprobada por'} ${study.reviewer} · ${study.approved_at} · ${study.approval_comment}`));
    } else {
      const button = node('button', 'Registrar aprobación');
      button.onclick = async () => {
        const reviewer = prompt('Nombre del responsable de aprobación');
        if (!reviewer) return;
        const comment = prompt('Comentario de aprobación');
        if (!comment || !confirm('¿Confirmas la aprobación de esta revisión?')) return;
        try {
          await post('/api/approve/' + study.id, {reviewer, comment, confirmed: true});
          message('Aprobación registrada.');
        } catch (error) { message(error.message); }
      };
      article.append(button);
    }
    history.append(article);
  });
}
function methodLabel(id) {
  const method = state.methods.find(item => item.id === id);
  return method ? method.name + ' · r' + method.revision : 'Sin metodología versionada';
}
async function confirmApproval(path) {
  const reviewer = prompt('Nombre del responsable de aprobación');
  if (!reviewer) return;
  const comment = prompt('Descripción y motivo de aprobación');
  if (!comment || !confirm('¿Confirmas esta aprobación explícitamente?')) return;
  try { await post(path, {reviewer, comment, confirmed: true}); message('Aprobación registrada.'); }
  catch (error) { message(error.message); }
}
function renderGovernance() {
  const governance = state.governance;
  const production = governance.mode === 'production';
  const badge = $('release-status');
  $('app-version').textContent = 'v' + state.version + (governance.approved ? '' : '-dev');
  badge.textContent = (production ? 'Producción' : 'Desarrollo') + ' · ' +
    (governance.approved ? 'Aprobada' : 'En construcción');
  badge.className = 'version ' + (governance.approved ? 'approved' : 'draft');
  $('code-status').textContent = badge.textContent + ' · Commit ' +
    (governance.commit || 'sin identificar') + (governance.clean ? '' : ' · Reinicia después de confirmar los cambios');
  $('publish').hidden = true;
  $('release-list').replaceChildren(...governance.releases.map(release =>
    node('p', `v${release.version} · ${release.tag} · ${release.commit.slice(0, 12)} · instalada ${release.date}`)));
  $('method-form').hidden = production;
  const list = $('method-list');
  list.replaceChildren();
  const select = $('study-method');
  const selected = select.value;
  select.replaceChildren(new Option('Seleccionar metodología', ''));
  state.methods.forEach(method => {
    const article = document.createElement('article');
    const status = node('span', method.reviewer ? 'Aprobada' : 'En construcción');
    status.className = 'version ' + (method.reviewer ? 'approved' : 'draft');
    article.append(node('h3', method.name + ' · r' + method.revision), status,
      node('p', method.description), node('p', 'Código ' + method.code_commit),
      node('p', method.reviewer ? 'Aprobada por ' + method.reviewer + ' · ' + method.approved_at + ' · ' + method.approval_comment : 'En construcción'));
    if (!production && !method.reviewer) {
      const button = node('button', 'Aprobar metodología');
      button.onclick = () => confirmApproval('/api/method-approve/' + method.id);
      article.append(button);
    }
    list.append(article);
    if (method.reviewer || !production) select.append(new Option(methodLabel(method.id) + (method.reviewer ? ' · Aprobada' : ' · En construcción'), method.id));
  });
  if ([...select.options].some(option => option.value === selected)) select.value = selected;
}
function updateTradeCalculation() {
  const form = $('trade-form');
  const corporate = ['Dividendo', 'Desdoblamiento'].includes(form.elements.type.value);
  const quantity = form.elements.quantity;
  const amount = form.elements.amount;
  const price = form.elements.price;
  quantity.disabled = corporate;
  price.disabled = corporate;
  if (corporate) { quantity.value = ''; price.value = ''; }
  const purchase = form.elements.type.value === 'Compra';
  const byQuantity = !corporate && (purchase || quantity.value !== '');
  quantity.required = purchase;
  $('amount-label').textContent = byQuantity ? 'Importe calculado USD' : corporate ? 'Importe USD o factor' : 'Importe USD';
  amount.readOnly = byQuantity;
  amount.required = !byQuantity;
  price.required = byQuantity;
  if (byQuantity) {
    amount.value = Number(quantity.value) > 0 && Number(price.value) > 0
      ? String(Number(quantity.value) * Number(price.value)) : '';
  }
  $('trade-calculation').textContent = byQuantity
    ? 'El importe se calcula con cantidad × precio unitario.'
    : !corporate && Number(price.value) > 0 && Number(amount.value) > 0
      ? 'Acciones calculadas · ' + quantityText(Number(amount.value) / Number(price.value)) : '';
}
function updateTicker() {
  const form = $('trade-form');
  const ticker = instrumentSymbol(form.elements.ticker.value);
  $('company').value = state?.catalog[ticker] || '';
  form.elements.ticker.setCustomValidity(ticker && !state?.catalog[ticker] ? 'Ticker fuera del catálogo' : '');
  $('close-option').hidden = form.elements.type.value !== 'Venta';
  const corporate = ['Dividendo', 'Desdoblamiento'].includes(form.elements.type.value);
  updateTradeCalculation();
}
function render() {
  $('catalog').replaceChildren();
  $('stock-catalog').replaceChildren();
  Object.entries(state.catalog).forEach(([ticker, company]) => {
    const option = node('option', company);
    option.value = ticker;
    $('catalog').append(option);
  });
  Object.entries(state.stock_catalog).forEach(([ticker, company]) => {
    const option = node('option', company);
    option.value = ticker;
    $('stock-catalog').append(option);
  });
  renderNavigation();
  renderPortfolio();
  renderGovernance();
  renderStudies();
  updateTicker();
}
$('quote-settings').open = false;
$('quote-key-form').onsubmit = async event => {
  event.preventDefault();
  const key = $('quote-key').value;
  try {
    const response = await fetch('/api/market-key', {
      method: 'POST', headers: {'Content-Type': 'application/json', 'X-Local-Token': state.token},
      body: JSON.stringify({key})
    });
    const result = await response.json();
    if (!response.ok) throw Error(result.error || 'No se pudo guardar la clave');
    $('quote-key').value = '';
    $('quote-settings').open = false;
    $('quote-status').textContent = 'Clave guardada localmente.';
    await load();
  } catch (error) { $('quote-status').textContent = error.message; }
};
let quotePollTimer;
let quotePolling = false;
async function pollQuoteStatus() {
  if (quotePolling) return;
  quotePolling = true;
  const button = $('refresh-prices');
  try {
    const response = await fetch('/api/market-status');
    if (!response.ok) throw Error('No se pudo consultar el estado');
    const result = await response.json();
    button.disabled = result.active;
    if (result.active) {
      $('quote-status').textContent = 'Consultando precios ' + result.completed + ' de ' + result.total + '…';
      clearTimeout(quotePollTimer);
      quotePollTimer = setTimeout(pollQuoteStatus, 1500);
    } else if ('updated' in result || result.error) {
      await load();
      const errors = (result.errors || []).map(item => item.ticker + ': ' + item.error).join(' · ');
      const pending = result.pending?.length ? ' Pendientes por límite del proveedor: ' + result.pending.join(', ') : '';
      $('quote-status').textContent = result.error || (result.updated + ' precios actualizados.' + (errors ? ' ' + errors : '') + pending);
    }
  } catch (error) {
    button.disabled = false;
    $('quote-status').textContent = 'Conexión interrumpida. Se verificará el estado al reconectar.';
    clearTimeout(quotePollTimer);
    quotePollTimer = setTimeout(pollQuoteStatus, 5000);
  } finally { quotePolling = false; }
}
$('refresh-prices').onclick = async () => {
  if (!state.market_configured) {
    $('quote-settings').open = true;
    $('quote-status').textContent = 'Configura la clave antes de consultar.';
    return;
  }
  const button = $('refresh-prices');
  button.disabled = true;
  $('quote-status').textContent = 'Iniciando consulta…';
  try {
    const response = await fetch('/api/market-refresh', {
      method: 'POST', headers: {'Content-Type': 'application/json', 'X-Local-Token': state.token},
      body: '{}'
    });
    const result = await response.json();
    if (!response.ok) throw Error(result.error || 'No se pudo consultar');
    await pollQuoteStatus();
  } catch (error) {
    button.disabled = false;
    $('quote-status').textContent = 'No se confirmó el inicio. Verificando el estado…';
    await pollQuoteStatus();
  }
};
$('dividend-form').onsubmit = async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const data = Object.fromEntries(new FormData(form));
  try {
    await post('/api/trades', {...data, type: 'Dividendo'});
    resetForm(form);
    message('Dividendo guardado.');
  } catch (error) { message(error.message); }
};
$('trade-form').elements.ticker.oninput = updateTicker;
$('trade-form').elements.type.onchange = updateTicker;
$('trade-form').elements.quantity.oninput = updateTradeCalculation;
$('trade-form').elements.price.oninput = updateTradeCalculation;
$('trade-form').elements.amount.oninput = updateTradeCalculation;
$('research-ticker').oninput = renderStudies;
$('method-form').onsubmit = async event => {
  event.preventDefault();
  const form = event.currentTarget;
  try { await post('/api/methods', Object.fromEntries(new FormData(form))); form.reset(); message('Metodología guardada.'); }
  catch (error) { message(error.message); }
};
$('trade-form').onsubmit = async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const data = Object.fromEntries(new FormData(form));
  data.ticker = symbol(data.ticker);
  data.close = data.type === 'Venta' && form.elements.close.checked;
  data.price ||= null;
  data.quantity ||= null;
  if (data.quantity) data.amount = null;
  try {
    await post('/api/trades', data);
    resetForm(form); updateTicker(); message('Movimiento guardado.');
  } catch (error) { message(error.message); }
};
$('study-form').onsubmit = async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const data = Object.fromEntries(new FormData(form));
  data.ticker = symbol($('research-ticker').value);
  data.chapter = chapter;
  data.references = [...$('references').selectedOptions].map(option => option.value);
  try {
    await post('/api/studies', data);
    resetForm(form); message('Nueva revisión guardada.');
  } catch (error) { message(error.message); }
};
$('import-form').onsubmit = async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const file = $('import-file').files[0];
  if (!file || !confirm('¿Importar los movimientos de este respaldo?')) return;
  try {
    await post('/api/import-trades', JSON.parse(await file.text()));
    form.reset();
    message('Respaldo importado.');
  } catch (error) { message(error.message); }
};
load().catch(error => message(error.message));
setInterval(async () => {
  if (!state) return;
  try {
    const response = await fetch('/api/governance');
    if (!response.ok) return;
    const governance = await response.json();
    if (JSON.stringify(governance) !== JSON.stringify(state.governance)) {
      state.governance = governance;
      renderGovernance();
    }
  } catch (error) {
    $('release-status').textContent = 'Estado sin verificar';
    $('release-status').className = 'version draft';
  }
}, 15000);

// Recupera una consulta que siga activa después de recargar la página.
fetch('/api/market-status').then(response => response.json()).then(status => {
  if (status.active) pollQuoteStatus();
}).catch(() => {});
