// Validated colorblind-safe categorical order
const C = ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#6a4ce2', '#ec4647'];
const [BLUE, ORANGE, AQUA, YELLOW, PINK, GREEN, VIOLET, RED] = C;
const rgba = (h, a) => `rgba(${[1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16))},${a})`;
const inr = v => '₹' + Math.round(v).toLocaleString('en-IN');
const short = v => Math.abs(v) >= 1e7 ? +(v / 1e7).toFixed(2) + ' Cr' : Math.abs(v) >= 1e5 ? +(v / 1e5).toFixed(2) + ' L'
  : Math.abs(v) >= 1000 ? +(v / 1000).toFixed(1) + 'k' : +(+v).toFixed(2);

Chart.defaults.font.family = "'Plus Jakarta Sans', system-ui, sans-serif";
Chart.defaults.color = '#9fb0c3';
Chart.defaults.borderColor = '#243040';
Chart.defaults.maintainAspectRatio = false;
if (matchMedia('(min-width:901px)').matches) Object.assign(Chart.defaults.font, {size: 11});
Object.assign(Chart.defaults.plugins.legend.labels, {boxHeight: 7, padding: 8});
Chart.defaults.plugins.legend.labels.usePointStyle = true;
Chart.defaults.plugins.tooltip.backgroundColor = '#05080c';

/* ---------- chart helpers ---------- */
const charts = {};
function draw(id, config) {
  charts[id]?.destroy();
  charts[id] = new Chart($(id), config);
}
const set = (data, color, extra = {}) => ({data, borderColor: color, backgroundColor: color, borderWidth: 2, pointRadius: 0, ...extra});
const area = (data, color, label) => set(data, color, {label, fill: 'origin', backgroundColor: rgba(color, .18)});
const scales = (x, y) => ({
  x: {grid: {display: false}, ticks: {maxTicksLimit: 8, maxRotation: 0}, title: {display: !!x, text: x}},
  y: {ticks: {callback: v => short(v)}, title: {display: !!y, text: y}}
});
function line(id, labels, datasets, x, y, legend = datasets.length > 1) {
  draw(id, {type: 'line', data: {labels, datasets},
    options: {interaction: {mode: 'index', intersect: false}, plugins: {legend: {display: legend}}, scales: scales(x, y)}});
}
function bar(id, labels, values, colors, opts = {}) {
  const s = scales(opts.x, opts.y);
  if (opts.horizontal) {
    [s.x, s.y] = [{ticks: {callback: v => short(v)}}, {grid: {display: false}}];
  }
  draw(id, {type: 'bar', data: {labels, datasets: [{data: values, backgroundColor: colors, borderRadius: 4, maxBarThickness: 56}]},
    options: {indexAxis: opts.horizontal ? 'y' : 'x', plugins: {legend: {display: false}}, scales: s}});
}
function donut(id, labels, values, colors, extra = {}) {
  draw(id, {type: 'doughnut', data: {labels, datasets: [{data: values, backgroundColor: colors, borderColor: '#141a22', borderWidth: 2}]},
    options: {cutout: '65%', plugins: {legend: {position: 'bottom'}}, ...extra}});
}
function kpis(box, entries) {
  box.replaceChildren();
  entries.forEach(([k, v], i) => {
    const card = el('div', k, box, 'kpi');
    card.style.setProperty('--c', C[i % C.length]);
    el('b', v, card);
  });
}
function table(box, head, rows) {
  box.replaceChildren();
  const t = el('table', '', box);
  const tr = el('tr', '', t);
  head.forEach(h => el('th', h, tr));
  for (const r of rows) {
    const row = el('tr', '', t);
    r.forEach(v => v instanceof Node ? el('td', '', row).append(v) : el('td', v, row));
  }
}
const range = n => Array.from({length: n}, (_, i) => i + 1);

/* ---------- demo data ---------- */
function demo(seed, n, drift, vol, market) {
  let s = seed, p = 100;
  const rnd = () => (s = (s * 16807) % 2147483647) / 2147483647;
  const gauss = () => Math.sqrt(-2 * Math.log(rnd())) * Math.cos(2 * Math.PI * rnd());
  return range(n).map((_, i) => +(p *= 1 + drift + vol * (gauss() + (market ? market[i] : 0))).toFixed(2));
}
const parse = text => text.split(/[\s,]+/).filter(Boolean).map(Number);
const fromCSV = text => text.trim().split(/\r?\n/).map(l => l.split(',').pop().trim()).filter(x => x && !isNaN(x)).join(', ');
async function readFile(input, target) {
  if (input.files[0]) target.value = fromCSV(await input.files[0].text());
}
$('prices').value = $('mprices').value = demo(11, 250, .0006, .012).join(', ');
for (const f of document.querySelectorAll('input[data-target]')) f.onchange = () => readFile(f, $(f.dataset.target));

