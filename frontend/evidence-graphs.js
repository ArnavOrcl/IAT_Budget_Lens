/* Evidence-only mini charts. No model calls, chart dependencies, or generated data. */
const evidenceModes = {};
function renderEvidenceGraphs(parent, category, month) {
  const shortMoney = value => new Intl.NumberFormat('en-IN', {
    style: 'currency', currency: 'INR', notation: 'compact', maximumFractionDigits: 1
  }).format(value / 100);
  function panel(title, className = '') {
    const tile = element('section', '', parent, 'bento-tile ' + className);
    element('h4', title, tile);
    return tile;
  }
  function shape(parent, tag, attrs = {}, text) {
    const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, String(value));
    if (text !== undefined) node.textContent = text;
    parent.append(node);
    return node;
  }
  function svg(parent, viewBox, label) {
    const chart = shape(parent, 'svg', {viewBox, role: 'img', 'aria-label': label, class: 'bento-svg'});
    shape(chart, 'title', {}, label);
    return chart;
  }
  const gauge = panel('Budget used', 'bento-gauge');
  const percent = category.budget_paise ? category.actual_paise / category.budget_paise * 100 : 0;
  const scale = Math.max(150, Math.ceil(Math.abs(percent) / 50) * 50);
  const gaugeChart = svg(gauge, '0 0 240 155', category.category + ': ' + percent.toFixed(1) + '% of budget used; actual ' + money(category.actual_paise) + ', budget ' + money(category.budget_paise));
  const arc = 'M 20 120 A 100 100 0 0 1 220 120';
  shape(gaugeChart, 'path', {d: arc, class: 'gauge-track', pathLength: 100});
  shape(gaugeChart, 'path', {d: arc, class: 'gauge-progress', pathLength: 100,
    'stroke-dasharray': Math.max(0, percent / scale * 100) + ' 100'});
  const angle = 100 / scale * Math.PI;
  const marker = shape(gaugeChart, 'circle', {cx: 120 - 100 * Math.cos(angle), cy: 120 - 100 * Math.sin(angle), r: 4, class: 'gauge-budget-dot'});
  shape(marker, 'title', {}, 'Budget threshold: 100%');
  shape(gaugeChart, 'text', {x: 120, y: 99, 'text-anchor': 'middle', class: 'gauge-number'}, percent.toFixed(1) + '%');
  shape(gaugeChart, 'text', {x: 120, y: 119, 'text-anchor': 'middle', class: 'mini-axis'}, 'of monthly budget');
  shape(gaugeChart, 'text', {x: 20, y: 146, 'text-anchor': 'start', class: 'mini-axis'}, '0%');
  shape(gaugeChart, 'text', {x: 220, y: 146, 'text-anchor': 'end', class: 'mini-axis'}, scale + '%');
  element('p', 'Dot marks 100% · Budget ' + money(category.budget_paise), gauge, 'mini-note');

  const trend = panel('Spending trend', 'bento-trend');
  const series = [...category.history.prior_months.map(h => ({month: h.month, value: h.actual_paise})), {month, value: category.actual_paise}];
  const trendChart = svg(trend, '0 0 360 190', category.category + ' monthly spending: ' + series.map(p => p.month + ' ' + money(p.value)).join('; ') + '. Dashed line is the budget.');
  const high = Math.max(100, category.budget_paise, ...series.map(p => p.value)) * 1.15;
  const low = Math.min(0, ...series.map(p => p.value)) * 1.1;
  const y = value => 14 + (high - value) / (high - low) * 133;
  const x = i => series.length === 1 ? 200 : 60 + i / (series.length - 1) * 280;
  for (let i = 0; i <= 2; i++) {
    const value = high - (high - low) * i / 2;
    shape(trendChart, 'line', {x1: 60, x2: 340, y1: y(value), y2: y(value), class: 'mini-grid'});
    shape(trendChart, 'text', {x: 52, y: y(value) + 4, 'text-anchor': 'end', class: 'mini-axis'}, shortMoney(value));
  }
  const budgetY = y(category.budget_paise);
  shape(trendChart, 'line', {x1: 60, x2: 340, y1: budgetY, y2: budgetY, class: 'mini-budget'});
  const path = series.map((point, i) => (i ? 'L ' : 'M ') + x(i) + ' ' + y(point.value)).join(' ');
  shape(trendChart, 'path', {d: path + ' L ' + x(series.length - 1) + ' ' + y(0) + ' L ' + x(0) + ' ' + y(0) + ' Z', class: 'mini-area'});
  shape(trendChart, 'path', {d: path, class: 'mini-trend-line'});
  series.forEach((point, i) => {
    const dot = shape(trendChart, 'circle', {cx: x(i), cy: y(point.value), r: 4, class: 'mini-dot', tabindex: 0, role: 'img', 'aria-label': point.month + ': ' + money(point.value)});
    shape(dot, 'title', {}, point.month + ' · ' + money(point.value));
    shape(trendChart, 'text', {x: x(i), y: 174, 'text-anchor': 'middle', class: 'mini-axis'}, new Date(point.month + '-01T12:00:00').toLocaleDateString('en-IN', {month: 'short'}));
  });
  element('p', (series.length > 1 ? 'Prior months + selected month' : 'No earlier history available') + ' · dashed line = budget', trend, 'mini-note');

  const merchants = panel('Where the money went', 'bento-merchants');
  const maxMerchant = Math.max(1, ...category.merchants.map(m => Math.abs(m.net_paise)));
  for (const merchant of category.merchants) {
    const row = element('div', '', merchants, 'mini-merchant');
    const label = element('div', '', row, 'mini-merchant-label');
    element('span', merchant.merchant, label);
    element('strong', money(merchant.net_paise), label);
    const track = element('div', '', row, 'mini-merchant-track');
    track.setAttribute('role', 'img');
    track.setAttribute('aria-label', merchant.merchant + ': net ' + money(merchant.net_paise));
    element('span', '', track, merchant.net_paise < 0 ? 'negative' : '').style.width = Math.abs(merchant.net_paise) / maxMerchant * 100 + '%';
    const delta = merchant.delta_vs_previous_paise;
    element('small', delta === null ? 'No earlier baseline' : (delta > 0 ? '+' : '') + money(delta) + ' vs. previous month', row);
  }
  element('p', 'Net merchant totals include posted refunds. Switch to Table for every transaction ID.', merchants, 'mini-note');
}
