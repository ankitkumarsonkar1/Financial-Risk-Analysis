/* Real market data, VaR backtest, optimizer and model report */

/* ---------- load real prices into any price box ---------- */
function addFetch(textarea, nameInput) {
  const label = textarea.closest('label');
  const bar = document.createElement('div');
  bar.className = 'fetch';
  bar.innerHTML = `<input maxlength="20" placeholder="Symbol, e.g. TCS.NS" aria-label="Stock symbol">
    <select aria-label="Range"><option value="1y">1 year</option><option value="2y" selected>2 years</option><option value="5y">5 years</option></select>
    <button type="button" class="alt">Load real data</button><small></small>`;
  label.before(bar);
  const [symbol, span] = [bar.querySelector('input'), bar.querySelector('select')];
  const button = bar.querySelector('button');
  button.onclick = () => busy(button, async () => {
    await loadMarket(textarea, symbol.value || 'SAMPLE', span.value, bar.querySelector('small'));
    if (nameInput && symbol.value) nameInput.value = symbol.value.toUpperCase();
  });
}
async function loadMarket(textarea, symbol, range, note) {
  const d = await api('/api/market', {symbol, range});
  textarea.value = d.prices.join(', ');
  textarea.dataset.dates = JSON.stringify(d.dates);
  textarea.dataset.loaded = textarea.value;
  if (note) note.textContent = `${d.prices.length} days, ${d.dates[0]} to ${d.dates.at(-1)} ${d.currency}. ${d.source}`;
}

// Stocks trade on different days, so compare only the dates every loaded asset has
function alignAssets(assets) {
  const boxes = [...$('assets').querySelectorAll('.ap')];
  if (!boxes.every(t => t.dataset.dates && t.value === t.dataset.loaded)) return;
  const maps = boxes.map((t, i) => {
    const dates = JSON.parse(t.dataset.dates);
    return new Map(dates.map((d, j) => [d, assets[i].prices[j]]));
  });
  const common = [...maps[0].keys()].filter(d => maps.every(m => m.has(d)));
  assets.forEach((a, i) => a.prices = common.map(d => maps[i].get(d)));
}

for (const id of ['prices', 'mprices', 'bprices']) addFetch($(id));
const decorate = box => box.querySelector('.fetch') || addFetch(box.querySelector('.ap'), box.querySelector('.an'));
[...$('assets').children].forEach(decorate);
new MutationObserver(changes => changes.forEach(c => c.addedNodes.forEach(decorate))).observe($('assets'), {childList: true});

/* ---------- VaR backtest ---------- */
loadMarket($('bprices'), 'SAMPLE', '2y', $('bprices').closest('label').previousElementSibling.querySelector('small'));

$('brun').onclick = () => busy($('brun'), async () => {
  const d = await api('/api/backtest', {prices: parse($('bprices').value), confidence: $('bconf').value, window: $('bwin').value});
  $('bres').hidden = false;
  showResult('backtest');
  const [hist] = d.methods;
  kpis($('bout'), [['Days tested', d.days], ['Expected exceptions', d.expected],
    ...d.methods.map(m => [`${m.method}: ${m.pass ? 'Pass' : 'Fail'}`, `${m.exceptions} (${m.rate}%)`])]);
  const days = range(d.days);
  line('bLine', days, [
    set(d.returns, rgba(BLUE, .6), {label: 'Return %', borderWidth: 1}),
    ...d.methods.map((m, i) => set(m.var, [ORANGE, VIOLET, AQUA][i], {label: m.method + ' VaR'})),
    {label: 'Exception', data: d.returns.map((r, i) => r < hist.var[i] ? r : null), showLine: false, pointRadius: 3, backgroundColor: RED, borderColor: RED}
  ], 'Day', '%');
  bar('bBar', ['Expected', ...d.methods.map(m => m.method)], [d.expected, ...d.methods.map(m => m.exceptions)], ['#9fb0c3', ORANGE, VIOLET, AQUA]);
  line('bCum', days, [...d.methods.map((m, i) => set(m.cumulative, [ORANGE, VIOLET, AQUA][i], {label: m.method})),
    set(days.map(i => +(d.expected * i / d.days).toFixed(2)), '#9fb0c3', {label: 'Expected', borderDash: [5, 4]})], 'Day');
  table($('btable'), ['Method', 'Count p', 'Cluster p', 'Basel zone', 'Result'],
    d.methods.map(m => [m.method, m.kupiec, m.independence, m.zone, m.pass ? 'Pass' : 'Fail']));
});

