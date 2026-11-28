// Dependency-free responsive SVG charts. All colours come from CSS custom properties so
// charts follow light/dark themes. Charts only ever plot real data passed in.

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

export const SERIES = ['var(--s1)', 'var(--s2)', 'var(--s3)', 'var(--s4)', 'var(--s5)', 'var(--s6)'];

function niceMax(v) {
  if (v <= 0) return 1;
  const p = Math.pow(10, Math.floor(Math.log10(v)));
  const n = v / p;
  return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10) * p;
}

// Horizontal bar chart rendered as accessible HTML (crisp text at any width).
// rows [{label, value|null, display, sub, highlight, color}]
export function barChart(rows, { format = (v) => v, ariaLabel = 'Bar chart', emptyText = 'Not verified' } = {}) {
  const max = niceMax(Math.max(0, ...rows.map((r) => r.value || 0)));
  const items = rows.map((r) => {
    const w = r.value == null ? 0 : Math.max(0.6, (r.value / max) * 100);
    return `<div class="bar-row${r.highlight ? ' is-bench' : ''}" role="listitem">
      <div class="bar-label">${esc(r.label)}${r.highlight ? '<span class="bench-tag">Benchmark</span>' : ''}</div>
      ${r.value == null
        ? `<div class="bar-missing">${esc(r.sub || emptyText)}</div>`
        : `<div class="bar-track"><span class="bar-fill" style="width:${w}%;background:${r.color || 'var(--accent)'}"></span></div>
           <div class="bar-value">${esc(r.display ?? format(r.value))}${r.sub ? `<span class="bar-sub">${esc(r.sub)}</span>` : ''}</div>`}
    </div>`;
  }).join('');
  return `<div class="chart chart-bar" role="list" aria-label="${esc(ariaLabel)}">${items}</div>`;
}

// Line chart with optional log x-axis and step interpolation.
// series: [{name, color, dashed, width, points:[[x,y],...]}]
export function lineChart(series, { width = 720, height = 300, xLog = false, step = false, xFormat = String, yFormat = String,
  ariaLabel = 'Line chart', xTicks = null, yMin = 0 } = {}) {
  const m = { t: 16, r: 16, b: 34, l: 64 };
  const all = series.flatMap((s) => s.points);
  if (!all.length) return '';
  let x0 = Math.min(...all.map((p) => p[0])), x1 = Math.max(...all.map((p) => p[0]));
  if (x0 === x1) { x0 = xLog ? x0 / 2 : x0 - 1; x1 = xLog ? x1 * 2 : x1 + 1; }
  const yMaxRaw = Math.max(...all.map((p) => p[1]));
  const y1 = niceMax(yMaxRaw * 1.05), y0 = yMin;
  const W = width - m.l - m.r, H = height - m.t - m.b;
  const fx = (x) => m.l + (xLog ? (Math.log(x) - Math.log(x0)) / (Math.log(x1) - Math.log(x0)) : (x - x0) / (x1 - x0)) * W;
  const fy = (y) => m.t + H - ((y - y0) / (y1 - y0)) * H;
  const yt = [0, 0.25, 0.5, 0.75, 1].map((f) => y0 + (y1 - y0) * f);
  let xt = xTicks;
  if (!xt) {
    xt = xLog ? [] : [0, 0.25, 0.5, 0.75, 1].map((f) => x0 + (x1 - x0) * f);
    if (xLog) for (let e = Math.ceil(Math.log10(x0)); e <= Math.floor(Math.log10(x1)); e++) xt.push(Math.pow(10, e));
  }
  const grid = yt.map((v) => `<line x1="${m.l}" x2="${width - m.r}" y1="${fy(v)}" y2="${fy(v)}" class="grid"/><text x="${m.l - 8}" y="${fy(v) + 4}" class="tick" text-anchor="end">${esc(yFormat(v))}</text>`).join('')
    + xt.filter((v) => v >= x0 && v <= x1).map((v) => `<text x="${fx(v)}" y="${height - 12}" class="tick" text-anchor="middle">${esc(xFormat(v))}</text>`).join('');
  const paths = series.map((s, i) => {
    const pts = [...s.points].sort((a, b) => a[0] - b[0]);
    let d = '';
    pts.forEach((p, j) => {
      const X = fx(p[0]), Y = fy(p[1]);
      if (j === 0) d += `M${X},${Y}`;
      else if (step) d += `H${X}V${Y}`;
      else d += `L${X},${Y}`;
    });
    if (step && pts.length) d += `H${fx(x1)}`;
    const color = s.color || SERIES[i % SERIES.length];
    const dots = pts.length <= 24 ? pts.map((p) => `<circle cx="${fx(p[0])}" cy="${fy(p[1])}" r="3.5" fill="${color}"><title>${esc(s.name)}: ${esc(xFormat(p[0]))} → ${esc(yFormat(p[1]))}</title></circle>`).join('') : '';
    return `<path d="${d}" fill="none" stroke="${color}" stroke-width="${s.width || 2}" ${s.dashed ? 'stroke-dasharray="5 4"' : ''} class="line"/>${dots}`;
  }).join('');
  const data = esc(JSON.stringify({ x0, x1, xLog, m, W, series: series.map((s, i) => ({ name: s.name, color: s.color || SERIES[i % SERIES.length], points: [...s.points].sort((a, b) => a[0] - b[0]) })) }));
  return `<div class="chart-wrap"><svg class="chart chart-line" role="img" aria-label="${esc(ariaLabel)}" viewBox="0 0 ${width} ${height}" data-chart="${data}">
    ${grid}<line x1="${m.l}" x2="${m.l}" y1="${m.t}" y2="${m.t + H}" class="axis"/>${paths}
    <line class="hover-rule" x1="0" x2="0" y1="${m.t}" y2="${m.t + H}" style="display:none"/></svg><div class="chart-tip" hidden></div></div>`;
}

