# Pricing Radar — Executive overview

**Pricing Radar** is an automated competitive intelligence and commercial benchmarking platform for Nigerian payment gateways. *Intelligence behind every transaction.* Published by Ese HQ — Marketing, Engineered.

## In one paragraph
Every morning, Pricing Radar reads 19 official sources from six payment providers: Interswitch Payment Gateways, Paystack, Flutterwave, Monnify, SeerBit and Bachs. It turns what it reads into structured observations, each with its source and supporting evidence, and compares them like for like against its history. It flags genuine pricing changes and conflicts between official sources, and generates commercial intelligence with facts, estimates and hypotheses labelled separately. Everything is published to a public dashboard with a merchant cost simulator. Alerts arrive as GitHub Issues, which GitHub emails to watchers. The whole system runs on free infrastructure: GitHub Actions, JSON files kept in git, and GitHub Pages.

## Why it matters
Headline percentages hide the real economics of payment processing. Fixed fees, waivers, per-transaction caps, issuer-region surcharges and VAT treatment can make two "1.5%" gateways cost very different amounts for the same merchant. Pricing Radar makes those differences visible, traceable and current.

## What makes it credible
- Every figure links to an official source, carries an evidence quote and states how it was verified.
- Provider-supplied reference data (the Interswitch baseline) is stored apart from automated public observations and is never overwritten by them.
- Missing data is never treated as zero; currencies are never mixed without an explicit assumption.
- The same rules and thresholds apply to every provider, and any provider can be chosen as the benchmark.
- Blocked sources are recorded as blocked. Bot protection is never bypassed.

## Status at publication
- On GitHub's runners, live retrieval works for 18 of 19 sources; only Paystack's headline pricing page is protected by a bot challenge, which is never bypassed.
- All six providers are priced from official sources.
- The first live scan found three places where Bachs's own official pages disagree with each other.
- No historical price changes have been observed yet. Monitoring started 28 November 2026, and the first observation of each value is recorded as a baseline, not a change.

_Disclosure: independent personal project. The creator works at Interswitch; this is not an official Interswitch product or communication._
