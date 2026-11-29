// Pricing Radar dashboard — hash router + views. Works under any sub-path (all URLs relative).
import { computeFee, selectRule, capThreshold } from './fees.js';
import { barChart, lineChart, legend, attachHover, SERIES } from './charts.js';
import { renderSimulator, defaultSim } from './simulator.js';
import { esc, money, compact, pct, int, fmtDate, ago, badge, VERIFY, STATUS, toCSV, download, md, store, METHOD_LABEL, NET_LABEL, CAT_LABEL, flagBadges } from './util.js';

const FILES = ['meta', 'providers', 'pricing', 'events', 'discrepancies', 'failures', 'runs', 'insights', 'history', 'sources', 'briefs', 'daily', 'test_alerts', 'severity'];
const ctx = { benchmark: null, sim: null };
const $main = document.getElementById('main');

async function load() {
  const res = await Promise.all(FILES.map((f) => fetch(`./data/${f}.json`, { cache: 'no-cache' }).then((r) => { if (!r.ok) throw new Error(`${f}.json: HTTP ${r.status}`); return r.json(); })));
  FILES.forEach((f, i) => { ctx[f] = res[i]; });
  ctx.byId = Object.fromEntries(ctx.providers.map((p) => [p.id, p]));
  const saved = store.get('pr-benchmark');
  ctx.benchmark = saved && ctx.byId[saved] ? saved : ctx.meta.default_benchmark;
}

const name = (id) => ctx.byId[id]?.name || id;
const short = (id) => ctx.byId[id]?.short_name || id;
const color = (id) => SERIES[ctx.providers.findIndex((p) => p.id === id) % SERIES.length];
const srcLink = (url, label) => url ? `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(label || new URL(url).hostname.replace('www.', ''))}</a>` : '—';
const valText = (v) => v?.text || (v?.status ? STATUS[v.status]?.[0] : '') || '—';
const sevBadge = (s) => `<span class="badge ${s === 'high' || s === 'critical' ? 'b-bad' : s === 'medium' ? 'b-warn' : 'b-neutral'}">${esc(s)}</span>`;
const empty = (title, body) => `<div class="empty"><h3>${esc(title)}</h3><p>${body}</p></div>`;
const head = (eyebrow, title, lede, extra = '') => `<header class="page-head"><div class="eyebrow">${esc(eyebrow)}</div><h1>${title}</h1>${lede ? `<p class="lede">${lede}</p>` : ''}${extra}</header>`;

function setBenchmark(id) {
  ctx.benchmark = id;
  store.set('pr-benchmark', id);
  document.getElementById('benchmark').value = id;
  route();
}

// ---------------------------------------------------------------------------------------
// A. Market overview
function overview() {
  const m = ctx.meta;
  const ls = m.last_successful_scan;
  const firstRun = ctx.runs[0]?.started_at;
  const amounts = [2500, 10000, 50000, 250000, 1000000];
  ctx.ovAmt = ctx.ovAmt || 50000;
  const sched = ctx.pricing.schedules;
  const rows = Object.values(sched).map((s) => {
    const r = selectRule(s, 'local_card');
    if (!r) return { label: s.name, value: null, sub: s.status === 'unverified' ? 'Pricing not verified — source blocks automated access' : 'No local card rate published' };
    const f = computeFee(r, ctx.ovAmt);
    return { label: s.name, value: f.fee_pre_vat, display: money(f.fee_pre_vat, 'NGN', 2), sub: `${pct(f.effective_pct, 2)} · ${r.text}${f.flags.includes('cap_not_disclosed') ? ' · cap not disclosed' : ''}`,
      highlight: s.provider_id === ctx.benchmark, color: color(s.provider_id) };
  }).sort((a, b) => (a.value ?? Infinity) - (b.value ?? Infinity));
  const ev = ctx.events.slice(-5).reverse();
  const disc = ctx.discrepancies.filter((d) => d.active);
  const ins = ctx.insights.filter((i) => i.priority === 1).slice(0, 3);
  return `<section class="view">
    ${head('A · Market Overview', 'Nigerian payment gateway pricing, <em>verified at source</em>.',
      'Pricing Radar monitors official pricing, documentation and product pages for six Nigerian payment gateways every morning, records what changed, and turns it into evidence-backed commercial intelligence.',
      `<div class="meta-row"><span>Last successful scan <b>${fmtDate(ls?.started_at, true)}</b> (${ago(ls?.started_at)})</span><span>Next scan <b>${fmtDate(m.next_runs.daily, true)}</b></span><span>Data mode <b>${esc(m.data_mode)}</b></span><span>Benchmark <b>${esc(name(ctx.benchmark))}</b></span></div>`)}
    <div class="kpis" role="list">
      <div class="kpi" role="listitem"><div class="k">Providers</div><div class="v">${m.provider_count}</div><div class="s">${m.providers_priced.length} with verified pricing</div></div>
      <div class="kpi" role="listitem"><div class="k">Official sources</div><div class="v">${m.source_count}</div><div class="s">${m.sources_ok} retrieved on last scan</div></div>
      <div class="kpi" role="listitem"><div class="k">Observations</div><div class="v">${int(m.observation_count)}</div><div class="s">each with source &amp; evidence</div></div>
      <div class="kpi" role="listitem"><div class="k">Verified changes</div><div class="v">${m.event_count}</div><div class="s">since ${fmtDate(firstRun)}</div></div>
      <div class="kpi" role="listitem"><div class="k">Discrepancies</div><div class="v">${m.active_discrepancies}</div><div class="s">official sources disagree</div></div>
    </div>
    <div class="grid g-main section">
      <div class="card">
        <div class="card-head"><div><h2>Local card fee per transaction</h2><p>Pre-VAT, published standard pricing, Nigeria (NGN). Caps and fixed fees applied per transaction.</p></div>
          <div class="seg" role="group" aria-label="Transaction amount">${amounts.map((a) => `<button type="button" data-amt="${a}" aria-pressed="${ctx.ovAmt === a}">${compact(a)}</button>`).join('')}</div></div>
        ${barChart(rows, { ariaLabel: `Local card fee on ${money(ctx.ovAmt)} by provider` })}
        <p class="footnote">Interswitch Payment Gateways: provider-supplied, authorised reference data. Others: automated extraction from official public sources. <a href="#/simulator">Model your own scenario →</a></p>
      </div>
      <div class="grid" style="align-content:start">
        <div class="card"><h3>Recent market developments</h3>
          ${ev.length ? `<ul class="timeline" style="margin-top:12px">${ev.map((e) => `<li><time>${fmtDate(e.observed_at)}</time><div><b>${esc(short(e.provider_id))}</b> — ${esc(e.label)}: ${esc(valText(e.previous_value))} → ${esc(valText(e.new_value))} ${sevBadge(e.severity)}</div></li>`).join('')}</ul>`
            : `<p class="muted" style="margin-top:8px">No verified pricing changes yet. Monitoring began ${fmtDate(firstRun)}; a first observation establishes a baseline and is never reported as a change.</p>`}
          ${disc.length ? `<hr class="rule" style="margin:14px 0"><p class="small"><b>${disc.length} source discrepancies under review</b></p><ul class="small" style="padding-left:18px;margin:0">${disc.slice(0, 4).map((d) => `<li>${esc(d.title)}</li>`).join('')}</ul><p class="small" style="margin-top:8px"><a href="#/alerts/discrepancies">Review discrepancies →</a></p>` : ''}
        </div>
        <div class="card"><h3>Coverage</h3>
          <div class="table-wrap" style="margin-top:10px;border:0"><table><tbody>${ctx.providers.map((p) => `<tr><td>${esc(p.name)}</td><td>${p.status === 'approved_baseline' ? badge(VERIFY, 'provider_supplied_authorised') : p.status === 'public_observation' ? badge(VERIFY, 'automated_extraction') : badge(VERIFY, 'manual_verification_required')}</td></tr>`).join('')}</tbody></table></div></div>
      </div>
    </div>
    <div class="section"><div class="card-head"><div><h2>Key commercial insights</h2><p>Rules-based, evidence-linked. Facts, estimates and hypotheses are labelled separately.</p></div><a class="btn" href="#/intelligence">All intelligence →</a></div>
      <div class="grid g3">${ins.map((i) => `<article class="card"><span class="badge ${i.kind === 'discrepancy' ? 'b-warn' : 'b-ok'}">${esc(i.kind)}</span><h3 style="margin-top:10px">${esc(i.title)}</h3><p class="muted small" style="margin-top:6px">${esc(i.what)}</p><p class="small">Confidence: <b>${esc(i.confidence)}</b></p></article>`).join('')}</div></div>
  </section>`;
}
function overviewBind(root) {
  root.querySelectorAll('[data-amt]').forEach((b) => b.addEventListener('click', () => { ctx.ovAmt = +b.dataset.amt; render('overview'); }));
}

