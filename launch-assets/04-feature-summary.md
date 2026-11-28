# Feature summary

## Data collection
- Six providers and 19 official sources: pricing pages, support articles, documentation, product pages, blogs and status pages.
- Extracts local and international fees, card-network-specific rates, issuer-region surcharges, fixed fees, caps, minimums, waivers, VAT, virtual account charges, setup and monthly fees, payout and withdrawal fees, settlement and balance-availability timelines, payment methods, capabilities, and published reliability and security claims.
- Each observation records source URL, evidence quote, timestamp, source type and verification status.
- Feature status uses five values: available, unavailable, coming soon, not disclosed, unverified.
- Manual verification records cover sources that block automated access.

## History and change detection
- Latest observations, distinct-value history, approved baselines, change events, discrepancies, failures, run log, source registry, and daily and weekly reports.
- First observations count as baselines, not changes. Wording changes don't trigger events. A missing field is treated as an extraction gap and the last value is kept. Failed requests never change records.
- Event IDs are stable, so runs are deduplicated and history stays in date order.

## Alerts
- GitHub Issues for material changes: provider, method, previous and new value, absolute and relative change, evidence, date, severity, merchant impact estimate, commercial implications and next actions.
- Separate issues for source discrepancies, system failures and the weekly brief.
- An optional Slack/Discord webhook through a repository secret.
- A manual TEST workflow, quarantined from the live history.

## Intelligence
- Baseline insights are generated even before any changes exist: pricing structure, cap thresholds, fixed-fee effects, international spread, settlement definitions, VAT transparency, source discrepancies and coverage gaps.
- Change insights cover what changed, why it may matter, affected segments, acquisition and retention implications, positioning, questions to investigate, actions, evidence and confidence.
- A benchmark position panel applies the same criteria whichever provider is the benchmark.

## Merchant Cost Simulator
- Inputs: amount, monthly count, payment method, network, issuer region, transaction and settlement currency, FX assumption, VAT mode, 3-D Secure, negotiated rates, ticket-size distribution and benchmark.
- Outputs: fee per transaction, effective rate, monthly and annual fees, net proceeds, difference against the benchmark, break-even ticket sizes, cap and fixed-fee impact, two charts, and CSV and Markdown report downloads.
- Presets for SME, e-commerce, subscriptions, large enterprise and international businesses.

## Dashboard
- Sections A to K: overview, profiles, compare, simulator, intelligence, history, alerts (with a TEST area), weekly briefs, system health, methodology and about.
- Light and dark modes, a desktop sidebar, a mobile drawer, keyboard navigation and a skip link, honest empty states, and social preview metadata.