/* ---------- dashboard & history ---------- */
let rows = [];
const TYPES = ['Portfolio', 'Simulation', 'Compare', 'Loan'];
const TYPE_COLORS = [AQUA, VIOLET, ORANGE, PINK];

async function loadHistory() {
  rows = (await api('/api/history')).rows;
}

async function dashboard() {
  await loadHistory();
  const of = k => rows.filter(r => r.kind === k);
  kpis($('summary'), [['Total checks', rows.length], ...TYPES.map(k => ['Latest ' + k.toLowerCase(), of(k)[0]?.result || 'None yet'])]);
  $('empty').hidden = rows.length > 0;
  $('dgraphs').hidden = !rows.length;
  if (!rows.length) return;
  donut('dType', TYPES, TYPES.map(k => of(k).length), TYPE_COLORS);
  const days = {};
  [...rows].reverse().forEach(r => { const d = r.time.slice(0, 5); days[d] = (days[d] || 0) + 1; });
  bar('dDay', Object.keys(days).slice(-14), Object.values(days).slice(-14), BLUE);
  for (const [id, kind, color] of [['dVar', 'Portfolio', AQUA], ['dLoan', 'Loan', PINK], ['dSim', 'Simulation', VIOLET], ['dCmp', 'Compare', ORANGE]]) {
    const data = of(kind).filter(r => r.value !== null).reverse().slice(-20);
    $(id).parentNode.dataset.empty = data.length ? '' : 'No data yet. Run a check.';
    line(id, data.map((_, i) => '#' + (i + 1)), [{...area(data.map(r => r.value), color, kind), pointRadius: 4}], 'Check', '');
  }
}

function renderHistory() {
  const list = rows.filter(r => !$('filter').value || r.kind === $('filter').value);
  if (!list.length) return $('all').replaceChildren(Object.assign(document.createElement('p'), {textContent: 'No records.'}));
  table($('all'), ['Time', 'Type', 'Result', ''], list.map(r => {
    const b = Object.assign(document.createElement('button'), {textContent: 'Delete', className: 'link'});
    b.onclick = async () => { await api('/api/history/delete', {id: r.id}); await loadHistory(); renderHistory(); };
    return [r.time, r.kind, r.result, b];
  }));
}
$('filter').onchange = renderHistory;
$('clear').onclick = async () => {
  if (!confirm('Delete your entire history? This cannot be undone.')) return;
  await api('/api/history/delete', {all: true});
  await loadHistory();
  renderHistory();
};
$('csv').onclick = () => {
  const lines = ['Time,Type,Result', ...rows.map(r => [r.time, r.kind, r.result].map(v => `"${v}"`).join(','))];
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([lines.join('\n')], {type: 'text/csv'}));
  a.download = 'risk_history.csv';
  a.click();
};

/* ---------- portfolio ---------- */
$('print').onclick = () => print();
$('run').onclick = () => busy($('run'), async () => {
  const value = +$('value').value;
  const d = await api('/api/analyze', {prices: parse($('prices').value), value, confidence: $('conf').value});
  const s = d.series, m = d.metrics;
  $('pres').hidden = false;
  showResult('portfolio');
  kpis($('out'), Object.entries(m).map(([k, v]) => [k, k.includes('VaR') || k === 'Expected Shortfall' ? inr(v) : v]));
  const days = range(s.prices.length);
  line('cPrice', days, [area(s.prices, BLUE, 'Price')], 'Day');
  charts.cPrice.options.scales.y.beginAtZero = false;
  charts.cPrice.data.datasets[0].fill = 'start';
  charts.cPrice.update();
  const limit = -m['Historical VaR (1 day)'] / value * 100;
  bar('cHist', s.histogram.mids, s.histogram.counts, s.histogram.mids.map(x => x <= limit ? RED : BLUE), {x: 'Return %', y: 'Day'});
  bar('cVar', ['Historical', 'Parametric', 'Monte Carlo', 'Exp. Shortfall'],
    ['Historical VaR (1 day)', 'Parametric VaR (1 day)', 'Monte Carlo VaR (1 day)', 'Expected Shortfall'].map(k => m[k]), [BLUE, ORANGE, AQUA, YELLOW]);
  line('cDd', days, [area(s.drawdown, RED, 'Drawdown %')], 'Day');
  line('cVol', days, [area(s.volatility, VIOLET, 'Volatility %')], 'Day');
  bar('cRet', range(s.returns.length), s.returns, s.returns.map(x => x < 0 ? RED : AQUA), {x: 'Day'});
  bar('cMon', s.months.map((_, i) => 'P' + (i + 1)), s.months, s.months.map(x => x < 0 ? RED : GREEN), {x: 'Period'});
  bar('cStress', Object.keys(d.stress), Object.values(d.stress), [YELLOW, ORANGE, RED], {horizontal: true});
  const bad = s.returns.filter(x => x <= limit).length, down = s.returns.filter(x => x < 0 && x > limit).length;
  donut('cDays', ['Gain / flat days', 'Normal falls', 'Worse than VaR'], [s.returns.length - bad - down, down, bad], [AQUA, YELLOW, RED]);
});

