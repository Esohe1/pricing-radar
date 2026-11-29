# LAUNCH — publishing Pricing Radar

Every step below happens in a web browser or in **GitHub Desktop**, a free point-and-click app. You don't need a terminal or any coding.

Time needed: about 20 minutes.

---

## 1. Put the code on GitHub

**Option A: GitHub Desktop (recommended; keeps the history and the prepared branch)**

1. Install GitHub Desktop from <https://desktop.github.com> and sign in with your GitHub account.
2. **File → Add Local Repository…** and select the `pricing-radar` project folder.
3. The project has two branches:
   - `main`: a short starter commit (README, LAUNCH, licence).
   - `pricing-radar-v1`: the complete application, which is what the folder currently shows.

   Open the **Current Branch** menu and switch to **main** first.
4. Click **Publish repository**:
   - Name: `pricing-radar`. This name becomes part of your site URL.
   - **Untick "Keep this code private".** GitHub Pages on a free account needs a public repository.

   Then switch **Current Branch** back to `pricing-radar-v1` and click **Publish branch**.
5. Click **Create Pull Request**. GitHub opens in your browser. Review the changes and click **Create pull request**. Wait for the **CI** check to go green; it runs every test, including the browser tests. Then click **Merge pull request**.

**Option B: upload in the browser**

1. On github.com click **New repository**, name it `pricing-radar`, set it to **Public** and create it.
2. Click **uploading an existing file**.
3. Drag in the *contents* of the project folder. Leave out `.venv` and `_site`. On a Mac, press **Cmd + Shift + .** in Finder so the hidden `.github` folder shows, and make sure you include it.
4. Commit directly to `main`.

## 2. Turn on GitHub Pages

1. In the repository, open **Settings → Pages**.
2. Under **Build and deployment → Source**, choose **GitHub Actions**.

## 3. Check workflow permissions

1. Open **Settings → Actions → General**.
2. Under **Actions permissions**, allow all actions (the default).
3. Under **Workflow permissions**, choose **Read and write permissions** and click **Save**. The workflows already request only the permissions they need for each job; this setting just makes sure GitHub allows them.
4. If you add a **branch protection rule** to `main` that requires pull requests, the daily data commit will be rejected. Either don't protect `main`, or allow GitHub Actions to bypass the rule.

## 4. Run the first live scan

1. Open the **Actions** tab. If GitHub asks, click **I understand my workflows, go ahead and enable them**.
2. Choose **Daily pricing monitor → Run workflow → Run workflow**.
3. The run installs dependencies, runs the tests, reads all 19 official sources, detects changes, updates the history, commits the data and deploys the site. It takes about 2–4 minutes.
4. The first run opens one **source discrepancy** issue for each conflict between official sources. These are real findings:
   - Interswitch's public blog posts list different international/AMEX rates from the approved baseline.
   - Bachs's pricing page and fee documentation disagree.

## 5. Get your public website URL

- When the run finishes, its **deploy** job shows the URL. **Settings → Pages** also shows "Your site is live at …".
- The URL is `https://<your-username>.github.io/pricing-radar/`.
- Using a custom domain? Add a repository **variable** named `SITE_URL` (Settings → Secrets and variables → Actions → **Variables** → New variable) with the full URL ending in `/`. Social previews will then use the correct absolute image URL.

## 6. Turn on email alerts (free, built into GitHub)

Alerts arrive as GitHub Issues. GitHub emails you about them automatically.

1. At the top of the repository, click **Watch → Custom**, tick **Issues** and click **Apply**. You can choose **All Activity** instead.
2. Open <https://github.com/settings/notifications>:
   - Under **Default notifications email**, confirm your address.
   - Under **Subscriptions → Watching**, tick **Email**.
3. Optional: add a filter in your email client for messages from `notifications@github.com` with "Pricing Radar" in the subject.

You'll receive four kinds of alert, each with its own label:

| Label | What it means |
|---|---|
| `pricing-change` | A verified material pricing change. Includes the previous and new values, absolute and relative change, evidence, severity, merchant impact estimate, commercial implications and next actions. |
| `source-discrepancy` | Official sources disagree. |
| `system-failure` | An unexpected retrieval or extraction failure, or a workflow error. |
| `weekly-brief` | The Monday market intelligence brief. |

## 7. Test the email notifications

1. Go to **Actions → Test alert (TEST notification) → Run workflow**.
2. It runs the real pipeline on saved test data in a temporary folder, simulates a Paystack price change and opens an issue titled **"[TEST] [Pricing Radar] …"** with the `test-alert` label.
3. If you completed step 6, you should get an email within a minute or two. Close the issue afterwards.
4. TEST alerts never touch `data/`. The workflow checks this as its last step, and TEST events never appear in the live pricing history.

