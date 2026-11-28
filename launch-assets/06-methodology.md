# Methodology

## Sources
Only official provider sources are monitored. Retrieval honours robots.txt, identifies itself, applies a timeout (25 s), up to 2 retries with backoff, and at least 4 s between requests to the same host. Bot challenges, logins and rate limits are recorded and never bypassed.

## Verification statuses
- **Automated extraction**: parsed from an official public source on the stated date.
- **Provider-supplied, authorised**: the Interswitch Payment Gateways baseline, authorised for this project by its creator. It was not independently measured.
- **Manually verified**: a person checked the official page and recorded the evidence.
- **Manual verification required**: automated access isn't available, so the value is unconfirmed and left out of estimates.

## Fee calculation (per transaction)
1. Percentage of the amount.
2. Fixed fee, unless the amount is below the waiver threshold. For example, Paystack waives its NGN 100 below NGN 2,500, so NGN 2,499 costs NGN 37.49 and NGN 2,500 costs NGN 137.50.
3. Minimum, then cap. Both apply per transaction, never to monthly volume.
4. Conditional surcharges, added after the cap. Example: Bachs charges +1.5% for cards issued outside the US and $0.03 for 3-D Secure.
5. Optional VAT. Choose one of: exclude it; add it where the source says pricing is VAT-exclusive; or also assume it where tax treatment isn't disclosed (flagged).
6. Currency conversion happens only with an explicit, editable FX assumption.

## Change detection
Changes are detected like for like on provider, product, country, currency, category, metric, method, card region, network and source. Only value fingerprints are compared. Severity comes from percentage-point change, relative change and monthly impact on illustrative reference scenarios. Thresholds are in `config/severity.json`.

## Discrepancies
- **Baseline vs public**: the approved baseline is kept, and the public page is flagged for review.
- **Cross-source**: both values are kept, the configured preferred source is used for benchmarking, and the conflict is flagged.

## Intelligence rules
Facts, estimates and hypotheses are always labelled. The intelligence never infers merchant behaviour, market share, customer migration, revenue outcomes or competitor intent, and never recommends coordinating prices.
