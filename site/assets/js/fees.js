// Transaction-level fee engine. Exact mirror of radar/fees.py and radar/pricing_model.py
// (select_rule). Both are verified against tests/fixtures/fee_vectors.json.

export const DEFAULT_VAT_RATE = 7.5;

export class FxRequired extends Error {
  constructor(pair) { super(`An explicit exchange-rate assumption is required for ${pair}`); this.pair = pair; }
}

export function convert(amount, from, to, fx, flags) {
  if (amount === null || amount === undefined) return null;
  if (!from || from === 'any' || from === to) return amount;
  fx = fx || {};
  const direct = `${from}/${to}`, inverse = `${to}/${from}`;
  if (fx[direct]) { flags.add('fx_converted'); return amount * fx[direct]; }
  if (fx[inverse]) { flags.add('fx_converted'); return amount / fx[inverse]; }
  throw new FxRequired(direct);
}

const r2 = (x) => Math.round((x + (x >= 0 ? 1e-12 : -1e-12)) * 100) / 100;

export function computeFee(ruleIn, amount, opts = {}) {
  const { txnCurrency = 'NGN', fx = null, vatMode = 'exclude', include3ds = false, issuerRegion = 'non_us', override = null } = opts;
  const flags = new Set();
  const rule = { ...ruleIn };
  if (override) {
    for (const k of ['percent', 'fixed', 'cap']) {
      if (override[k] !== null && override[k] !== undefined && override[k] !== '') {
        rule[k] = Number(override[k]);
        if (k === 'cap') { rule.cap_status = 'stated'; rule.cap_currency = rule.cap_currency || txnCurrency; }
        if (k === 'fixed') { rule.fixed_currency = rule.fixed_currency || txnCurrency; }
      }
    }
    flags.add('negotiated_override');
  }
  const pct = rule.percent || 0;
  const components = [];
  const pctFee = amount * pct / 100;
  components.push({ label: `${+pct.toFixed(4)}% of amount`, amount: pctFee });
  let fixed = convert(rule.fixed, rule.fixed_currency, txnCurrency, fx, flags) || 0;
  const waiver = convert(rule.fixed_waived_below, rule.waiver_currency, txnCurrency, fx, flags);
  if (fixed && waiver !== null && amount < waiver) {
    flags.add('fixed_fee_waived');
    components.push({ label: 'Fixed fee waived (below threshold)', amount: 0 });
    fixed = 0;
  } else if (fixed) {
    components.push({ label: 'Fixed fee', amount: fixed });
  }
  let subtotal = pctFee + fixed;
  const minimum = convert(rule.minimum, rule.min_currency, txnCurrency, fx, flags);
  if (minimum !== null && subtotal < minimum) {
    flags.add('minimum_applied');
    components.push({ label: 'Raised to minimum', amount: minimum - subtotal });
    subtotal = minimum;
  }
  const cap = convert(rule.cap, rule.cap_currency, txnCurrency, fx, flags);
  if (cap !== null && subtotal > cap) {
    flags.add('cap_applied');
    components.push({ label: 'Capped', amount: cap - subtotal });
    subtotal = cap;
  }
  if (cap === null && rule.cap_status === 'not_disclosed') flags.add('cap_not_disclosed');
  for (const s of rule.surcharges || []) {
    if (s.condition === 'non_us_issued' && issuerRegion !== 'non_us') continue;
    if (s.condition === 'three_ds' && !include3ds) continue;
    const extra = amount * (s.percent || 0) / 100 + (convert(s.fixed, s.fixed_currency, txnCurrency, fx, flags) || 0);
    components.push({ label: s.label || 'Surcharge', amount: extra });
    subtotal += extra;
    flags.add('surcharge_applied');
  }
  const vatInfo = rule.vat || { treatment: 'not_disclosed', rate: null };
  const treatment = vatInfo.treatment || 'not_disclosed';
  const vatRate = vatInfo.rate || DEFAULT_VAT_RATE;
  let vat = 0;
  if (vatMode !== 'exclude') {
    if (treatment === 'exclusive' || (treatment === 'not_disclosed' && vatMode === 'add_where_exclusive_or_unknown')) {
      vat = subtotal * vatRate / 100;
      if (treatment === 'not_disclosed') flags.add('vat_assumed');
    } else if (treatment === 'not_disclosed') {
      flags.add('vat_status_unknown');
    }
  }
  if (treatment === 'not_disclosed') flags.add('vat_treatment_not_disclosed');
  const total = subtotal + vat;
  return {
    fee_pre_vat: r2(subtotal), vat: r2(vat), fee: r2(total),
    effective_pct: amount ? Math.round(total / amount * 100 * 10000) / 10000 : 0,
    net: r2(amount - total),
    components: components.map((c) => ({ label: c.label, amount: r2(c.amount) })),
    flags: [...flags].sort(),
  };
}

export function selectRule(schedule, method, network = null, txnCurrency = 'NGN') {
  const cands = schedule.rules.filter((r) => r.method === method && (method !== 'intl_card' || r.networks.includes(network)));
  if (!cands.length) return null;
  for (const want of [txnCurrency, 'any']) {
    const hit = cands.find((r) => r.txn_currency === want);
    if (hit) return hit;
  }
  return cands[0];
}

export function capThreshold(rule) {
  if (!rule || !rule.percent || rule.cap === null || rule.cap === undefined) return null;
  if (rule.fixed && rule.fixed_currency && rule.fixed_currency !== rule.cap_currency) return null;
  return Math.round((rule.cap - (rule.fixed || 0)) / (rule.percent / 100) * 100) / 100;
}

// Break-even amounts between two fee functions across a log-spaced grid (bisection refine).
export function breakEvens(fA, fB, lo = 100, hi = 5_000_000, steps = 400) {
  const out = [];
  const g = (x) => fA(x) - fB(x);
  let px = lo, pv = g(lo);
  for (let i = 1; i <= steps; i++) {
    const x = lo * Math.pow(hi / lo, i / steps);
    const v = g(x);
    if (pv === 0 && i === 1) { /* equal at start */ }
    if ((pv < 0 && v > 0) || (pv > 0 && v < 0)) {
      let a = px, b = x;
      for (let k = 0; k < 60; k++) { const m = (a + b) / 2; if ((g(a) < 0) === (g(m) < 0)) a = m; else b = m; }
      out.push({ amount: Math.round((a + b) / 2), direction: v > 0 ? 'A becomes more expensive' : 'A becomes cheaper' });
    } else if (Math.abs(pv) > 0.005 && Math.abs(v) <= 0.005) {
      out.push({ amount: Math.round(x), direction: 'fees converge (equal from here)' });
    }
    px = x; pv = v;
  }
  return out;
}
