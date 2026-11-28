# Solution architecture

```mermaid
flowchart LR
  subgraph GH[GitHub Actions · daily 07:15 UTC · weekly Mon 07:35 UTC]
    C[Provider collectors<br/>Python · robots-aware] --> V[Validate & normalise]
    V --> X[Like-for-like change detection<br/>+ discrepancy rules]
    X --> I[Rules-based intelligence]
    X --> A[Alert dispatcher<br/>dedup ledger + issue markers]
    I --> P[Public export boundary<br/>allow-list + secret scan]
  end
  S[(19 official sources)] --> C
  B[(Approved baseline)] --> X
  M[(Manual verification records)] --> X
  X <--> D[(JSON history in git)]
  A --> GI[GitHub Issues → email]
  A -.optional.-> WH[Slack / Discord webhook]
  P --> W[GitHub Pages · static dashboard]
```

## Components
| Component | Responsibility |
|---|---|
| `config/providers.json` | Source registry. A new provider is a config entry plus a collector class. |
| `radar/http.py` | Polite fetching: robots.txt, identifying user agent, timeouts, bounded retries with backoff, per-host rate limit, bot-wall detection (never bypassed), UTF-8 handling. |
| `radar/collectors/*` | Provider-specific extraction with anchored patterns. If a layout changes, the result is an extraction failure, not a guessed value. |
| `radar/models.py` | Observation schema, like-for-like keys, value fingerprints. |
| `radar/detect.py` | Baseline handling, change events, extraction-gap protection, severity, impact estimates, discrepancies. |
| `radar/fees.py` + `site/assets/js/fees.js` | The same transaction-level fee engine in Python and JavaScript, checked against shared vectors. |
| `radar/pricing_model.py` | Builds fee schedules from the baseline and the latest observations, with source preference rules. |
| `radar/intelligence.py` | Insights that keep facts, estimates and hypotheses separate. |
| `radar/alerts.py` | GitHub Issues and webhook, with two layers of deduplication. |
| `radar/publish.py` | Allow-listed public export, secret scanning, sub-path-safe static build. |
| `site/` | Dashboard written in plain HTML/CSS/ES modules. No framework, no build step, no third-party JS. |

## Design decisions
- **Git as the database.** Free, auditable, versioned and readable in the browser.
- **Deploy inside the monitoring workflow.** Commits made with `GITHUB_TOKEN` don't trigger other workflows, so the run that updates the data also deploys the site.
- **Concurrency group** `pricing-radar-data` means only one data-writing run happens at a time.
- **Least privilege.** Workflows default to read-only, and each job requests only what it needs (`contents: write`, `issues: write`, or `pages: write` plus `id-token: write`).