## 8. Optional: Slack or Discord webhook

1. Create an incoming webhook in Slack (Apps → Incoming Webhooks) or Discord (Channel settings → Integrations → Webhooks) and copy the URL.
2. In GitHub, go to **Settings → Secrets and variables → Actions → New repository secret**.
3. Name it `RADAR_WEBHOOK_URL` and paste the URL as the value.
4. Run the **Test alert** workflow to confirm it works. Everything still works without a webhook.

## 9. Personalise the About page

Open `config/site.json` on github.com, click the pencil icon, edit `creator` (name, title, bio, linkedin, website, email_public) and commit. The **Deploy site** workflow republishes automatically.

## 10. Fill the manual verification queue (optional, recommended)

Paystack's headline pricing page blocks automated clients, so Paystack's payout fees and settlement timeline are queued for manual verification. Monnify is now read automatically from its official pricing table. To add verified figures:

1. Open the official page in your own browser.
2. Edit `data/manual/manual_records.json` on github.com:
   - Replace the record's `value` with the published figures. Use the same shape as the other fee values, for example `{"kind": "fee", "status": "published", "percent": 1.5, "cap": 2000, "cap_currency": "NGN", "cap_status": "stated", "text": "1.5% capped at NGN 2,000"}`.
   - Set `verification_status` to `manually_verified` and fill in `verified_by`, `verified_on` (ISO date) and a short `evidence` quote.
3. Commit. The next run prices that provider and labels it "Manually verified".

---

## What runs automatically

| When | Workflow | What it does |
|---|---|---|
| Daily 07:15 UTC (08:15 WAT) | Daily pricing monitor | Install → test → retrieve → validate → compare → detect → intelligence → persist history → build → deploy; issues for material changes, discrepancies and failures |
| Mondays 07:35 UTC (08:35 WAT) | Weekly intelligence brief | Brief published to the dashboard and posted as an issue |
| Every push or pull request | CI | All tests, including Playwright browser tests and a production build |
| Code pushed to `main` | Deploy site | Rebuilds and redeploys the dashboard |
| Manual | Test alert | A clearly labelled TEST issue (and webhook) from isolated data |

GitHub may start scheduled runs a few minutes late. GitHub also pauses scheduled workflows in public repositories after 60 days with no repository activity; the daily data commits normally count as activity.

## Verified features

See `launch-assets/07-implementation-and-test-results.md` for details and dates.

- On GitHub's runners, live retrieval succeeds for 18 of 19 official sources. Only paystack.com/pricing is bot-protected; it is logged, never bypassed. All six providers are priced from official sources.
- Every automated test passes in CI on GitHub: unit, integration, export-boundary and workflow tests, plus the 9 Playwright browser tests and a production build.
- The JavaScript fee engine matches all 25 shared test vectors in a real browser.
- All 16 dashboard routes render with no console errors under a `/pricing-radar/` sub-path.
- No horizontal scrolling at 375 px phone width.
- The simulator, compare filters, CSV and report exports, benchmark switching, mobile drawer and theme toggle all work.
- An isolated simulated price change is detected, with correct severity, impact estimate and deduplication. It never touches the live history.

## Known limitations

- Playwright browser tests run in the **CI** workflow on GitHub rather than on the build machine, which has too little free disk space for Chromium.
- **Monnify's "₦500 FLAT" option** is shown beside its 1.5% capped bank-transfer and direct-debit rate. Monnify doesn't publish who qualifies, so estimates use 1.5% capped at NGN 2,000. Confirm with Monnify before quoting the flat option.
- Paystack's transfer fees and settlement timeline are not in its accessible support article, so they show as unverified or not disclosed (step 10).
- Only published standard pricing is covered; negotiated rates are not visible.
- Feature availability reflects what providers publish. "Not verified" means no monitored source confirms it either way.
- Extraction depends on page structure. If a provider redesigns a page, the run reports an extraction failure (a `system-failure` issue) rather than a price change, and the matching parser in `radar/collectors/` needs updating.
- Reliability and security claims, such as Interswitch's reported 99.8% success rate, are shown as provider claims and were not measured independently.
- The FX default (NGN 1,500 per USD) is only an illustration. Visitors can edit it in the simulator.

## Settings you must configure by hand

1. Make the repository public (step 1).
2. Set Pages → Source to **GitHub Actions** (step 2).
3. Set workflow permissions to **Read and write** (step 3).
4. Enable workflows and run the first scan (step 4).
5. Watch the repository and turn on email notifications (step 6).
6. Optional: the `RADAR_WEBHOOK_URL` secret, the `SITE_URL` variable, your creator details and manual verification records.
