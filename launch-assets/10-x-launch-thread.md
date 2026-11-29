# X launch thread

1/ I built Pricing Radar: automated competitive intelligence for Nigerian payment gateways. It reads official pricing every morning, detects what changed and explains why it might matter. 🧵

2/ The problem: "1.5%" isn't a price, it's a starting point. Fixed fees, waivers, per-transaction caps, foreign-card surcharges and VAT can make two "1.5%" gateways cost very different amounts.

3/ Pricing Radar monitors 19 official sources across six gateways. Every figure carries its source link, an evidence quote and a verification status.

4/ It compares like for like: same source, country, currency and payment method. A first observation is a baseline, not a change. Reworded pages don't trigger alerts. Failed requests never alter the data.

5/ Its first live scan found three places where a provider's own official pages contradict each other. Those become flagged discrepancies, not quiet guesses.

6/ The merchant cost simulator models your ticket sizes, volumes, currency and VAT assumptions, and it refuses to compare NGN and USD without an explicit FX rate.

7/ Intelligence is rules-based (no paid AI): verified facts, maths, and hypotheses to test, each labelled. No invented market share or competitor intent.

8/ Stack: Python + GitHub Actions + JSON in git + GitHub Pages. Total infrastructure cost: zero.

9/ Independent personal project. I work at Interswitch; this isn't an Interswitch product or communication. Explore it: [your URL]