/* ---------- monte carlo ---------- */
$('mrun').onclick = () => busy($('mrun'), async () => {
  const value = +$('mvalue').value;
  const d = await api('/api/montecarlo', {prices: parse($('mprices').value), value, days: $('mdays').value, paths: $('mpaths').value});
  $('mres').hidden = false;
  showResult('simulator');
  const sum = d.summary, chance = sum['Chance of loss %'];
  kpis($('mout'), Object.entries(sum).map(([k, v]) => [k, k.includes('value') ? inr(v) : v + '%']));
  const b = d.bands, days = b.p50.map((_, i) => i);
  const edge = (data, label, fill, a) => set(data, rgba(BLUE, .45), {label, fill, borderWidth: 1, backgroundColor: rgba(BLUE, a)});
  line('cFan', days, [
    edge(b.p5, '5%', false, 0), edge(b.p95, '95%', '-1', .14),
    edge(b.p25, '25%', false, 0), edge(b.p75, '75%', '-1', .3),
    set(b.p50, ORANGE, {label: 'Median', borderWidth: 3})], 'Day', '₹', false);
  line('cPaths', days, d.samples.map((p, i) => set(p, rgba(C[i % C.length], .75), {borderWidth: 1.2})), 'Day', '₹', false);
  charts.cPaths.options.plugins.tooltip.enabled = false;
  const h = d.histogram;
  bar('cFinal', h.mids.map(short), h.counts, h.mids.map(x => x < value ? RED : AQUA), {x: 'Final value (₹)', y: 'Paths'});
  donut('cChance', ['Loss', 'No loss'], [chance, +(100 - chance).toFixed(1)], [RED, AQUA]);
});

/* ---------- compare ---------- */
const market = (() => { const p = demo(99, 250, 0, .01); return p.map((v, i) => (v / (i ? p[i - 1] : 100) - 1) / .01); })();
function addAsset(name, prices, weight) {
  if ($('assets').children.length >= 6) return toast('At most 6 assets');
  const box = el('div', '', $('assets'), 'asset');
  box.innerHTML = `<div class="row"><label>Name<input class="an" maxlength="30"></label>
    <label>Weight<input class="aw" type="number" min="0" max="1000"></label>
    <label>CSV<input class="af" type="file" accept=".csv"></label>
    <button type="button" class="link">Remove</button></div>
    <label>Prices<textarea class="ap" rows="2"></textarea></label>`;
  const q = s => box.querySelector(s);
  q('.an').value = name; q('.aw').value = weight; q('.ap').value = prices.join(', ');
  q('.af').onchange = e => readFile(e.target, q('.ap'));
  q('.link').onclick = () => box.remove();
}
addAsset('Tech fund', demo(5, 250, .0009, .014, market), 40);
addAsset('Bank fund', demo(21, 250, .0005, .009, market), 30);
addAsset('Gold', demo(42, 250, .0004, .007), 30);
let extra = 0;
$('add').onclick = () => { extra++; addAsset('Asset ' + ($('assets').children.length + 1), demo(100 + extra * 13, 250, .0005, .01), 10); };

