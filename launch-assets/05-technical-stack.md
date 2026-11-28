# Technical stack

| Layer | Choice | Why |
|---|---|---|
| Monitoring backend | Python 3.11 (Actions), compatible with 3.9 | Readable, well suited to extraction |
| HTTP and parsing | `requests`, `beautifulsoup4` | Light, widely used |
| Storage | JSON files committed to git | Free, auditable, versioned |
| Scheduling and CI | GitHub Actions (cron + `workflow_dispatch`) | Free for public repositories |
| Hosting | GitHub Pages via `actions/upload-pages-artifact` and `actions/deploy-pages` | Free, static, official actions |
| Frontend | Plain HTML, CSS custom properties, ES modules, hand-written SVG charts | No framework, no build step, no third-party JS |
| Typography | Fraunces (editorial serif), Inter (UI, tabular figures), JetBrains Mono (code) | Editorial fintech tone |
| Alerts | GitHub Issues → GitHub email notifications; optional webhook | No paid email service |
| Testing | pytest, Playwright (Python), shared fee vectors | Unit, integration, live and browser coverage |
| Social image | Pillow (`scripts/make_og_image.py`) | Deterministic and reproducible |

No paid APIs, databases, LLMs or third-party automation subscriptions are needed.