// ---------------------------------------------------------------------------------------
// B. Gateway profiles
function obsTable(list, { showCountry = false } = {}) {
  if (!list.length) return '<p class="muted small">None recorded.</p>';
  return `<div class="table-wrap"><table><thead><tr><th>Item</th>${showCountry ? '<th>Country · currency</th>' : ''}<th>Value</th><th>Source</th><th>Verification</th><th>Last confirmed</th></tr></thead><tbody>
    ${list.map((o) => `<tr><td><b>${esc(o.label)}</b><span class="cell-sub">${esc([o.method !== 'all' && o.method !== 'na' ? o.method : '', o.network !== 'any' ? o.network : '', o.card_region !== 'na' ? o.card_region : ''].filter(Boolean).join(' · ').replace(/_/g, ' '))}</span></td>
      ${showCountry ? `<td>${esc(o.country)} · ${esc(o.currency)}</td>` : ''}
      <td>${esc(valText(o.value))}${o.notes && o.verification_status !== 'provider_supplied_authorised' ? `<span class="cell-sub">${esc(o.notes)}</span>` : ''}</td>
      <td class="src">${srcLink(o.source_url, o.source_id)}<span class="cell-sub" title="${esc(o.evidence)}">“${esc((o.evidence || '').slice(0, 110))}${(o.evidence || '').length > 110 ? '…' : ''}”</span></td>
      <td>${badge(VERIFY, o.verification_status)}</td>
      <td class="small">${fmtDate(o.last_confirmed_at || o.observed_at)}${o.stale ? ' <span class="badge b-warn">stale</span>' : ''}</td></tr>`).join('')}
  </tbody></table></div>`;
}
function featureGrid(list) {
  if (!list.length) return '<p class="muted small">None recorded in monitored sources.</p>';
  return `<div class="feature-list">${list.map((o) => `<div class="feature" title="${esc(o.evidence)}"><b>${esc(o.label)}</b>${badge(STATUS, o.value.status)} <span class="src">${srcLink(o.source_url, o.source_id)} · ${esc(VERIFY[o.verification_status]?.[0] || '')}</span></div>`).join('')}</div>`;
}
function dedupeFeatures(list) {
  const by = {};
  list.forEach((o) => { const k = o.metric; if (!by[k] || (o.verification_status === 'provider_supplied_authorised')) by[k] = o; });
  return Object.values(by).sort((a, b) => a.label.localeCompare(b.label));
}
function profiles(id) {
  const p = ctx.byId[id] || ctx.byId[ctx.benchmark] || ctx.providers[0];
  const sch = ctx.pricing.schedules[p.id];
  const ng = p.observations.filter((o) => o.country === 'NG' || o.country === 'GLOBAL');
  const other = p.observations.filter((o) => o.country !== 'NG' && o.country !== 'GLOBAL');
  const cats = ['collection_fee', 'collection_surcharge', 'payout_fee', 'other_fee', 'settlement', 'platform_fee', 'tax', 'claim'];
  const disc = ctx.discrepancies.filter((d) => d.provider_id === p.id && d.active);
  const statusBadge = p.status === 'approved_baseline' ? badge(VERIFY, 'provider_supplied_authorised') : p.status === 'public_observation' ? badge(VERIFY, 'automated_extraction') : badge(VERIFY, 'manual_verification_required');
  return `<section class="view">
    ${head('B · Gateway Profiles', esc(p.name), '', `<div class="meta-row"><span>${statusBadge}</span><span>Product <b>${esc(p.product)}</b></span><span>${srcLink(p.website, 'Official website')}</span></div>`)}
    <nav class="provider-tabs" aria-label="Providers">${ctx.providers.map((x) => `<a href="#/profiles/${x.id}" ${x.id === p.id ? 'aria-current="page"' : ''}>${esc(x.short_name)}</a>`).join('')}</nav>
    ${p.status === 'approved_baseline' ? `<div class="notice">Pricing for ${esc(p.name)} uses <b>provider-supplied, authorised reference data</b>. It was not independently measured or extracted from a public website. Automated public observations are shown separately below; differences are raised as source discrepancies and never replace the baseline.</div>` : ''}
    ${p.status === 'unverified' ? `<div class="notice warn">${esc(p.name)}'s official pricing sources block automated clients with a bot challenge. Pricing Radar does not bypass such protections. Pricing remains <b>unverified</b> until a manual verification record is added; ${esc(p.short_name)} is excluded from cost estimates.</div>` : ''}
    ${disc.length && p.status !== 'approved_baseline' ? `<div class="notice warn" style="margin-top:12px"><b>${disc.length} source discrepanc${disc.length > 1 ? 'ies' : 'y'} under review.</b> ${disc.map((d) => esc(d.title)).join(' · ')} <a href="#/alerts/discrepancies">Details →</a></div>` : ''}
    <div class="section"><h2>Pricing used for benchmarking</h2>
      ${sch.rules.length ? `<div class="table-wrap"><table class="rules-table"><thead><tr><th>Method</th><th>Applies to</th><th>Rule</th><th class="num">Cap</th><th>VAT</th><th>Source</th></tr></thead><tbody>
      ${sch.rules.map((r) => `<tr><td><b>${esc(METHOD_LABEL[r.method])}</b></td><td class="small">${r.networks.length ? r.networks.map((n) => NET_LABEL[n] || n).join(', ') + ' · ' : ''}${esc(r.txn_currency === 'any' ? 'any currency' : r.txn_currency)}</td>
        <td>${esc(r.text)}${r.surcharges.length ? `<span class="cell-sub">+ ${r.surcharges.map((s) => esc(s.label + (s.percent ? ` ${s.percent}%` : '') + (s.fixed ? ` ${money(s.fixed, s.fixed_currency, 2)}` : ''))).join('; ')}</span>` : ''}${r.notes && r.verification_status !== 'provider_supplied_authorised' ? `<span class="cell-sub">${esc(r.notes)}</span>` : ''}${r.alternatives.length ? `<span class="cell-sub">Other official source: ${r.alternatives.map((a) => esc(a.text)).join('; ')}</span>` : ''}</td>
        <td class="num">${r.cap != null ? money(r.cap, r.cap_currency) : `<span class="muted small">${r.cap_status === 'not_disclosed' ? 'not disclosed' : 'none stated'}</span>`}</td>
        <td class="small">${esc((r.vat.treatment || '').replace(/_/g, ' '))}${r.vat.rate ? ` ${r.vat.rate}%` : ''}</td>
        <td class="src">${srcLink(r.source_url, r.source_id)}<span class="cell-sub">${badge(VERIFY, r.verification_status)}</span></td></tr>`).join('')}</tbody></table></div>
      <p class="footnote">VAT: ${esc(sch.vat.note || '')}</p>` : empty('No verified pricing', 'No official source could be read automatically for this provider. See the manual verification queue below.')}
    </div>
    ${p.baseline.length ? `<div class="section"><h2>Approved baseline <span class="muted" style="font-size:15px">· provider-supplied, authorised</span></h2>${obsTable(p.baseline.filter((o) => !['feature', 'payment_method'].includes(o.category)))}
      <h3 style="margin:18px 0 10px">Capabilities and payment methods (baseline)</h3>${featureGrid(p.baseline.filter((o) => ['feature', 'payment_method'].includes(o.category)))}</div>` : ''}
    <div class="section"><h2>${p.baseline.length ? 'Public observations (automated)' : 'Observations'}</h2>
      ${cats.map((c) => { const l = ng.filter((o) => o.category === c); return l.length ? `<h3 style="margin:18px 0 10px">${esc(CAT_LABEL[c])}</h3>${obsTable(l)}` : ''; }).join('')}
      <h3 style="margin:18px 0 10px">Capabilities</h3>${featureGrid(dedupeFeatures(ng.filter((o) => o.category === 'feature')))}
      <h3 style="margin:18px 0 10px">Payment methods</h3>${featureGrid(dedupeFeatures(ng.filter((o) => o.category === 'payment_method')))}
      <p class="footnote">A capability absent from this list is <b>not verified</b> in monitored sources — not necessarily unavailable.</p>
    </div>
    ${p.manual.length ? `<div class="section"><h2>Manual verification queue</h2>${obsTable(p.manual)}</div>` : ''}
    ${other.length ? `<div class="section"><h2>Other countries <span class="muted" style="font-size:15px">· not used for Nigerian benchmarks</span></h2>${obsTable(other, { showCountry: true })}</div>` : ''}
    <div class="section"><h2>Monitored sources</h2><div class="table-wrap"><table><thead><tr><th>Source</th><th>Type</th><th>Purpose</th><th>Last attempt</th><th>Last success</th><th>Status</th></tr></thead><tbody>
      ${p.sources.map((s) => `<tr><td class="src">${srcLink(s.url, s.source_id)}</td><td class="small">${esc(s.type.replace(/_/g, ' '))}</td><td class="small">${esc(s.purpose || '')}</td><td class="small">${fmtDate(s.last_attempt_at, true)}</td><td class="small">${fmtDate(s.last_success_at, true)}</td>
        <td>${s.last_ok ? '<span class="badge b-ok">Retrieved</span>' : `<span class="badge ${s.last_error_kind === 'blocked_by_bot_protection' ? 'b-warn' : 'b-bad'}">${esc((s.last_error_kind || 'not attempted').replace(/_/g, ' '))}</span>`}</td></tr>`).join('')}</tbody></table></div></div>
  </section>`;
}

// ---------------------------------------------------------------------------------------
// C. Compare
const CMP_ROWS = [
  { group: 'pricing', label: 'Local card', fn: (s) => ruleText(s, 'local_card') },
  { group: 'pricing', label: 'Bank transfer', fn: (s) => ruleText(s, 'bank_transfer') },
  { group: 'pricing', label: 'USSD', fn: (s) => ruleText(s, 'ussd') },
  { group: 'pricing', label: 'Virtual account', fn: (s) => ruleText(s, 'virtual_account') },
  { group: 'pricing', label: 'International Visa / Mastercard', fn: (s) => ruleText(s, 'intl_card', 'visa', 'NGN') },
  { group: 'pricing', label: 'International AMEX', fn: (s) => ruleText(s, 'intl_card', 'amex', 'NGN') },
  { group: 'pricing', label: 'Local card fee cap', fn: (s) => { const r = selectRule(s, 'local_card'); return r ? (r.cap != null ? money(r.cap, r.cap_currency) : r.cap_status === 'not_disclosed' ? 'Not disclosed' : 'None stated') : null; } },
  { group: 'pricing', label: 'VAT treatment', fn: (s) => s.vat.treatment === 'not_disclosed' ? 'Not disclosed' : `VAT ${s.vat.treatment}${s.vat.rate ? ` (${s.vat.rate}%)` : ''}` },
  { group: 'pricing', label: 'Setup / integration fees', fn: (s) => obsVal(s.provider_id, ['setup_fee', 'integration_fee']) },
  { group: 'pricing', label: 'Payout / withdrawal fees', fn: (s) => obsVal(s.provider_id, ['transfer_fee', 'withdrawal_fee'], 'payout_fee') },
  { group: 'settlement', label: 'Settlement to bank', fn: (s) => obsVal(s.provider_id, ['bank_settlement']) },
  { group: 'settlement', label: 'Balance availability', fn: (s) => obsVal(s.provider_id, ['balance_availability']) },
  { group: 'settlement', label: 'USD settlement', fn: (s) => obsVal(s.provider_id, ['feature:usd_settlement']) },
];
function ruleText(s, method, net = null, ccy = 'NGN') { const r = selectRule(s, method, net, ccy); return r ? r.text + (r.surcharges?.length ? ` (+ ${r.surcharges.map((x) => x.label).join(', ')})` : '') : null; }
function allObs(pid) { const p = ctx.byId[pid]; return [...p.baseline, ...p.observations.filter((o) => o.country === 'NG' || o.country === 'GLOBAL'), ...p.manual]; }
function obsVal(pid, metrics, category = null) {
  const l = allObs(pid).filter((o) => metrics.includes(o.metric) && (!category || o.category === category));
  if (!l.length) return null;
  const b = l.find((o) => o.verification_status === 'provider_supplied_authorised') || l.find((o) => o.verification_status !== 'manual_verification_required') || l[0];
  if (b.verification_status === 'manual_verification_required') return 'Unverified';
  if (b.value.tiers) return b.value.tiers.map((t) => `${money(t.fee, t.currency)} (${t.max ? `≤${compact(t.max, t.currency)}` : `>${compact(t.min - 1, t.currency)}`})`).join(', ');
  return [...new Set(l.filter((o) => o.verification_status !== 'manual_verification_required').map((o) => valText(o.value)))].join(' · ');
}
function compare() {
  ctx.cmp = ctx.cmp || { sel: ctx.providers.map((p) => p.id), group: 'all', diff: false };
  const c = ctx.cmp;
  const sel = ctx.providers.filter((p) => c.sel.includes(p.id));
  const sch = ctx.pricing.schedules;
  const feats = {};
  sel.forEach((p) => allObs(p.id).filter((o) => ['feature', 'payment_method'].includes(o.category)).forEach((o) => {
    const k = o.metric; feats[k] = feats[k] || { label: o.label, group: o.category === 'feature' ? 'features' : 'methods', cells: {} };
    const cur = feats[k].cells[p.id];
    if (!cur || o.verification_status === 'provider_supplied_authorised') feats[k].cells[p.id] = o;
  }));
  let rows = CMP_ROWS.map((r) => ({ group: r.group, label: r.label, cells: Object.fromEntries(sel.map((p) => [p.id, r.fn(sch[p.id])])) }));
  rows = rows.concat(Object.values(feats).sort((a, b) => a.label.localeCompare(b.label)).map((f) => ({ group: f.group, label: f.label, feature: true,
    cells: Object.fromEntries(sel.map((p) => [p.id, f.cells[p.id] || null])) })));
  if (c.group !== 'all') rows = rows.filter((r) => r.group === c.group);
  if (c.diff) rows = rows.filter((r) => new Set(sel.map((p) => { const v = r.cells[p.id]; return r.feature ? (v ? v.value.status : 'nv') : v; })).size > 1);
  ctx.cmpRows = { rows, sel };
  const cell = (r, pid) => {
    const v = r.cells[pid];
    if (r.feature) return v ? `<span title="${esc(v.evidence)}">${badge(STATUS, v.value.status)}</span>` : '<span class="badge b-neutral">Not verified</span>';
    return v === null || v === undefined ? '<span class="muted small">Not published</span>' : esc(v);
  };
  return `<section class="view">
    ${head('C · Compare Gateways', 'Side by side, like for like.', 'Select any two or more providers. Missing information is shown as <i>not published</i> or <i>not verified</i> — never as zero or unavailable.')}
    <div class="card"><div class="form">
      <fieldset><legend class="field"><span>Providers</span></legend>${ctx.providers.map((p) => `<label class="check"><input type="checkbox" data-sel="${p.id}" ${c.sel.includes(p.id) ? 'checked' : ''}> ${esc(p.name)}</label>`).join('')}</fieldset>
      <div class="btn-row" style="align-items:center;justify-content:space-between">
        <div class="seg" role="group" aria-label="Filter rows">${[['all', 'All'], ['pricing', 'Pricing'], ['settlement', 'Settlement'], ['features', 'Capabilities'], ['methods', 'Payment methods']].map(([k, v]) => `<button type="button" data-grp="${k}" aria-pressed="${c.group === k}">${v}</button>`).join('')}</div>
        <div class="btn-row" style="align-items:center"><label class="check"><input type="checkbox" id="onlyDiff" ${c.diff ? 'checked' : ''}> Only rows that differ</label><button class="btn" type="button" id="cmpCsv">Export CSV</button></div>
      </div></div></div>
    <div class="section">${sel.length < 2 ? empty('Select at least two providers', 'Choose two or more providers above to compare them.') : rows.length ? `<div class="table-wrap"><table id="cmpTable"><thead><tr><th>Item</th>${sel.map((p) => `<th class="${p.id === ctx.benchmark ? 'is-bench' : ''}">${esc(p.short_name)}${p.id === ctx.benchmark ? ' ·&nbsp;benchmark' : ''}</th>`).join('')}</tr></thead>
      <tbody>${rows.map((r) => `<tr><td><b>${esc(r.label)}</b><span class="cell-sub">${esc(r.group)}</span></td>${sel.map((p) => `<td>${cell(r, p.id)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`
      : empty('No differing rows', 'All selected providers match on the rows in this filter.')}
    <p class="footnote">Feature status reflects what monitored official sources state. “Not verified” means no monitored source confirms the capability either way.</p></div>
  </section>`;
}
function compareBind(root) {
  const c = ctx.cmp;
  root.querySelectorAll('[data-sel]').forEach((el) => el.addEventListener('change', () => { c.sel = [...root.querySelectorAll('[data-sel]:checked')].map((x) => x.dataset.sel); render('compare'); }));
  root.querySelectorAll('[data-grp]').forEach((el) => el.addEventListener('click', () => { c.group = el.dataset.grp; render('compare'); }));
  root.querySelector('#onlyDiff').addEventListener('change', (e) => { c.diff = e.target.checked; render('compare'); });
  root.querySelector('#cmpCsv').addEventListener('click', () => {
    const { rows, sel } = ctx.cmpRows;
    const out = [['item', 'group', ...sel.map((p) => p.name)]].concat(rows.map((r) => [r.label, r.group, ...sel.map((p) => { const v = r.cells[p.id]; return r.feature ? (v ? v.value.status : 'not_verified') : (v ?? 'not_published'); })]));
    download('pricing-radar-comparison.csv', toCSV(out), 'text/csv');
  });
}

// ---------------------------------------------------------------------------------------
// E. Market intelligence
function insightCard(i) {
  const list = (a) => `<ul>${a.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>`;
  return `<article class="card insight" data-kind="${esc(i.kind)}">
    <div class="btn-row" style="gap:6px"><span class="badge ${i.kind === 'change' ? 'b-bad' : i.kind === 'discrepancy' ? 'b-warn' : i.kind === 'coverage' ? 'b-neutral' : 'b-ok'}">${esc(i.kind)}</span><span class="badge b-neutral">Priority ${i.priority}</span><span class="badge b-base">Confidence: ${esc(i.confidence)}</span>${i.severity ? sevBadge(i.severity) : ''}</div>
    <h3>${esc(i.title)}</h3><p class="what">${esc(i.what)}</p>
    ${i.facts.length ? `<div class="stmt fact"><h4>Verified facts</h4>${list(i.facts)}</div>` : ''}
    ${i.estimates.length ? `<div class="stmt est"><h4>Mathematical estimates</h4>${list(i.estimates)}</div>` : ''}
    ${i.hypotheses.length ? `<div class="stmt hyp"><h4>Strategic hypotheses — to test, not conclusions</h4>${list(i.hypotheses)}</div>` : ''}
    <details class="more"><summary>Commercial implications, questions and actions</summary>
      <dl class="kv" style="margin-top:10px">
        ${i.why_it_matters ? `<dt>Why it matters</dt><dd>${esc(i.why_it_matters)}</dd>` : ''}
        ${i.segments.length ? `<dt>Merchant segments</dt><dd>${i.segments.map((s) => `<span class="chip">${esc(s)}</span>`).join('')}</dd>` : ''}
        ${i.acquisition ? `<dt>Acquisition</dt><dd>${esc(i.acquisition)}</dd>` : ''}
        ${i.retention ? `<dt>Retention</dt><dd>${esc(i.retention)}</dd>` : ''}
        ${i.positioning ? `<dt>Positioning</dt><dd>${esc(i.positioning)}</dd>` : ''}
        ${i.questions.length ? `<dt>Questions to investigate</dt><dd>${list(i.questions)}</dd>` : ''}
        ${i.actions.length ? `<dt>Recommended actions</dt><dd>${list(i.actions)}</dd>` : ''}
        ${i.evidence.length ? `<dt>Evidence</dt><dd>${i.evidence.map((e) => `<div class="src">${srcLink(e.url, e.label)} — “${esc((e.text || '').slice(0, 160))}”</div>`).join('')}</dd>` : ''}
      </dl></details></article>`;
}
function benchmarkPanel() {
  const B = ctx.benchmark, S = ctx.pricing.schedules, fx = { 'USD/NGN': ctx.pricing.fx_default.rate };
  const scen = [['local_card', null, 'NGN', 5000], ['local_card', null, 'NGN', 50000], ['local_card', null, 'NGN', 500000], ['bank_transfer', null, 'NGN', 50000], ['intl_card', 'visa', 'USD', 100]];
  const rows = scen.map(([m, n, c, a]) => {
    const vals = Object.values(S).map((s) => { const r = selectRule(s, m, n, c); if (!r) return null; try { const f = computeFee(r, a, { txnCurrency: c, fx, issuerRegion: 'non_us' }); return { id: s.provider_id, fee: f.fee_pre_vat, flags: f.flags }; } catch { return null; } }).filter(Boolean);
    const b = vals.find((v) => v.id === B);
    return { m, n, c, a, vals, b };
  });
  return `<div class="card"><div class="card-head"><div><h2>Benchmark position: ${esc(name(B))}</h2><p>Same criteria for every provider. Pre-VAT, published standard pricing, non-US-issued cards for international. Change the benchmark in the sidebar.</p></div></div>
    <div class="table-wrap"><table><thead><tr><th>Scenario</th><th class="num">${esc(short(B))} fee</th><th>Lower than benchmark</th><th>Higher than benchmark</th><th>Equal</th></tr></thead><tbody>
    ${rows.map((r) => { const others = r.vals.filter((v) => v.id !== B); const f = (l) => l.map((v) => `<span class="chip">${esc(short(v.id))} ${money(v.fee, r.c, 2)}${v.flags.includes('cap_not_disclosed') ? '*' : ''}</span>`).join('') || '<span class="muted small">—</span>';
      return `<tr><td><b>${esc(METHOD_LABEL[r.m])}${r.n ? ` · ${NET_LABEL[r.n]}` : ''}</b><span class="cell-sub">${money(r.a, r.c)} per transaction</span></td><td class="num">${r.b ? money(r.b.fee, r.c, 2) : '<span class="muted">not priced</span>'}</td>
        <td>${r.b ? f(others.filter((v) => v.fee < r.b.fee - 0.005)) : '—'}</td><td>${r.b ? f(others.filter((v) => v.fee > r.b.fee + 0.005)) : '—'}</td><td>${r.b ? f(others.filter((v) => Math.abs(v.fee - r.b.fee) <= 0.005)) : '—'}</td></tr>`; }).join('')}
    </tbody></table></div><p class="footnote">* cap not disclosed in the source; uncapped estimate. International fixed fees in NGN converted at the illustrative FX assumption of NGN ${int(ctx.pricing.fx_default.rate)} per USD.</p></div>`;
}
function intelligence() {
  ctx.insF = ctx.insF || 'all';
  const evs = [...ctx.events].sort((a, b) => ({ critical: 4, high: 3, medium: 2, low: 1, info: 0 }[b.severity] - { critical: 4, high: 3, medium: 2, low: 1, info: 0 }[a.severity]) || b.observed_at.localeCompare(a.observed_at));
  const list = ctx.insights.filter((i) => ctx.insF === 'all' || i.kind === ctx.insF).sort((a, b) => a.priority - b.priority);
  return `<section class="view">
    ${head('E · Market Intelligence', 'Evidence first. Then implications.', 'Rules-based commercial intelligence generated from verified observations — no paid AI. Verified facts, mathematical estimates and strategic hypotheses are always labelled separately. Pricing Radar never infers merchant behaviour, market share or competitor intent, and never recommends coordinating prices.')}
    ${benchmarkPanel()}
    <div class="section"><h2>Prioritised market changes</h2>${evs.length ? `<div class="table-wrap"><table><thead><tr><th>Severity</th><th>Provider</th><th>Change</th><th>Observed</th><th>Source</th></tr></thead><tbody>${evs.map((e) => `<tr><td>${sevBadge(e.severity)}</td><td>${esc(name(e.provider_id))}</td><td>${esc(e.label)}: ${esc(valText(e.previous_value))} → ${esc(valText(e.new_value))}</td><td class="small">${fmtDate(e.observed_at)}</td><td class="src">${srcLink(e.source_url, e.source_id)}</td></tr>`).join('')}</tbody></table></div>`
      : empty('No verified market changes yet', `Pricing Radar has been monitoring since ${fmtDate(ctx.runs[0]?.started_at)}. The insights below are baseline insights derived from current published pricing.`)}</div>
    <div class="section"><div class="card-head"><h2>Insights</h2><div class="seg" role="group" aria-label="Filter insights">${[['all', 'All'], ['change', 'Changes'], ['baseline', 'Baseline'], ['discrepancy', 'Discrepancies'], ['coverage', 'Coverage']].map(([k, v]) => `<button type="button" data-insf="${k}" aria-pressed="${ctx.insF === k}">${v}</button>`).join('')}</div></div>
      <div class="grid">${list.map(insightCard).join('') || empty('No insights in this filter', 'Try another filter.')}</div></div>
  </section>`;
}

// ---------------------------------------------------------------------------------------
// F. Pricing history
function history() {
  const series = ctx.history.filter((h) => h.points.some((p) => p.percent != null || p.fixed != null || p.days != null));
  ctx.histKey = ctx.histKey && series.find((s) => s.key === ctx.histKey) ? ctx.histKey : series[0]?.key;
  const s = series.find((x) => x.key === ctx.histKey);
  const fieldOf = (s) => (s.points.some((p) => p.percent != null) ? 'percent' : s.points.some((p) => p.fixed != null) ? 'fixed' : 'days');
  let chart = '';
  if (s) {
    const f = fieldOf(s);
    const pts = s.points.filter((p) => p[f] != null);
    const distinct = new Set(pts.map((p) => JSON.stringify([p.percent, p.fixed, p.cap, p.fixed_waived_below, p.days])));
    chart = pts.length >= 2 && distinct.size >= 2
      ? lineChart([{ name: s.label, color: color(s.provider_id), points: pts.map((p) => [new Date(p.observed_at).getTime(), p[f]]) }], { step: true, xFormat: (v) => fmtDate(new Date(v).toISOString()), yFormat: (v) => f === 'percent' ? pct(v, 2) : f === 'days' ? `${v} d` : money(v, s.currency === 'USD' ? 'USD' : 'NGN', 2), ariaLabel: `History of ${s.label}`, yMin: 0 })
      : empty('Not enough history to chart yet', `This series has ${pts.length} distinct observation${pts.length === 1 ? '' : 's'}. Its baseline was established on <b>${fmtDate(pts[0]?.observed_at)}</b> at <b>${esc(pts[0]?.text || '')}</b>. A chart appears once a second, different value is observed — Pricing Radar never draws decorative history.`);
  }
  const evs = [...ctx.events].reverse();
  return `<section class="view">
    ${head('F · Pricing History', 'What actually changed, and when.', 'Every distinct observed value per like-for-like series (same source, product, country, currency and payment method). Re-confirmations of an unchanged value are counted, not duplicated.')}
    <div class="card"><div class="card-head"><div><h3>Series</h3><p>Fee and settlement series tracked since monitoring began.</p></div>
      <label class="field" style="min-width:min(100%,420px)"><span>Choose a series</span><select id="histSel">${series.map((x) => `<option value="${esc(x.key)}" ${x.key === ctx.histKey ? 'selected' : ''}>${esc(short(x.provider_id))} — ${esc(x.label)} (${esc(x.country)}, ${esc(x.currency)}) · ${esc(x.source_id)}</option>`).join('')}</select></label></div>
      ${chart || empty('No series yet', 'Run the monitoring workflow to establish baselines.')}</div>
    <div class="section"><h2>Timeline of observed changes</h2>${evs.length ? `<ul class="timeline">${evs.map((e) => `<li><time>${fmtDate(e.observed_at, true)}</time><div><b>${esc(name(e.provider_id))}</b> — ${esc(e.label)}: ${esc(valText(e.previous_value))} → ${esc(valText(e.new_value))} ${sevBadge(e.severity)} <span class="src">${srcLink(e.source_url, e.source_id)}</span></div></li>`).join('')}</ul>`
      : empty('No observed changes yet', `Monitoring began on ${fmtDate(ctx.runs[0]?.started_at)}. Every value recorded so far is a baseline. Genuine changes will appear here with before/after values and source evidence.`)}</div>
    <div class="section"><h2>Monitoring runs</h2>${runsTable(ctx.runs.slice(-20).reverse())}</div>
  </section>`;
}
function runsTable(runs) {
  if (!runs.length) return empty('No runs yet', 'The daily workflow has not run.');
  return `<div class="table-wrap"><table><thead><tr><th>Run</th><th>Mode</th><th>Status</th><th class="num">Sources</th><th class="num">Observations</th><th class="num">New baselines</th><th class="num">Unchanged</th><th class="num">Changes</th></tr></thead><tbody>
    ${runs.map((r) => `<tr><td class="small">${fmtDate(r.started_at, true)}<span class="cell-sub mono">${esc(r.scan_id)}</span></td><td>${esc(r.mode)}</td><td><span class="badge ${r.status === 'success' ? 'b-ok' : r.status === 'partial' ? 'b-warn' : 'b-bad'}">${esc(r.status)}</span></td>
      <td class="num">${r.successful_sources ?? 0}/${r.attempted_sources ?? 0}</td><td class="num">${r.observations ?? 0}</td><td class="num">${r.baselines_established ?? 0}</td><td class="num">${r.unchanged ?? 0}</td><td class="num">${r.changed ?? 0}</td></tr>`).join('')}</tbody></table></div>`;
}

// ---------------------------------------------------------------------------------------
// G. Alerts
function eventCard(e, test = false) {
  return `<article class="card" style="${test ? 'border-style:dashed' : ''}"><div class="btn-row" style="gap:6px">${test ? '<span class="badge b-test">TEST</span>' : ''}${sevBadge(e.severity)}<span class="badge b-neutral">${esc(e.category.replace(/_/g, ' '))}</span></div>
    <h3 style="margin-top:10px">${esc(name(e.provider_id))} — ${esc(e.label)}</h3>
    <dl class="kv" style="margin-top:10px"><dt>Affected method</dt><dd>${esc([e.method, e.card_region, e.network].filter((x) => x && x !== 'na' && x !== 'any').join(' · ').replace(/_/g, ' '))} (${esc(e.country)}, ${esc(e.currency)})</dd>
      <dt>Previous</dt><dd>${esc(valText(e.previous_value))} <span class="muted small">(${fmtDate(e.previous_observed_at)})</span></dd><dt>New</dt><dd><b>${esc(valText(e.new_value))}</b> <span class="muted small">(${fmtDate(e.observed_at)})</span></dd>
      <dt>Changes</dt><dd>${e.changes.map((c) => `<span class="chip">${esc(c.field)}: ${esc(c.previous)} → ${esc(c.new)}${c.absolute_change != null ? ` (${c.absolute_change > 0 ? '+' : ''}${c.absolute_change}${c.relative_change_pct != null ? `, ${c.relative_change_pct > 0 ? '+' : ''}${c.relative_change_pct}%` : ''})` : ''}</span>`).join('')}</dd>
      <dt>Evidence</dt><dd class="src">${srcLink(e.source_url, e.source_id)} — “${esc(e.evidence)}”</dd>
      ${e.impact_estimate ? `<dt>Merchant impact (estimate)</dt><dd>${e.impact_estimate.rows.map((r) => `<div class="small">${esc(r.scenario)}: ${money(r.fee_before, 'NGN', 2)} → ${money(r.fee_after, 'NGN', 2)} per txn; <b>${r.monthly_change >= 0 ? '+' : ''}${money(r.monthly_change)}</b> / month on ${int(r.monthly_count)} txns</div>`).join('')}<div class="cell-sub">${esc(e.impact_estimate.basis)}</div></dd>` : ''}
      ${e.insight ? `<dt>Recommended actions</dt><dd><ul style="margin:0;padding-left:18px">${e.insight.actions.map((a) => `<li>${esc(a)}</li>`).join('')}</ul></dd>` : ''}
    </dl></article>`;
}
function alerts(tab) {
  tab = ['changes', 'discrepancies', 'failures', 'test'].includes(tab) ? tab : 'changes';
  const fails = ctx.sources.filter((s) => s.last_ok === false);
  const recentFail = ctx.failures.slice(-40).reverse();
  let body = '';
  if (tab === 'changes') body = ctx.events.length ? `<div class="grid">${[...ctx.events].reverse().map((e) => eventCard(e)).join('')}</div>` : empty('No live pricing alerts', 'No verified material change has been detected. When one is, a GitHub Issue is opened automatically (and emailed to repository watchers) and it appears here.');
  const discShown = ctx.discrepancies.filter((d) => !d.superseded_by);
  if (tab === 'discrepancies') body = discShown.length ? `<div class="grid">${discShown.map((d) => `<article class="card"><div class="btn-row" style="gap:6px"><span class="badge ${d.active ? 'b-warn' : 'b-neutral'}">${d.active ? 'Open · review required' : 'No longer observed'}</span><span class="badge b-neutral">${esc(d.kind.replace(/_/g, ' '))}</span></div>
      <h3 style="margin-top:10px">${esc(name(d.provider_id))} — ${esc(d.title)}</h3><p class="muted" style="margin-top:6px">${esc(d.description)}</p>
      <div class="table-wrap"><table><thead><tr><th>Source</th><th>States</th><th>Evidence</th></tr></thead><tbody>${d.sources.map((s) => `<tr><td class="src">${srcLink(s.url, s.source_id)}${s.source_id === d.preferred_source ? '<span class="cell-sub"><span class="badge b-ok">Preferred for benchmark</span></span>' : ''}</td><td>${esc(s.value)}</td><td class="small">${esc(s.evidence)}</td></tr>`).join('')}</tbody></table></div>
      <p class="footnote"><b>Policy:</b> ${esc(d.resolution_policy)} · First detected ${fmtDate(d.first_detected)}</p></article>`).join('')}</div>` : empty('No source discrepancies', 'Official sources currently agree.');
  if (tab === 'failures') body = `${fails.length ? `<div class="table-wrap"><table><thead><tr><th>Source</th><th>Provider</th><th>Failure</th><th class="num">Consecutive</th><th>Last success</th></tr></thead><tbody>${fails.map((s) => `<tr><td class="src">${srcLink(s.url, s.source_id)}</td><td>${esc(name(s.provider_id))}</td><td><span class="badge ${s.last_error_kind === 'blocked_by_bot_protection' ? 'b-warn' : 'b-bad'}">${esc((s.last_error_kind || '').replace(/_/g, ' '))}</span></td><td class="num">${s.consecutive_failures}</td><td class="small">${s.last_success_at ? fmtDate(s.last_success_at, true) : 'never'}</td></tr>`).join('')}</tbody></table></div>` : empty('All sources retrieved on the last scan', 'No failures.')}
      <p class="footnote">Bot-protection blocks are expected and are never bypassed. System-failure alerts fire only for unexpected failures (network errors, extraction failures, missing fields) and are de-duplicated while the same set keeps failing.</p>
      <h3 style="margin:22px 0 10px">Recent failure log</h3>${recentFail.length ? `<div class="table-wrap"><table><thead><tr><th>When</th><th>Source</th><th>Kind</th><th>Detail</th></tr></thead><tbody>${recentFail.map((f) => `<tr><td class="small">${fmtDate(f.attempted_at, true)}</td><td class="src">${esc(f.source_id)}</td><td>${esc(f.kind)}</td><td class="small">${esc(f.message || '')}</td></tr>`).join('')}</tbody></table></div>` : '<p class="muted">None.</p>'}`;
  if (tab === 'test') body = `<div class="notice test"><b>TEST AREA.</b> ${esc(ctx.test_alerts.label)} These examples come from running the real pipeline twice on saved fixtures in an isolated temporary directory, with one fixture deliberately edited. They are never written to the pricing history and never appear in the live tabs. The <i>Test alert</i> GitHub workflow sends the same example as a clearly labelled TEST issue.</div>
      <div class="grid section">${ctx.test_alerts.events.map((e) => eventCard(e, true)).join('') || empty('No test example', 'Simulation not available.')}</div>`;
  return `<section class="view">
    ${head('G · Alerts', 'Signals, separated from noise.', 'Real detected changes, source discrepancies and system failures are kept apart — and test notifications are quarantined in their own area.')}
    <div class="tabs" role="tablist">${[['changes', `Live changes (${ctx.events.length})`], ['discrepancies', `Source discrepancies (${ctx.discrepancies.filter((d) => d.active).length})`], ['failures', `System failures (${fails.length})`], ['test', 'TEST alerts']].map(([k, v]) => `<button role="tab" type="button" aria-selected="${tab === k}" data-tab="${k}">${v}</button>`).join('')}</div>
    ${body}
    <p class="footnote" style="margin-top:22px">Alerts are delivered as GitHub Issues, so anyone watching the repository receives GitHub's standard email notifications. An optional Slack/Discord webhook can be added through a repository secret.</p>
  </section>`;
}

// ---------------------------------------------------------------------------------------
// H. Weekly briefs
function briefs(id) {
  const all = [...ctx.briefs.map((b) => ({ ...b, kind: 'Weekly brief' })), ...ctx.daily.map((d) => ({ ...d, kind: 'Daily report' }))];
  const cur = all.find((b) => `${b.type}-${b.id}` === id) || all[0];
  return `<section class="view">
    ${head('H · Weekly Briefs', 'The executive read-out.', 'A market intelligence brief is generated every Monday at 08:35 WAT and posted as a GitHub Issue. Daily scan reports are kept alongside.')}
    ${all.length ? `<div class="grid" style="grid-template-columns:minmax(0,260px) minmax(0,1fr)" id="briefGrid">
      <nav class="card" aria-label="Reports" style="padding:12px"><p class="nav-group" style="color:var(--muted);margin:6px 8px">Weekly</p>${ctx.briefs.map((b) => `<a class="btn" style="width:100%;justify-content:flex-start;margin:3px 0;${cur === b || (cur.type === 'weekly' && cur.id === b.id) ? 'border-color:var(--accent)' : ''}" href="#/briefs/weekly-${b.id}">${esc(b.id)}</a>`).join('') || '<p class="small muted" style="margin:6px 8px">None yet</p>'}
        <p class="nav-group" style="color:var(--muted);margin:14px 8px 6px">Daily</p>${ctx.daily.map((d) => `<a class="btn" style="width:100%;justify-content:flex-start;margin:3px 0;${cur.type === 'daily' && cur.id === d.id ? 'border-color:var(--accent)' : ''}" href="#/briefs/daily-${d.id}">${esc(d.id)}</a>`).join('')}</nav>
      <article class="card"><div class="card-head"><div><span class="badge b-base">${esc(cur.kind)}</span></div><div class="btn-row"><button class="btn" type="button" id="dlBrief">Download .md</button><button class="btn" type="button" id="printBrief">Print / PDF</button></div></div><div class="md">${md(cur.markdown)}</div></article>
    </div>` : empty('No briefs yet', 'The first weekly brief is generated on Monday at 08:35 WAT.')}
  </section>`;
}

// ---------------------------------------------------------------------------------------
// I. System health
function health() {
  const m = ctx.meta;
  const la = m.last_attempted_scan, ls = m.last_successful_scan;
  const stale = ctx.sources.filter((s) => s.stale);
  return `<section class="view">
    ${head('I · System Health', 'Is the radar seeing clearly?', 'Transparent operational status for the monitoring pipeline. When a source fails, the last successful observation is kept and its age is shown.')}
    <div class="kpis">
      <div class="kpi"><div class="k">Last attempted scan</div><div class="v" style="font-size:20px">${fmtDate(la?.started_at, true)}</div><div class="s">${esc(la?.status || '—')} · ${esc(la?.mode || '')}</div></div>
      <div class="kpi"><div class="k">Last successful scan</div><div class="v" style="font-size:20px">${fmtDate(ls?.started_at, true)}</div><div class="s">${ago(ls?.started_at)}</div></div>
      <div class="kpi"><div class="k">Next daily run</div><div class="v" style="font-size:20px">${fmtDate(m.next_runs.daily, true)}</div><div class="s">cron 15 7 * * * (07:15 UTC)</div></div>
      <div class="kpi"><div class="k">Next weekly brief</div><div class="v" style="font-size:20px">${fmtDate(m.next_runs.weekly, true)}</div><div class="s">cron 35 7 * * 1</div></div>
      <div class="kpi"><div class="k">Sources retrieved</div><div class="v">${m.sources_ok}/${m.source_count}</div><div class="s">${stale.length} stale (&gt;${m.stale_after_hours} h)</div></div>
    </div>
    <p class="footnote">Schedules shown in WAT. GitHub Actions scheduled runs can start several minutes late under load. Site built ${fmtDate(m.generated_at, true)}.</p>
    <div class="section"><h2>Provider coverage</h2><div class="table-wrap"><table><thead><tr><th>Provider</th><th>Pricing basis</th><th class="num">Sources ok</th><th class="num">Observations</th><th>Methods priced</th></tr></thead><tbody>
      ${ctx.providers.map((p) => { const s = ctx.pricing.schedules[p.id]; return `<tr><td><a href="#/profiles/${p.id}">${esc(p.name)}</a></td><td>${p.status === 'approved_baseline' ? badge(VERIFY, 'provider_supplied_authorised') : p.status === 'public_observation' ? badge(VERIFY, 'automated_extraction') : badge(VERIFY, 'manual_verification_required')}</td>
        <td class="num">${p.sources.filter((x) => x.last_ok).length}/${p.sources.length}</td><td class="num">${p.observations.length}</td><td>${s.methods_priced.map((x) => `<span class="chip">${esc(METHOD_LABEL[x])}</span>`).join('') || '<span class="muted small">none</span>'}</td></tr>`; }).join('')}</tbody></table></div></div>
    <div class="section"><h2>Source registry</h2><div class="table-wrap"><table><thead><tr><th>Source</th><th>Provider</th><th>Type</th><th>Last attempt</th><th>Last success</th><th class="num">Age</th><th>Status</th></tr></thead><tbody>
      ${ctx.sources.map((s) => `<tr><td class="src">${srcLink(s.url, s.source_id)}</td><td>${esc(short(s.provider_id))}</td><td class="small">${esc(s.type.replace(/_/g, ' '))}</td><td class="small">${fmtDate(s.last_attempt_at, true)}</td><td class="small">${s.last_success_at ? fmtDate(s.last_success_at, true) : 'never'}</td>
        <td class="num">${s.age_hours != null ? `${s.age_hours} h` : '—'}</td><td>${s.last_ok ? '<span class="badge b-ok">ok</span>' : `<span class="badge ${s.last_error_kind === 'blocked_by_bot_protection' ? 'b-warn' : 'b-bad'}">${esc((s.last_error_kind || 'not attempted').replace(/_/g, ' '))}</span>`}${s.stale ? ' <span class="badge b-warn">stale</span>' : ''}</td></tr>`).join('')}</tbody></table></div></div>
    <div class="section"><h2>Run log</h2>${runsTable(ctx.runs.slice(-30).reverse())}</div>
  </section>`;
}

// ---------------------------------------------------------------------------------------
// J. Methodology  /  K. About
function methodology() {
  const t = ctx.severity.thresholds;
  return `<section class="view">
    ${head('J · Methodology', 'How Pricing Radar knows what it knows.', '')}
    <div class="grid g2">
      <div class="card"><h3>Sources</h3><p>Only official provider sources are monitored: pricing pages, support articles, documentation, product pages, official blogs and status pages (${ctx.meta.source_count} in total, listed in <a href="#/health">System Health</a>). Retrieval respects robots.txt, uses timeouts, bounded retries, per-host rate limits and an identifying user agent. Bot challenges, logins and rate limits are recorded as failures and <b>never bypassed</b>.</p>
        <p>Interswitch Payment Gateways pricing is <b>provider-supplied, authorised reference data</b> held separately from automated public observations. Any official public page that states a different rate creates a source discrepancy for review; the baseline is never silently replaced.</p></div>
      <div class="card"><h3>Verification statuses</h3><dl class="kv">${Object.entries(VERIFY).map(([k, v]) => `<dt>${badge(VERIFY, k)}</dt><dd>${esc({ automated_extraction: 'Parsed by a provider-specific collector from an official public source on the stated date.', provider_supplied_authorised: 'Supplied by the provider and authorised by the project creator; not independently measured.', manually_verified: 'Checked by a person against the official source; recorded with date and evidence.', manual_verification_required: 'Automated retrieval unavailable; value not confirmed and excluded from estimates.', test_fixture: 'Isolated test data; never published as market data.' }[k])}</dd>`).join('')}</dl>
        <p class="footnote">Feature statuses: available, unavailable, coming soon, not disclosed, unverified. Missing data is never treated as a zero fee or an unsupported feature.</p></div>
      <div class="card"><h3>Calculations</h3><ol style="padding-left:18px;margin:0" class="small"><li>Percentage fee = amount × rate.</li><li>Fixed fee added unless the amount is below a stated waiver threshold (e.g. Paystack waives its NGN 100 under NGN 2,500).</li><li>Minimums raise and caps limit the fee <b>per transaction</b> — never against monthly volume.</li><li>Conditional surcharges (e.g. Bachs' +1.5% for cards issued outside the US, $0.03 3-D Secure) are added after caps.</li><li>VAT is optional: excluded, added where a source states VAT-exclusive pricing, or also assumed where treatment is not disclosed (flagged).</li><li>NGN and USD are never compared without an explicit, user-editable exchange-rate assumption.</li></ol>
        <p class="footnote">The same engine runs in Python (pipeline) and JavaScript (browser) and is tested against shared vectors.</p></div>
      <div class="card"><h3>Change detection</h3><ul class="small" style="padding-left:18px;margin:0"><li>Like-for-like comparison: same source, product, country, currency, payment method, network and card region.</li><li>The first observation establishes a baseline; it is not a change.</li><li>Only value fingerprints are compared — wording and formatting changes never trigger alerts.</li><li>A previously observed value that disappears is an extraction gap: the last successful value is preserved.</li><li>Failed requests never alter pricing records.</li><li>Event IDs are deterministic, so repeated runs cannot duplicate events or alerts.</li></ul></div>
      <div class="card"><h3>Severity thresholds</h3><div class="table-wrap"><table><thead><tr><th>Measure</th><th class="num">Low</th><th class="num">Medium</th><th class="num">High</th></tr></thead><tbody>
        <tr><td>Rate change (percentage points)</td><td class="num">${t.rate_change_pp.low}</td><td class="num">${t.rate_change_pp.medium}</td><td class="num">${t.rate_change_pp.high}</td></tr>
        <tr><td>Relative change (%)</td><td class="num">${t.relative_change_pct.low}</td><td class="num">${t.relative_change_pct.medium}</td><td class="num">${t.relative_change_pct.high}</td></tr>
        <tr><td>Monthly fee impact on reference scenarios (NGN)</td><td class="num">${int(t.monthly_cost_impact_ngn.low)}</td><td class="num">${int(t.monthly_cost_impact_ngn.medium)}</td><td class="num">${int(t.monthly_cost_impact_ngn.high)}</td></tr></tbody></table></div>
        <p class="footnote">Alerts are raised from <b>${esc(ctx.severity.material_min_severity)}</b> severity. Adding or removing a cap or waiver is high severity. Reference scenarios: ${ctx.severity.reference_scenarios.map((s) => `${esc(s.label)} (${int(s.monthly_count)} × ${money(s.amount)})`).join(', ')} — illustrative, not market data. Thresholds live in <code>config/severity.json</code>.</p></div>
      <div class="card"><h3>Commercial intelligence</h3><p class="small">Insights are generated by transparent rules from verified data, with no paid AI. Each insight separates <span class="stmt fact" style="padding:1px 6px">verified facts</span>, <span class="stmt est" style="padding:1px 6px">mathematical estimates</span> and <span class="stmt hyp" style="padding:1px 6px">strategic hypotheses</span>. Pricing Radar does not infer merchant behaviour, market share, customer migration, revenue outcomes or competitor intentions, and never recommends coordinating prices with competitors.</p>
        <h3 style="margin-top:14px">Limitations</h3><ul class="small" style="padding-left:18px;margin:0"><li>Published standard pricing only — negotiated, enterprise and promotional rates are not visible.</li><li>Some official pages block automated access; affected figures show as unverified until manually verified. Blocks are logged, never bypassed.</li><li>Where a provider lists an option without publishing who qualifies (for example Monnify's ₦500 flat bank-transfer option), it is shown but not used in estimates.</li><li>Feature claims reflect what providers publish; they are not tested.</li><li>Published reliability claims (e.g. success rates) are reported as claims, not independently measured.</li><li>Extraction depends on page structure; layout changes surface as extraction failures, not price changes.</li></ul></div>
    </div></section>`;
}
function about() {
  const s = ctx.meta.site, c = s.creator;
  const links = [c.linkedin && `<a href="${esc(c.linkedin)}" rel="noopener" target="_blank">LinkedIn</a>`, c.website && `<a href="${esc(c.website)}" rel="noopener" target="_blank">Website</a>`, c.email_public && `<a href="mailto:${esc(c.email_public)}">Email</a>`].filter(Boolean).join(' · ');
  return `<section class="view">
    ${head('K · About', 'Commercial intelligence, engineered.', esc(s.description))}
    <div class="grid g2">
      <div class="card"><h3>The commercial problem</h3><p>Payment pricing in Nigeria is published across pricing pages, support articles, documentation and blog posts — in different formats, with caps, fixed fees, waivers, regional surcharges and tax conditions that change effective cost dramatically by ticket size. Commercial teams usually compare headline percentages by hand, from whichever page they find first, and rarely notice when something changes.</p>
        <p>Pricing Radar turns that into a monitored, evidence-backed system: every figure traceable to an official source, every change detected and explained, every comparison like-for-like.</p></div>
      <div class="card"><h3>The creator</h3><p><b>${esc(c.name)}</b> — ${esc(c.title)}</p><p>${esc(c.bio)}</p>${links ? `<p>${links}</p>` : ''}<p class="small muted">Published by ${esc(s.publisher)} Creator and contact details are editable in <code>config/site.json</code>.</p></div>
    </div>
    <div class="card section"><h3>Architecture</h3>
      <svg class="diagram" viewBox="0 0 980 250" role="img" aria-label="Architecture: GitHub Actions runs Python collectors against official sources, stores JSON history in the repository, generates intelligence and alerts, and deploys a static dashboard to GitHub Pages.">
        <defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="var(--faint)"/></marker></defs>
        <rect class="box" x="10" y="30" width="170" height="80" rx="8"/><text class="t" x="24" y="56">Official sources</text><text x="24" y="76">Pricing · docs · blogs</text><text x="24" y="94">status pages (robots-aware)</text>
        <rect class="box accent" x="220" y="30" width="190" height="80" rx="8"/><text class="t" x="234" y="56">Python collectors</text><text x="234" y="76">per-provider extraction</text><text x="234" y="94">validate · normalise</text>
        <rect class="box" x="450" y="30" width="200" height="80" rx="8"/><text class="t" x="464" y="56">JSON history (git)</text><text x="464" y="76">baselines · observations</text><text x="464" y="94">events · discrepancies</text>
        <rect class="box accent" x="690" y="30" width="280" height="80" rx="8"/><text class="t" x="704" y="56">Detection + intelligence</text><text x="704" y="76">like-for-like change detection</text><text x="704" y="94">severity · rules-based insights</text>
        <rect class="box" x="450" y="160" width="200" height="70" rx="8"/><text class="t" x="464" y="186">Public export boundary</text><text x="464" y="206">allow-list · secret scan</text>
        <rect class="box accent" x="690" y="160" width="280" height="70" rx="8"/><text class="t" x="704" y="186">GitHub Pages dashboard</text><text x="704" y="206">static · simulator · briefs</text>
        <rect class="box" x="220" y="160" width="190" height="70" rx="8"/><text class="t" x="234" y="186">GitHub Issues → email</text><text x="234" y="206">+ optional webhook</text>
        <path class="arrow" d="M180 70 H218"/><path class="arrow" d="M410 70 H448"/><path class="arrow" d="M650 70 H688"/><path class="arrow" d="M830 110 V128 H550 V158"/><path class="arrow" d="M650 195 H688"/><path class="arrow" d="M760 110 V140 H315 V158"/>
        <text x="10" y="150" class="small">GitHub Actions · daily 07:15 UTC · weekly Mon 07:35 UTC</text>
      </svg></div>
    <div class="notice section"><b>Independent publication disclosure.</b> ${esc(s.disclosure)}</div>
  </section>`;
}

// ---------------------------------------------------------------------------------------
const VIEWS = {
  overview: { title: 'Market Overview', render: overview, bind: overviewBind },
  profiles: { title: 'Gateway Profiles', render: (p) => profiles(p) },
  compare: { title: 'Compare Gateways', render: compare, bind: compareBind },
  simulator: { title: 'Merchant Cost Simulator', custom: true },
  intelligence: { title: 'Market Intelligence', render: intelligence, bind: (r) => r.querySelectorAll('[data-insf]').forEach((b) => b.addEventListener('click', () => { ctx.insF = b.dataset.insf; render('intelligence'); })) },
  history: { title: 'Pricing History', render: history, bind: (r) => { r.querySelector('#histSel')?.addEventListener('change', (e) => { ctx.histKey = e.target.value; render('history'); }); attachHover(r, { xFormat: (v) => fmtDate(new Date(v).toISOString()), yFormat: String }); } },
  alerts: { title: 'Alerts', render: (p) => alerts(p), bind: (r) => r.querySelectorAll('[data-tab]').forEach((b) => b.addEventListener('click', () => { location.hash = `#/alerts/${b.dataset.tab}`; })) },
  briefs: { title: 'Weekly Briefs', render: (p) => briefs(p), bind: (r, p) => {
    const all = [...ctx.briefs, ...ctx.daily]; const cur = all.find((b) => `${b.type}-${b.id}` === p) || all[0];
    r.querySelector('#dlBrief')?.addEventListener('click', () => download(`pricing-radar-${cur.type}-${cur.id}.md`, cur.markdown, 'text/markdown'));
    r.querySelector('#printBrief')?.addEventListener('click', () => window.print());
    const g = r.querySelector('#briefGrid'); if (g && window.matchMedia('(max-width: 900px)').matches) g.style.gridTemplateColumns = 'minmax(0,1fr)';
  } },
  health: { title: 'System Health', render: health },
  methodology: { title: 'Methodology', render: methodology },
  about: { title: 'About', render: about },
};
let currentParam = null;
function render(view, param = currentParam) {
  const v = VIEWS[view] || VIEWS.overview;
  if (v.custom) {
    if (!ctx.sim) ctx.sim = defaultSim(ctx.pricing);
    renderSimulator($main, { pricing: ctx.pricing, meta: ctx.meta, sim: ctx.sim, setBenchmark, get benchmark() { return ctx.benchmark; } });
  } else { $main.innerHTML = v.render(param); v.bind?.($main, param); }
}
function route() {
  const parts = (location.hash.replace(/^#\/?/, '') || '').split('/');
  const view = VIEWS[parts[0]] ? parts[0] : 'overview';
  currentParam = parts[1] || null;
  document.querySelectorAll('#nav a').forEach((a) => { if (a.dataset.route === view) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); });
  document.title = `${VIEWS[view].title} · Pricing Radar`;
  render(view, currentParam);
  closeNav();
  if (route.started) { $main.focus({ preventScroll: true }); window.scrollTo(0, 0); }
  route.started = true;
}

// Chrome: theme, nav, benchmark, disclosure ------------------------------------------------
const sidebar = document.getElementById('sidebar'), scrim = document.getElementById('scrim'), menuBtn = document.getElementById('menuBtn');
function closeNav() { sidebar.classList.remove('open'); scrim.hidden = true; menuBtn.setAttribute('aria-expanded', 'false'); }
menuBtn.addEventListener('click', () => { const o = !sidebar.classList.contains('open'); sidebar.classList.toggle('open', o); scrim.hidden = !o; menuBtn.setAttribute('aria-expanded', String(o)); if (o) sidebar.querySelector('a')?.focus(); });
scrim.addEventListener('click', closeNav);
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeNav(); });
document.getElementById('themeToggle').addEventListener('click', () => {
  const cur = document.documentElement.getAttribute('data-theme') || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  const next = cur === 'dark' ? 'light' : 'dark';
  document.documentElement.setAttribute('data-theme', next);
  store.set('pr-theme', next);
});

(async () => {
  try {
    await load();
  } catch (e) {
    $main.innerHTML = `<div class="notice warn">Market data could not be loaded (${esc(e.message)}). If you are previewing locally, build the site first with <code>python -m radar build-site</code> and serve the <code>_site</code> folder.</div>`;
    return;
  }
  const sel = document.getElementById('benchmark');
  sel.innerHTML = ctx.providers.map((p) => `<option value="${p.id}">${esc(p.name)}</option>`).join('');
  sel.value = ctx.benchmark;
  sel.addEventListener('change', () => setBenchmark(sel.value));
  document.getElementById('disclosureBar').innerHTML = `<b>Independent personal project.</b> The creator works at Interswitch; this is not an official Interswitch product or communication. Interswitch Payment Gateways figures are provider-supplied, authorised reference data. <a href="#/about">Disclosure</a> · <a href="#/methodology">Methodology</a>`;
  window.addEventListener('hashchange', route);
  route();
  window.__radar = ctx; // inspection hook for automated tests
})();
void capThreshold; void legend; void flagBadges;
