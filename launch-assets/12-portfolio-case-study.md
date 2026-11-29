# Case study — Pricing Radar

**Role:** Product owner, data and systems architect, builder · **Type:** Independent marketing engineering project · **Status:** Live, monitoring daily

## Context
Competitive pricing intelligence in payments is usually a manual, occasional and fragile process. In Nigeria's gateway market, a headline rate hides fixed fees, caps, waivers, foreign-card surcharges, payout costs and differences in how settlement is defined. These are the things that decide a merchant's real cost, and therefore which messages hold up in the market.

## Objective
Build commercial growth infrastructure: a system that continuously answers "what does each gateway charge, how do we know, what changed, and what might it mean?" with evidence a commercial leader can trust.

## Approach
1. **Define the truth model before the UI.** Every fact is an observation with a source, an evidence quote, a timestamp and a verification status. Collection fees and payout fees are separate, as are balance availability and bank settlement, and Nigerian and other-country rates.
2. **Engineer for honesty.**
   - Missing data is never zero.
   - A first observation is a baseline, not a change.
   - Reworded pages never trigger alerts.
   - Blocked sources stay blocked; bot protection is not bypassed.
   - Provider-supplied data is stored apart from public observations, and differences become reviewable discrepancies.
3. **Apply the same rules to everyone.** Any provider can be the benchmark; the same thresholds and fee engine apply to all.
4. **Make it decision-ready.** A cost simulator models real merchant scenarios. Intelligence keeps facts, estimates and hypotheses separate. Alerts reach the inbox through GitHub's own notifications.
5. **Run on zero infrastructure cost.** GitHub Actions, JSON in git and GitHub Pages.

## What it does today (verified)
- Monitors 19 official sources across six gateways. On GitHub's runners 18 are retrieved automatically; 1 (Paystack's headline page) is bot-protected and logged, never bypassed.
- All six providers are priced from official sources; the first live baseline (28 Nov 2026) had 140 observations and grows with every scan.
- The first scan found three conflicts between a provider's own official pages (Bachs).
- The full automated suite passes in CI on GitHub, including 9 Playwright browser tests.

## What I'd highlight to a commercial leader
- The interesting findings weren't price changes. They were **inconsistencies in providers' own public communication**, which is exactly what manual comparison misses.
- The simulator shows why "cheapest" depends on ticket-size mix: capped and fixed-fee structures swap places across ticket sizes.

## Limitations
Published standard pricing only. Some sources need manual verification. Feature and reliability claims are reported as published, not tested.

_Disclosure: independent personal project. The creator works at Interswitch; this is not an Interswitch product or communication._