export function attachHover(root, { xFormat = String, yFormat = String } = {}) {
  root.querySelectorAll('svg.chart-line[data-chart]').forEach((svg) => {
    const cfg = JSON.parse(svg.getAttribute('data-chart'));
    const tip = svg.parentElement.querySelector('.chart-tip');
    const rule = svg.querySelector('.hover-rule');
    const inv = (px) => {
      const f = (px - cfg.m.l) / cfg.W;
      return cfg.xLog ? Math.exp(Math.log(cfg.x0) + f * (Math.log(cfg.x1) - Math.log(cfg.x0))) : cfg.x0 + f * (cfg.x1 - cfg.x0);
    };
    const near = (pts, x) => pts.reduce((best, p) => (Math.abs(p[0] - x) < Math.abs(best[0] - x) ? p : best), pts[0]);
    const move = (ev) => {
      const r = svg.getBoundingClientRect();
      const vbW = svg.viewBox.baseVal.width;
      const px = ((ev.clientX - r.left) / r.width) * vbW;
      if (px < cfg.m.l || px > cfg.m.l + cfg.W) { tip.hidden = true; rule.style.display = 'none'; return; }
      const x = inv(px);
      rule.setAttribute('x1', px); rule.setAttribute('x2', px); rule.style.display = '';
      const rows = cfg.series.map((s) => { const p = near(s.points, x); return `<div><i style="background:${s.color}"></i>${esc(s.name)} <b>${esc(yFormat(p[1]))}</b></div>`; }).join('');
      tip.innerHTML = `<div class="tip-x">${esc(xFormat(near(cfg.series[0].points, x)[0]))}</div>${rows}`;
      tip.hidden = false;
      const left = ((ev.clientX - r.left) / r.width) * 100;
      tip.style.left = left > 60 ? '' : `calc(${left}% + 12px)`;
      tip.style.right = left > 60 ? `calc(${100 - left}% + 12px)` : '';
    };
    svg.addEventListener('mousemove', move);
    svg.addEventListener('mouseleave', () => { tip.hidden = true; rule.style.display = 'none'; });
  });
}

export function legend(series) {
  return `<ul class="legend">${series.map((s, i) => `<li><i style="background:${s.color || SERIES[i % SERIES.length]}${s.dashed ? ';opacity:.6' : ''}"></i>${esc(s.name)}</li>`).join('')}</ul>`;
}
