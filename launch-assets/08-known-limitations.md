# Known limitations

1. **Bot-protected source.** Paystack's headline pricing page blocks automated clients. Pricing Radar doesn't bypass this; Paystack is priced from its official support article, and its payout fees and settlement timeline stay unverified until checked manually.
2. **Monnify's ₦500 flat option has no published conditions.** Monnify's pricing table shows "/ ₦500 FLAT" beside its 1.5% capped bank-transfer and direct-debit rate but doesn't say who qualifies. It is displayed, not used in estimates.
3. **Published standard pricing only.** Negotiated, enterprise and promotional rates aren't visible.
4. **Feature claims are not tested.** Statuses reflect what providers publish; "not verified" means no monitored source confirms it either way.
5. **Reliability claims are not measured.** Figures such as a reported 99.8% success rate are shown as provider claims.
6. **Layout sensitivity.** If a page is redesigned, the result is an extraction failure and a system-failure alert, never a guessed value. The parser then needs a small update.
7. **The FX default is only an illustration** (NGN 1,500 per USD). Users must set their own.
8. **No historical changes yet.** History builds up from 28 November 2026, and the dashboard says so honestly.
9. **GitHub scheduling.** Cron runs can start late, and GitHub pauses schedules in public repositories after 60 days with no activity.
