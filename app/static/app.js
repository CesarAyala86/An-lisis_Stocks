const $ = id => document.getElementById(id);
let state;
let chapter = 'valoracion';
let section = 'portfolio';
const sections = {
  portfolio: 'Portafolio', research: 'Revisión de acciones',
  optimization: 'Optimización futura', repository: 'Repositorio'
};
const money = value => value == null || value === '' ? '—' :
  Number(value).toLocaleString('en-US', {style: 'currency', currency: 'USD'});
const symbol = value => value.trim().toUpperCase();
const today = () => new Intl.DateTimeFormat('en-CA', {
  timeZone: 'America/Bogota', year: 'numeric', month: '2-digit', day: '2-digit'
}).formatToParts(new Date()).reduce((parts, part) => {
  parts[part.type] = part.value; return parts;
}, {});
const date = today();
document.querySelectorAll('input[type=date]').forEach(input => {
  input.value = `${date.year}-${date.month}-${date.day}`;
});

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
  const response = await fetch(path, {
    method: 'POST',
    headers: {'Content-Type': 'application/json', 'X-Local-Token': state.token},
    body: JSON.stringify(payload)
  });
  const result = await response.json();
  if (!response.ok) throw Error(result.error || 'Error al guardar');
  await load();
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
  const prices = {};
  state.studies.filter(study => study.chapter === 'mercado' && study.content.market_price)
    .sort((a, b) => b.content.cutoff.localeCompare(a.content.cutoff) || b.revision - a.revision)
    .forEach(study => { prices[study.ticker] ??= Number(study.content.market_price); });
  const values = state.positions.map(position => ({
    ...position,
    market: prices[position.ticker],
    value: position.quantity != null && prices[position.ticker] != null
      ? Number(position.quantity) * prices[position.ticker] : null
  }));
  const complete = values.every(position => position.value != null);
  const total = values.reduce((sum, position) => sum + (position.value ?? 0), 0);
  $('positions').replaceChildren();
  values.forEach(position => tableRow($('positions'), [
    position.ticker, position.quantity == null ? '—' : Number(position.quantity).toPrecision(8),
    money(position.cost), money(position.market), money(position.value),
    complete && total ? (100 * position.value / total).toFixed(2) + '%' : '—'
  ]));
  $('trades').replaceChildren();
  [...state.trades].reverse().forEach(trade => tableRow($('trades'), [
    trade.date, trade.ticker, trade.type, money(trade.amount), money(trade.price)
  ]));
}
function renderStudies() {
  if (!state) return;
  const ticker = symbol($('research-ticker').value);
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
      node('p', `Metodología: ${content.method || '—'}\nFuentes: ${content.sources || '—'}\nCódigo: ${content.code_version || '—'}\nMercado: ${money(content.market_price)} · Objetivo: ${money(content.target_price)}\nReferencias: ${content.references.join(', ') || '—'}`));
    if (study.reviewer) {
      article.append(node('p', `Aprobada por ${study.reviewer} · ${study.approved_at} · ${study.approval_comment}`));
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
function updateTicker() {
  const form = $('trade-form');
  const ticker = symbol(form.elements.ticker.value);
  $('company').value = state?.catalog[ticker] || '';
  form.elements.ticker.setCustomValidity(ticker && !state?.catalog[ticker] ? 'Ticker fuera del catálogo' : '');
  $('close-option').hidden = form.elements.type.value !== 'Venta';
}
function render() {
  $('catalog').replaceChildren();
  Object.entries(state.catalog).forEach(([ticker, company]) => {
    const option = node('option', company);
    option.value = ticker;
    $('catalog').append(option);
  });
  renderNavigation();
  renderPortfolio();
  renderStudies();
  updateTicker();
}
$('trade-form').elements.ticker.oninput = updateTicker;
$('trade-form').elements.type.onchange = updateTicker;
$('research-ticker').oninput = renderStudies;
$('trade-form').onsubmit = async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const data = Object.fromEntries(new FormData(form));
  data.ticker = symbol(data.ticker);
  data.close = data.type === 'Venta' && form.elements.close.checked;
  data.price ||= null;
  try {
    await post('/api/trades', data);
    form.reset(); updateTicker(); message('Movimiento guardado.');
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
    form.reset(); message('Nueva revisión guardada.');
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
