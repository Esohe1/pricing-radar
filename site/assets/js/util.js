// Shared formatting, export and rendering helpers.

export const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

const SYM = { NGN: '₦', USD: '$' };
export function money(v, ccy = 'NGN', dp = null) {
  if (v === null || v === undefined || Number.isNaN(v)) return '—';
  const d = dp ?? (Math.abs(v) >= 1000 || ccy === 'NGN' && Math.abs(v) >= 100 ? 0 : 2);
  const s = Math.abs(v).toLocaleString('en-NG', { minimumFractionDigits: d, maximumFractionDigits: d });
  return `${v < 0 ? '−' : ''}${SYM[ccy] || ccy + ' '}${s}`;
}
export function compact(v, ccy = 'NGN') {
  if (v === null || v === undefined) return '—';
  const a = Math.abs(v);
  const f = a >= 1e9 ? [1e9, 'bn'] : a >= 1e6 ? [1e6, 'm'] : a >= 1e3 ? [1e3, 'k'] : [1, ''];
  const n = v / f[0];
  return `${v < 0 ? '−' : ''}${SYM[ccy] || ccy + ' '}${Math.abs(n).toLocaleString('en-NG', { maximumFractionDigits: n % 1 === 0 ? 0 : 1 })}${f[1]}`;
}
export const pct = (v, dp = 2) => (v === null || v === undefined ? '—' : `${Number(v).toFixed(dp)}%`);
export const int = (v) => (v ?? 0).toLocaleString('en-NG');

export function fmtDate(iso, withTime = false) {
  if (!iso) return '—';
  const d = new Date(iso);
  const opts = { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'Africa/Lagos' };
  if (withTime) Object.assign(opts, { hour: '2-digit', minute: '2-digit', hour12: false });
  return d.toLocaleString('en-GB', opts) + (withTime ? ' WAT' : '');
}
export function ago(iso) {
  if (!iso) return 'never';
  const h = (Date.now() - new Date(iso).getTime()) / 36e5;
  if (h < 1) return `${Math.max(1, Math.round(h * 60))} min ago`;
  if (h < 48) return `${Math.round(h)} h ago`;
  return `${Math.round(h / 24)} days ago`;
}

export const VERIFY = {
  automated_extraction: ['Automated extraction', 'b-ok'],
  provider_supplied_authorised: ['Provider-supplied · authorised', 'b-base'],
  manually_verified: ['Manually verified', 'b-ok'],
  manual_verification_required: ['Manual verification required', 'b-warn'],
  test_fixture: ['TEST fixture', 'b-test'],
};
export const STATUS = {
  available: ['Available', 'b-ok'], unavailable: ['Unavailable', 'b-bad'], coming_soon: ['Coming soon', 'b-base'],
  not_disclosed: ['Not disclosed', 'b-neutral'], unverified: ['Unverified', 'b-warn'], stated_none: ['None stated', 'b-ok'],
  published: ['Published', 'b-ok'],
};
export const badge = (map, key) => { const [t, c] = map[key] || [String(key || '—').replace(/_/g, ' '), 'b-neutral']; return `<span class="badge ${c}">${esc(t)}</span>`; };

export const FLAG_TEXT = {
  cap_applied: ['Cap applied', 'b-ok'], fixed_fee_waived: ['Fixed fee waived', 'b-ok'], cap_not_disclosed: ['Cap not disclosed', 'b-warn'],
  vat_status_unknown: ['VAT status unknown', 'b-warn'], vat_assumed: ['VAT assumed', 'b-warn'], fx_converted: ['FX assumption used', 'b-base'],
  surcharge_applied: ['Surcharge applied', 'b-base'], negotiated_override: ['Negotiated rate', 'b-base'], minimum_applied: ['Minimum applied', 'b-base'],
  vat_treatment_not_disclosed: ['VAT treatment not disclosed', 'b-neutral'],
};
export const flagBadges = (flags, hide = []) => flags.filter((f) => !hide.includes(f)).map((f) => badge(FLAG_TEXT, f)).join(' ');