$('crun').onclick = () => busy($('crun'), async () => {
  const assets = [...$('assets').children].map(b => ({
    name: b.querySelector('.an').value, weight: b.querySelector('.aw').value, prices: parse(b.querySelector('.ap').value)}));
  alignAssets(assets);
  const d = await api('/api/compare', {assets});
  $('cres').hidden = false;
  showResult('compare');
  const colors = C.slice(0, d.names.length);
  line('cGrow', range(d.mixGrowth.length), [
    ...d.growth.map((g, i) => set(g, colors[i], {label: d.names[i]})),
    set(d.mixGrowth, '#e8f1fb', {label: 'Your mix', borderDash: [6, 4], borderWidth: 3})], 'Day', '₹');
  for (const [id, key] of [['cRe', 'return'], ['cVo', 'volatility'], ['cMdd', 'drawdown'], ['cSh', 'sharpe']])
    bar(id, [...d.names, 'Mix'], [...d.stats.map(s => s[key]), d.mix[key]], [...colors, '#e8f1fb']);
  const points = [...d.stats, d.mix];
  draw('cScat', {type: 'scatter', data: {datasets: points.map((s, i) => ({
      label: d.names[i] ?? 'Mix', data: [{x: s.volatility, y: s.return}], backgroundColor: colors[i] ?? '#e8f1fb', pointRadius: 9, pointHoverRadius: 11}))},
    options: {plugins: {legend: {position: 'bottom', labels: {boxWidth: 6, boxHeight: 6, padding: 6}}}, scales: {x: {title: {display: true, text: 'Volatility %'}}, y: {title: {display: true, text: 'Return %'}}}}});
  donut('cWt', d.names, d.weights, colors);
  const heat = d.corr.map((row, i) => [d.names[i], ...row.map(v => {
    const s = el('span', v.toFixed(2), document.createElement('div'), 'cell');
    s.style.background = rgba(v >= 0 ? BLUE : RED, Math.abs(v));
    s.style.color = Math.abs(v) > .6 ? '#fff' : '#e8f1fb';
    return s;
  })]);
  table($('heat'), ['', ...d.names], heat);
  table($('ctable'), ['Asset', 'Return %', 'Volatility %', 'Sharpe', 'Max drawdown %', '1-day VaR %'],
    points.map((s, i) => [d.names[i] ?? 'Mix', s.return, s.volatility, s.sharpe, s.drawdown, s.var]));
});

/* ---------- loan ---------- */
$('score').onclick = () => busy($('score'), async () => {
  const values = [...document.querySelectorAll('.c')].map(e => e.value);
  const d = await api('/api/credit', {values});
  $('lres').hidden = false;
  showResult('loan');
  const color = {Low: AQUA, Medium: YELLOW, High: RED}[d.level];
  donut('cGauge', ['Default', 'No default'], [d.probability, +(100 - d.probability).toFixed(1)], [color, '#243040'], {rotation: -90, circumference: 180});
  $('level').textContent = `${d.probability}% : ${d.level} risk`;
  const f = Object.values(d.factors);
  bar('cFac', Object.keys(d.factors), f, f.map(v => v > 0 ? RED : GREEN), {horizontal: true});
  d.curves.forEach((c, i) => line('w' + i, c.x, [area(c.y, [BLUE, ORANGE, VIOLET, AQUA][i], 'Default %')], c.name, '%'));
});

