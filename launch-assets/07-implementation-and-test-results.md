# Verified implementation and test results

Recorded in the build session on 28 November 2026. Nothing below is projected or simulated unless it says so.

## Live data retrieval (first live scan, 28 Nov 2026, mode `live`)
| Provider | Sources retrieved | Notes |
|---|---|---|
| Interswitch Payment Gateways | 5/5 | Product page, two official blog posts, docs portal, docs index |
| Paystack | 2/3 | Support pricing article and status page retrieved. **paystack.com/pricing returned a Cloudflare bot challenge (HTTP 403), which was not bypassed.** |
| Flutterwave | 3/3 | Nigeria pricing page, developer docs, status page |
| Monnify | 0/2 | **Pricing and developer pages returned bot challenges (HTTP 403), which were not bypassed.** A manual verification queue was created. |
| SeerBit | 2/2 | Pricing page (Nigeria block isolated), documentation |
| Bachs | 4/4 | Fee documentation, pricing page, balances guide, docs index |

Result: 16 of 19 sources retrieved, 140 observations recorded as first-run baselines, 0 change events (correct on a first run), 7 source discrepancies detected.

## Source discrepancies found by the live scan
- Interswitch Payment Gateways: one official blog lists international Visa/Mastercard at 5% and AMEX at 4.5%; another lists AMEX at 4.5%. The approved baseline is 3.8% and 3.5%. The baseline was kept and the pages flagged for review.
- Bachs: the pricing page lists international cards at "5% + 40¢". The fee documentation lists 5% + $0.40 for US-issued cards plus 1.5% for cards issued outside the US. The documentation is preferred and the conflict flagged.
- Bachs: the pricing page lists mobile money (Ghana and Kenya) at 2%; the documentation lists 3.5%. Flagged.

## Automated tests (local run)
| Suite | Result |
|---|---|
| Unit, integration, export-boundary and workflow tests (`pytest -m "not e2e and not live"`) | **79 passed** |
| Live retrieval (`pytest -m live`) | **6 passed** (all providers either parse or fail with a recorded, non-bypassed reason) |
| Playwright browser suite (`pytest -m e2e`, 9 tests) | **Not run locally.** The build machine had too little disk space to install Chromium. The suite runs in the CI workflow on GitHub. |

### What the 79 tests cover
- Provider extraction against saved fixtures: Paystack's Nigeria row; SeerBit's Nigeria-only block; Flutterwave's undisclosed cap and VAT; Bachs's region-specific charges and conflict; Interswitch's public observations kept separate from the baseline.
- Country and currency separation (other-country rates never leak into NGN).
- Fee engine: 25 shared vectors, including the Paystack waiver boundary at NGN 2,500, per-transaction caps, international fixed fees, FX refusal without an assumption, tax modes, minimums and negotiated overrides.
- Missing information and failed requests: never zero, last value preserved, failure logged.
- First-run baseline handling, genuine change detection, false-positive prevention (wording changes, missing fields).
- Alert deduplication (ledger plus issue marker), separate alert types, system-failure alerts only for unexpected failures.
- Historical persistence and ordering, the weekly brief, isolated simulation that never touches live history.
- Export boundary allow-list, quarantine of TEST events, sub-path-safe build, secret scanning of output and repository.
- Workflow syntax, cron expressions, least-privilege permissions, concurrency.

### Defects found by the tests and fixed before delivery
- Paystack cap pattern: removing the cap sentence from a page made the parser read the virtual-account cap (NGN 300) instead. That would have been a false price change. The pattern is now anchored, and Flutterwave's cap lookup was anchored the same way.
- UTF-8 handling: one provider sent no charset, which garbled ₦ and broke extraction. The fetcher now defaults to UTF-8.

## Browser verification (built-in browser in the desktop app, site served under `/pricing-radar/`)
- All 16 routes render with no console errors.
- The JavaScript fee engine matches **25/25** shared vectors, the same ones Python passes.
- Simulator:
  - NGN 100,000: Interswitch ₦1,500, Paystack ₦1,600, Flutterwave ₦2,000.
  - NGN 2,499 → Paystack ₦37.49 (fixed fee waived). NGN 2,500 → ₦137.50.
  - NGN 1,000,000: capped providers ₦2,000; providers without a disclosed cap ₦20,000, flagged.
- The FX guard blocks mixed-currency comparisons until an FX rate is entered.
- CSV and Markdown scenario downloads, compare filters, the "only rows that differ" option, provider selection, CSV export and benchmark switching all work.
- At 375 px wide there is no horizontal scrolling on any route. The mobile drawer, scrim and focus handling work, and dark mode renders.

## Simulated price change (isolated fixture data, labelled TEST)
The Paystack local rate was changed from 1.5% to 1.6% and the cap from NGN 2,000 to NGN 2,500. The pipeline found exactly 1 event (severity *high*) and 139 unchanged observations. Re-running it produced the same event ID and no duplicates. The live history was untouched.