// Exports ---------------------------------------------------------------------------------
export function toCSV(rows) {
  const cell = (v) => { const s = v === null || v === undefined ? '' : String(v); return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
  return rows.map((r) => r.map(cell).join(',')).join('\r\n');
}
export function download(name, text, type = 'text/plain') {
  const blob = new Blob([text], { type: `${type};charset=utf-8` });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = name;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500);
}

// Minimal, safe Markdown renderer (headings, lists, tables, quotes, bold, italics, links, code).
export function md(src) {
  const inline = (s) => esc(s)
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>')
    .replace(/(^|[^*])_([^_]+)_(?!\w)/g, '$1<em>$2</em>')
    .replace(/\[([^\]]+)\]\((https?:[^)\s]+)\)/g, '<a href="$2" rel="noopener" target="_blank">$1</a>');
  const lines = String(src || '').split('\n');
  let html = '', i = 0;
  while (i < lines.length) {
    const l = lines[i];
    if (/^\s*$/.test(l)) { i++; continue; }
    if (/^<!--/.test(l)) { i++; continue; }
    let m;
    if ((m = l.match(/^(#{1,4})\s+(.*)/))) { const h = m[1].length + 1; html += `<h${h}>${inline(m[2])}</h${h}>`; i++; continue; }
    if (/^\|/.test(l)) {
      const rows = [];
      while (i < lines.length && /^\|/.test(lines[i])) { rows.push(lines[i]); i++; }
      const cells = (r) => r.replace(/^\||\|$/g, '').split('|').map((c) => c.trim());
      const body = rows.filter((r) => !/^\|\s*-/.test(r));
      html += `<div class="table-wrap"><table><thead><tr>${cells(body[0]).map((c) => `<th>${inline(c)}</th>`).join('')}</tr></thead><tbody>${body.slice(1).map((r) => `<tr>${cells(r).map((c) => `<td>${inline(c)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
      continue;
    }
    if (/^>\s?/.test(l)) {
      const q = [];
      while (i < lines.length && /^>\s?/.test(lines[i])) { q.push(lines[i].replace(/^>\s?/, '')); i++; }
      html += `<blockquote>${inline(q.join(' '))}</blockquote>`; continue;
    }
    if (/^\s*[-*]\s+/.test(l)) {
      const it = [];
      while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) { it.push(lines[i].replace(/^\s*[-*]\s+(\[[ x]\]\s*)?/, '')); i++; }
      html += `<ul>${it.map((x) => `<li>${inline(x)}</li>`).join('')}</ul>`; continue;
    }
    if (/^---+$/.test(l)) { html += '<hr class="rule">'; i++; continue; }
    const para = [];
    while (i < lines.length && lines[i].trim() && !/^(#|\||>|\s*[-*]\s)/.test(lines[i])) { para.push(lines[i]); i++; }
    html += `<p>${inline(para.join(' '))}</p>`;
  }
  return html;
}

export const store = {
  get(k, d = null) { try { const v = localStorage.getItem(k); return v === null ? d : v; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* storage unavailable */ } },
};

export const METHOD_LABEL = { local_card: 'Local card', bank_transfer: 'Bank transfer', ussd: 'USSD', virtual_account: 'Virtual account', intl_card: 'International card' };
export const NET_LABEL = { visa: 'Visa', mastercard: 'Mastercard', amex: 'AMEX', verve: 'Verve' };
export const CAT_LABEL = {
  collection_fee: 'Collection fees', collection_surcharge: 'Collection surcharges', payout_fee: 'Payout & withdrawal fees', settlement: 'Settlement & availability',
  platform_fee: 'Setup, integration & monthly fees', tax: 'Tax', feature: 'Capabilities', payment_method: 'Payment methods', claim: 'Published claims', other_fee: 'Other fees', currency: 'Currencies',
};