/* ---------- optimizer ---------- */
$('orun').onclick = () => busy($('orun'), async () => {
  const assets = [...$('assets').children].map(b => ({name: b.querySelector('.an').value, prices: parse(b.querySelector('.ap').value)}));
  alignAssets(assets);
  const d = await api('/api/optimize', {assets});
  $('ores').hidden = false;
  showResult('optimizer');
  const [best, safe] = d.portfolios;
  kpis($('oout'), [['Trained on', d.train_days + ' days'], ['Tested on', d.test_days + ' days'],
    ['Max Sharpe: unseen return', best.test.return + '%'], ['Min risk: unseen volatility', safe.test.volatility + '%']]);
  draw('oCloud', {type: 'scatter', data: {datasets: [
      ...d.portfolios.map((p, i) => ({label: p.name, data: [{x: p.train.volatility, y: p.train.return}], backgroundColor: [ORANGE, AQUA, YELLOW][i], pointRadius: 8})),
      {label: 'Other mixes', data: d.cloud, backgroundColor: rgba(BLUE, .35), pointRadius: 2}]},
    options: {plugins: {legend: {position: 'bottom'}}, scales: {x: {title: {display: true, text: 'Volatility %'}}, y: {title: {display: true, text: 'Return %'}}}}});
  const grouped = (id, labels, sets) => draw(id, {type: 'bar', data: {labels, datasets: sets}, options: {plugins: {legend: {position: 'bottom'}}}});
  grouped('oWt', d.names, d.portfolios.map((p, i) => ({label: p.name, data: p.weights, backgroundColor: [ORANGE, AQUA, YELLOW][i], borderRadius: 4})));
  grouped('oTest', d.portfolios.map(p => p.name), [
    {label: 'Training', data: d.portfolios.map(p => p.train.sharpe), backgroundColor: BLUE, borderRadius: 4},
    {label: 'Unseen', data: d.portfolios.map(p => p.test.sharpe), backgroundColor: PINK, borderRadius: 4}]);
  table($('otable'), ['Mix', ...d.names.map(n => n + ' %'), 'Return %', 'Volatility %', 'Unseen Sharpe'],
    d.portfolios.map(p => [p.name, ...p.weights, p.test.return, p.test.volatility, p.test.sharpe]));
});

/* ---------- model report ---------- */
async function modelPage() {
  if (location.hash !== '#model') return;
  const m = await api('/api/model', {});
  const best = m.table.find(r => r.threshold === m.threshold);
  const pc = v => (v * 100).toFixed(1) + '%';
  $('msource').textContent = `${m.source}: ${m.train_size.toLocaleString('en-IN')} for training, ${m.test_size.toLocaleString('en-IN')} unseen for testing.`;
  kpis($('modout'), [['Accuracy', pc(best.accuracy)], ['Always "no default" accuracy', pc(m.baseline_accuracy)], ['ROC AUC', m.auc.toFixed(3)],
    ['Recall (defaults caught)', pc(best.recall)], ['Precision', pc(best.precision)], ['Threshold', pc(m.threshold)]]);
  table($('mcm'), [`At ${pc(m.threshold)}`, 'Predicted repay', 'Predicted default'],
    [['Actually repaid', best.tn, best.fp], ['Actually defaulted', best.fn, best.tp]]);
  draw('mRoc', {type: 'line', data: {datasets: [
      set(m.roc, BLUE, {label: 'Model'}), set([{x: 0, y: 0}, {x: 1, y: 1}], '#9fb0c3', {label: 'Random guess', borderDash: [5, 4]})]},
    options: {plugins: {legend: {position: 'bottom'}}, scales: {x: {type: 'linear', min: 0, max: 1, title: {display: true, text: 'False alarm rate'}}, y: {min: 0, max: 1}}}});
  line('mCal', range(10), [set(m.deciles.map(v => v.predicted), ORANGE, {label: 'Predicted'}), set(m.deciles.map(v => v.actual), AQUA, {label: 'Actual', pointRadius: 3})], 'Group (low to high risk)');
  bar('mW', m.features, m.weights, m.weights.map(v => v > 0 ? RED : GREEN), {horizontal: true});
  line('mThr', m.table.map(r => pc(r.threshold)), ['accuracy', 'recall', 'precision'].map((k, i) =>
    set(m.table.map(r => +(r[k] * 100).toFixed(1)), [BLUE, ORANGE, AQUA][i], {label: k})), 'Threshold');
  table($('mtable'), ['Threshold', 'Accuracy', 'Recall', 'Precision'],
    m.table.map(r => [pc(r.threshold), pc(r.accuracy), pc(r.recall), pc(r.precision)]));
}
addEventListener('hashchange', modelPage);
modelPage();
