# Known limitations

1. **Bot-protected sources.** Monnify's pricing and developer pages, and Paystack's headline pricing page, block automated clients. Pricing Radar doesn't bypass this, so Monnify stays unverified until a manual record is added.
2. **Published standard pricing only.** Negotiated, enterprise and promotional rates aren't visible.
3. **Feature claims are not tested.** Statuses reflect what providers publish; "not verified" means no monitored source confirms it either way.
4. **Reliability claims are not measured.** Figures such as a reported 99.8% success rate are shown as provider claims.
5. **Layout sensitivity.** If a page is redesigned, the result is an extraction failure and a system-failure alert, never a guessed value. The parser then needs a small update.
6. **The FX default is only an illustration** (NGN 1,500 per USD). Users must set their own.
7. **No historical changes yet.** History builds up from 28 November 2026, and the dashboard says so honestly.
8. **Browser tests** run in CI. They couldn't run on the build machine because of disk space.
9. **GitHub scheduling.** Cron runs can start late, and GitHub pauses schedules in public repositories after 60 days with no activity.
