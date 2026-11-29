# Pricing Radar

**Intelligence behind every transaction.**

An automated competitive intelligence and commercial benchmarking platform for Nigerian payment gateways. Published by **Ese HQ — Marketing, Engineered.**

> **Independent publication disclosure.** Pricing Radar is an independent personal research and engineering project. The creator works at Interswitch. This is not an official Interswitch product or communication, and the analysis represents the creator's independent personal work. *Interswitch Payment Gateways* figures are provider-supplied, authorised reference data; all other figures come from providers' official public sources and carry their verification status.

Deployment needs no local coding. See **[LAUNCH.md](LAUNCH.md)**.

---

## What it does

| Layer | What happens |
|---|---|
| **Collection** | Provider-specific Python collectors read 19 official sources (pricing pages, support articles, documentation, product pages, blogs, status pages) for Interswitch Payment Gateways, Paystack, Flutterwave, Monnify, SeerBit and Bachs. They respect robots.txt and use timeouts, bounded retries and per-host rate limits. Bot challenges are logged and never bypassed. |
| **Normalisation** | Every fact becomes an *observation* that records its source URL, a short evidence quote, a timestamp, source type and verification status. Collection fees, payout fees, balance availability and bank settlement are kept separate, and so are Nigerian rates and other countries' rates. |
| **History and change detection** | JSON files in `data/` hold the latest observations, history, baselines, events, discrepancies, failures and a source registry. Values are compared like for like. A first observation sets a baseline; it is never logged as a change. Wording changes, missing fields and failed requests never count as price changes. |
| **Intelligence** | A rules-based engine (no LLM) produces insights that keep three things apart: **verified facts**, **mathematical estimates** and **strategic hypotheses**. |
| **Alerts** | GitHub Issues for material changes, source discrepancies and system failures, deduplicated, with GitHub's own email notifications. An optional Slack/Discord webhook works through a secret. A separate TEST workflow exists. |
| **Dashboard** | A static site on GitHub Pages with 11 sections: overview, profiles, compare, cost simulator, intelligence, history, alerts, briefs, health, methodology and about. It works under a repository sub-path and has light and dark modes. |

## Architecture

```mermaid
flowchart LR
  S[Official sources<br/>pricing · docs · blogs · status] -->|robots-aware fetch| C[Python collectors<br/>per provider]
  C --> V[Validate & normalise]
  V --> D[(JSON history in git<br/>data/state)]
  B[(Approved baseline<br/>data/baselines)] --> X
  M[(Manual records<br/>data/manual)] --> X
  D --> X[Detect changes &<br/>discrepancies]
  X --> I[Rules-based<br/>intelligence]
  X --> A[GitHub Issues → email<br/>+ optional webhook]
  I --> P[Public export boundary<br/>allow-list + secret scan]
  D --> P
  P --> W[GitHub Pages dashboard]
```

GitHub Actions runs the pipeline daily at **07:15 UTC (08:15 WAT)** and the weekly brief on **Mondays at 07:35 UTC (08:35 WAT)**. Each run commits the updated JSON history and deploys the site directly, in the same workflow, so it never depends on a `GITHUB_TOKEN` commit triggering another workflow.

## Repository layout

```
config/            providers.json (source registry) · severity.json (thresholds) · site.json (creator, disclosure)
data/baselines/    approved provider-supplied baselines (hand-maintained)
data/manual/       manual verification records (hand-maintained)
data/state/        latest · history · events · discrepancies · failures · runs · alert ledger · source registry
data/reports/      daily/*.md|json · weekly/*.md|json
radar/             Python package: collectors/, http, detect, fees, pricing_model, intelligence, alerts, reports, publish
site/              static dashboard (HTML/CSS/ES modules, no build step, no external JS libraries)
tests/             pytest suites, fixtures, Playwright e2e
.github/workflows/ monitor · weekly-brief · test-alert · ci · pages
launch-assets/     case study, launch posts, demo script, service packages
```

## Running locally (optional)

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt -r requirements-dev.txt
.venv/bin/python -m pytest -m "not e2e and not live"      # unit, integration, export-boundary, workflow tests
.venv/bin/python -m pytest -m live                         # live retrieval from official sources
.venv/bin/python -m playwright install chromium && .venv/bin/python -m pytest -m e2e   # browser tests
.venv/bin/python -m radar daily --no-alerts                # live scan, no issues created
.venv/bin/python -m radar weekly --no-alerts
.venv/bin/python -m radar build-site                       # → _site/
.venv/bin/python -m radar simulate                         # isolated simulated price change (never persisted)
```

## Adding a provider

1. Add an entry to `config/providers.json` with an `id`, `name`, `product`, `collector` name and its official `sources` (each needs an `id`, `url`, `type` and `purpose`).
2. Create `radar/collectors/<name>.py` with a `Collector` subclass and one `parse_<source_id>` method per source (hyphens become underscores). Each method returns observations built with `self.obs(...)` and raises `ExtractionError` when its anchor text is missing.
3. Register the class in `radar/collectors/__init__.py`.
4. Save a trimmed fixture per source in `tests/fixtures/sources/<source_id>.html` and add assertions to `tests/test_collectors.py`.

All providers go through the same fee engine, the same comparison rules and the same severity thresholds.

## Data integrity rules

- **Interswitch Payment Gateways** uses the approved baseline in `data/baselines/approved_baselines.json`; it is the only pricing used and shown for this provider and is never replaced by scanned values. Its public pages are still read for monitoring health and non-pricing facts (`compare_public_to_baseline: false` in `config/providers.json`).
- **Bachs** publishes conflicting information on its pricing page and in its fee documentation. Both are kept, and the more specific documentation is preferred (`preferred_source`). The conflict is flagged.
- **Monnify** is read from its official pricing table: 1.5% capped at NGN 2,000 for bank transfer, direct debit, local cards and USSD; 4% for international cards (no cap stated); 4% cash collection; payouts NGN 10 / 20 / 40; VAT exclusive; same-day settlement. The table also shows "/ ₦500 FLAT" beside bank transfer and direct debit. Monnify doesn't publish which merchants or transactions that option applies to, so it is recorded and displayed but **not** used in cost estimates.
- Paystack's headline pricing page blocks automated clients. The block is recorded, never bypassed. Paystack is priced from its official support article; its payout fees and settlement timeline stay *unverified* until someone verifies them manually.
- When several official public pages state the same value that differs from a baseline, they are **consolidated into one discrepancy** (and one alert) carrying evidence from every source.
- Missing data is never treated as a zero fee or an unsupported feature.
- NGN and USD amounts are never compared without an explicit exchange-rate assumption.

## Licence and use

Code: MIT. Pricing data comes from providers' official public pages and is quoted minimally as evidence. Pricing Radar is research, not financial advice.