/* ---------- EMI ---------- */
function plan(amount, rate, years) {
  const n = Math.round(years * 12), r = rate / 1200;
  const emi = r ? amount * r / (1 - (1 + r) ** -n) : amount / n;
  let left = amount;
  const balance = [amount], yearly = [];
  for (let m = 0; m < n; m++) {
    const interest = left * r, principal = emi - interest;
    left = Math.max(0, left - principal);
    const y = Math.floor(m / 12);
    yearly[y] ??= {p: 0, i: 0};
    yearly[y].p += principal;
    yearly[y].i += interest;
    if (m % 12 === 11 || m === n - 1) balance.push(Math.round(left));
  }
  return {emi, total: emi * n, interest: emi * n - amount, balance, yearly};
}
function emiPage() {
  const a = +$('eamt').value, r = +$('erate').value, y = Math.round(+$('eyears').value), inc = +$('einc').value;
  if (!(a >= 1000 && a <= 1e12 && r >= 0 && r <= 50 && y >= 1 && y <= 40 && inc >= 0)) return;
  const p = plan(a, r, y), share = inc ? p.emi / inc * 100 : 0;
  kpis($('eout'), [['Monthly EMI', inr(p.emi)], ['Total interest', inr(p.interest)], ['Total payment', inr(p.total)],
    ['EMI / income', inc ? share.toFixed(1) + '%' : 'Enter income']]);
  donut('eSplit', ['Principal', 'Interest'], [Math.round(a), Math.round(p.interest)], [BLUE, ORANGE]);
  donut('eInc', ['EMI', 'Other income'], [Math.round(p.emi), Math.max(0, Math.round(inc - p.emi))], [share > 50 ? RED : share > 35 ? YELLOW : AQUA, '#243040']);
  line('eBal', p.balance.map((_, i) => i), [area(p.balance, VIOLET, 'Balance')], 'Year');
  const stacked = scales('Year'); stacked.x.stacked = stacked.y.stacked = true;
  draw('eYear', {type: 'bar', data: {labels: p.yearly.map((_, i) => i + 1), datasets: [
      {label: 'Principal', data: p.yearly.map(v => Math.round(v.p)), backgroundColor: BLUE, borderColor: '#141a22', borderWidth: {top: 2}},
      {label: 'Interest', data: p.yearly.map(v => Math.round(v.i)), backgroundColor: ORANGE, borderRadius: 4}]},
    options: {interaction: {mode: 'index', intersect: false}, scales: stacked}});
  const rates = [-2, -1, 0, 1, 2].map(x => +(r + x).toFixed(2)).filter(x => x >= 0);
  bar('eRate', rates.map(x => x + '%'), rates.map(x => Math.round(plan(a, x, y).emi)), rates.map(x => x === r ? ORANGE : BLUE));
  const tenures = [...new Set([5, 10, 15, 20, 25, 30, y])].sort((p, q) => p - q);
  bar('eTen', tenures.map(x => x + ' yrs'), tenures.map(x => Math.round(plan(a, r, x).interest)), tenures.map(x => x === y ? ORANGE : AQUA));
}
for (const id of ['eamt', 'erate', 'eyears', 'einc']) $(id).oninput = emiPage;

/* ---------- one screen layout ---------- */
// Hide the input panel after a result so graphs get the space
function showResult(id) {
  $(id).querySelector('button.edit').textContent = 'Edit inputs';
  $(id).classList.add('done');
  $(id).classList.remove('editing');
}
for (const b of document.querySelectorAll('button.edit')) b.onclick = () => {
  const open = b.closest('section').classList.toggle('editing');
  b.textContent = open ? 'Close inputs' : 'Edit inputs';
};
// Enlarge button on every graph card
const refit = card => { const c = card.querySelector('canvas'); if (c) Chart.getChart(c)?.resize(); };
function closeBig() {
  const card = document.querySelector('.card.big');
  if (card) { card.classList.remove('big'); refit(card); }
}
for (const card of document.querySelectorAll('main .grid > .card')) {
  if (!card.querySelector('.plot, .scroll')) continue;
  const b = el('button', '\u2922', card, 'zoom');
  b.type = 'button';
  b.title = 'Enlarge';
  b.setAttribute('aria-label', b.title);
  b.onclick = () => {
    const open = !card.classList.contains('big');
    closeBig();
    card.classList.toggle('big', open);
    refit(card);
  };
}
addEventListener('keydown', e => { if (e.key === 'Escape') closeBig(); });
addEventListener('hashchange', closeBig);

/* ---------- profile & routing ---------- */
async function loadMe() {
  const d = await api('/api/me');
  $('who').textContent = 'Hello, ' + d.name;
  $('pname').value = d.name;
  $('pemail').value = d.email;
}
$('pform').onsubmit = async e => {
  e.preventDefault();
  await api('/api/profile', {name: $('pname').value});
  await loadMe();
  toast('Name saved', true);
};
$('wform').onsubmit = async e => {
  e.preventDefault();
  await api('/api/password', {old: $('old').value, new: $('new').value});
  $('wform').reset();
  toast('Password changed', true);
};
$('logout').onclick = async () => { await api('/api/logout', {}); location.href = '/login'; };

async function route() {
  const sections = [...document.querySelectorAll('main section')];
  const id = sections.some(s => s.id === location.hash.slice(1)) ? location.hash.slice(1) : 'dashboard';
  sections.forEach(s => s.hidden = s.id !== id);
  for (const a of document.querySelectorAll('nav [data-p]')) a.classList.toggle('on', a.dataset.p === id);
  scrollTo(0, 0);
  if (id === 'dashboard') await dashboard();
  if (id === 'history') { await loadHistory(); renderHistory(); }
  if (id === 'emi') emiPage();
}
addEventListener('hashchange', route);
loadMe();
route();
