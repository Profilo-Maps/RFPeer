# RFPeer

A two-phase pipeline that scrapes government RFP and grant opportunities from 20 public data sources across Canada and the US, then uses the Claude AI Batch API to score each one for relevance to your business profile.

**Phase 1** (`scrape.py`) hits 20 government data APIs, downloads PDFs, extracts text, and stores everything locally in `./intake/`.

**Phase 2** (`evaluate_batch.py`) submits all unscored opportunities to the [Anthropic Batch API](https://docs.anthropic.com/en/api/creating-message-batches) (50% cost vs. standard API), polls until complete, then writes `./output/REPORT.md` — a ranked report with urgency flags, score breakdowns by region, and market intelligence sections.

```
Data Sources (20 APIs)
        ↓
    scrape.py  →  ./intake/  (raw opportunities + PDF text)
        ↓
evaluate_batch.py  →  ./output/REPORT.md  (scored + ranked)
```

---

## Quick Start

### Prerequisites

- Python 3.10+
- [`uv`](https://docs.astral.sh/uv/) package manager
- Anthropic API key (for Phase 2)

### Install

```bash
git clone <repository-url>
cd RFPeer
uv sync
```

### Launch the app (recommended)

The app is the easiest way to use RFPeer. It walks you through writing your evaluation rubric, choosing which sources to scan, scraping, and scoring — then shows the ranked report with download buttons. No command line required.

**Windows — double-click [`run-app.bat`](run-app.bat).** The first launch installs dependencies and opens the app in your browser. Nothing else to set up.

**Any platform — one command:**

```bash
uv run streamlit run app.py
```

You paste your Anthropic API key directly into the app (kept in memory for the session only — never written to disk), so the UI path needs no `.env` file.

### Command line (fallback)

Prefer the terminal, or want to script the pipeline? Run the two phases directly. This path reads its config from files:

```bash
cp .env.example .env                # add your ANTHROPIC_API_KEY
cp profile.example.md profile.md    # describe your business (see Business Profile below)
cp targeting.example.toml targeting.toml   # optional: customize search keywords + priority programs
```

```bash
# Phase 1: scrape opportunities into ./intake/
uv run python scrape.py

# Phase 2: score and rank via Batch API → ./output/REPORT.md
uv run python evaluate_batch.py

# Or run both phases in sequence
bash run.sh
```

**Note:** The Batch API typically completes within an hour. If you run `evaluate_batch.py` before batches finish, it saves state and exits — re-run it to collect results once processing is done.

---

## Business Profile

RFPeer is built around a **configurable business profile** (`profile.md`) that Claude uses to score each opportunity. You own your scoring criteria.

Copy `profile.example.md` to `profile.md` and customize it. The file has four sections:

```markdown
# Business Profile
[Description of your company, what you do, who you serve]

# Relevance Keywords
[Comma-separated terms that signal a relevant opportunity]

# Score 9–10 If
[Specific program types or topics that are a perfect fit]

# Exclusion Criteria
[What to cap at ≤2 — types of work you never do]
```

`profile.md` is gitignored so your business details stay private. `profile.example.md` ships as a reference template.

### Example profile (software & data consultancy)

```markdown
# Business Profile

Example Co. is a small software and data consultancy that helps public-sector
and nonprofit organizations modernize their digital services.

Core capabilities:
- Software Development: web and mobile apps, REST APIs, managed hosting,
  accessible digital government services
- Data & Analytics: data integration, ETL pipelines, dashboards, reporting
- Cloud & Infrastructure: cloud migration, DevOps automation, modernization
- Records & Documents: digitization, search, workflow automation

# Relevance Keywords
software development, web application, API, data integration, ETL, analytics,
dashboard, reporting, cloud migration, modernization, digital services, open data

# Score 9–10 If
Custom software development, data integration or analytics platforms, cloud or
legacy modernization, digital government service delivery, reporting/dashboards

# Exclusion Criteria
Physical construction, civil engineering, janitorial, food services,
staffing, legal services, military hardware, landscaping
```

---

## Data Sources

20 sources across 4 regions. Sources marked **Dead** are registered but return no usable data — they're skipped automatically with a warning.

### Canada (7 sources)

| Source ID | Name | API Type | Auth | Status |
|-----------|------|----------|------|--------|
| `toronto` | Toronto Open Data | CKAN | None | Active |
| `bc_province` | BC Data Catalogue | CKAN | None | Active |
| `ontario` | Ontario Data Catalogue | CKAN | None | Active |
| `canada_open` | Open Canada | CKAN | None | Active |
| `vancouver` | Vancouver Open Data | Opendatasoft | None | Dead — awarded contracts only |
| `canada_grants` | Open Canada Grants (Solr) | Solr | None | Dead — 404 |
| `canada_contracts` | Open Canada Contracts (Solr) | Solr | None | Dead — 404 |

### US Federal (5 sources)

| Source ID | Name | API Type | Auth | Status |
|-----------|------|----------|------|--------|
| `grants_gov` | Grants.gov | REST | None | Active |
| `usaspending` | USAspending.gov | REST | None | Active (intel) |
| `nsf_awards` | NSF Awards API | REST | None | Active (intel) |
| `sam_gov` | SAM.gov Opportunities | REST | API Key (free) | Degraded without key |
| `sbir_gov` | SBIR.gov | REST | None | Dead — DNS failure |

### California (5 sources)

| Source ID | Name | API Type | Auth | Status |
|-----------|------|----------|------|--------|
| `la_data` | Los Angeles Open Data | Socrata | App Token | Active |
| `ca_grants` | California Grants Portal | REST | None | Dead — unreachable |
| `ca_data` | California Open Data | Socrata | App Token | Dead — 404 |
| `sf_data` | San Francisco DataSF | Socrata | App Token | Dead — no procurement data |
| `sd_data` | San Diego Open Data | Socrata | App Token | Dead — 404 |

### New York (3 sources)

| Source ID | Name | API Type | Auth | Status |
|-----------|------|----------|------|--------|
| `nyc_data` | NYC Open Data | Socrata | App Token | Active |
| `nyc_checkbook` | NYC Checkbook | REST | API Key (free) | Active (intel) |
| `ny_state` | New York State Open Data | Socrata | None | Dead — no open solicitations |

**Intel sources** (`usaspending`, `nsf_awards`, `nyc_checkbook`) pull awarded contracts and research grants for market intelligence, not open bidding opportunities.

---

## Configuration

### Environment variables (`.env`)

| Variable | Default | Description |
|----------|---------|-------------|
| `ANTHROPIC_API_KEY` | — | **Required** for Phase 2 |
| `INTAKE_DIR` | `./intake` | Where Phase 1 stores scraped data |
| `OUTPUT_DIR` | `./output` | Where Phase 2 writes results |
| `MIN_SCORE` | `6` | Minimum relevance score (0–10) to include in report |
| `SAM_GOV_API_KEY` | — | Free — register at [open.sam.gov](https://open.sam.gov/api) |
| `SOCRATA_APP_TOKEN` | — | Optional — higher rate limits on Socrata portals |
| `NYC_CHECKBOOK_API_KEY` | — | Free — register at [checkbooknyc.com/api](https://www.checkbooknyc.com/api) |
| `ENABLED_SOURCES` | `all` | Comma-separated source IDs, region names, or `all` |

### Source selection examples

```bash
ENABLED_SOURCES=all                          # all 20 sources (default)
ENABLED_SOURCES=canada                       # all Canadian sources
ENABLED_SOURCES=toronto,sam_gov,grants_gov   # specific sources
ENABLED_SOURCES=canada,us                    # multiple regions
```

---

## Usage

### Phase 1: Scraping

```bash
# Scrape all enabled sources
uv run python scrape.py

# Scrape specific sources
uv run python scrape.py --sources toronto,sam_gov,grants_gov

# Scrape by region
uv run python scrape.py --sources canada

# Intelligence sources only (awarded contracts/grants for market research)
uv run python scrape.py --intel-only

# Override intake directory
uv run python scrape.py --intake-dir /custom/path/intake
```

Takes 5–30 minutes depending on source count and API response times.

### Phase 2: Evaluation

```bash
# Score all unscored opportunities via Batch API
uv run python evaluate_batch.py

# Regenerate REPORT.md from existing scores (no API calls)
uv run python evaluate_batch.py --report-only
```

The Batch API processes all requests asynchronously. On first run, requests are submitted and a `.batch_state.json` file is saved. Re-run the script to collect results once the batch completes (usually within an hour).

### Regenerate report only

```bash
# Rebuild REPORT.md + index.csv from existing score files
uv run python generate_report.py
```

---

## Output

### Intake directory (`./intake/`)

```
intake/
  manifest.json                 # registry of all scraped opportunities
  toronto/
    4716-24-7201/
      raw_data.json             # opportunity metadata
      pdf_text.txt              # extracted PDF text (may be empty)
      status.json               # processing status and timestamps
      score_result.json         # written by Phase 2
      docs/                     # downloaded PDFs
  sam_gov/
    SAM-2026-0001234/
      ...
```

**`manifest.json`**
```json
{
  "scraped_at": "2026-03-18T22:00:00",
  "sources_scanned": ["toronto", "grants_gov", "..."],
  "total_opportunities": 847,
  "opportunities": [
    {"source_id": "toronto", "opportunity_id": "4716-24-7201", "path": "..."}
  ]
}
```

**`score_result.json`** (written by Phase 2)
```json
{
  "relevant": true,
  "score": 8,
  "reason": "Strong alignment with custom software development and data integration capabilities.",
  "key_match": ["software development", "data integration", "dashboard"],
  "opportunity_type": "RFP",
  "summary": "City agency seeking a vendor to build a data integration and reporting platform.",
  "scored_at": "2026-03-18T23:00:00Z",
  "min_score_threshold": 6,
  "passes_threshold": true
}
```

### Output directory (`./output/`)

After Phase 2, relevant opportunities (score ≥ `MIN_SCORE`) are copied here:

```
output/
  REPORT.md          # ranked report (main deliverable)
  index.csv          # spreadsheet summary
  toronto/
    4716-24-7201/
      raw_data.json
      pdf_text.txt
      score_result.json
      summary.md
```

**`REPORT.md`** organizes results by region (Canada / US) and type (urgent, active solicitations, grants, market intelligence), sorted by urgency and score.

---

## Urgency levels

| Level | Days to deadline | Description |
|-------|-----------------|-------------|
| **HIGH** | ≤ 7 days | Act immediately |
| **MEDIUM** | 8–30 days | Plan to submit |
| **LOW** | 31+ days | Track for future |
| **UNKNOWN** | — | No parseable close date |
| **EXPIRED** | Passed | Skipped in evaluation |

---

## Testing

```bash
uv run pytest
uv run pytest -v        # verbose
uv run pytest --cov=.   # with coverage
```

Tests use the [`responses`](https://github.com/getsentry/responses) library to mock HTTP calls — no live API hits during testing.

---

## Project structure

```
RFPeer/
  scrape.py              # Phase 1 — fetch, download, extract, store
  evaluate_batch.py      # Phase 2 — score via Anthropic Batch API
  generate_report.py     # regenerate REPORT.md from existing scores
  models.py              # Opportunity dataclass + urgency logic
  config.py              # source registry and configuration loading
  fetcher.py             # routes fetch calls to source implementations
  intake.py              # writes intake packages to disk
  downloader.py          # downloads PDFs from opportunity URLs
  parser.py              # PDF text extraction (pdfplumber + PyMuPDF fallback)
  run.sh                 # full pipeline (Phase 1 + Phase 2)

  sources/               # one module per API type
    base.py              # shared HTTP client with retry + rate limiting
    ckan.py              # Toronto, BC Province, Ontario, Open Canada
    socrata.py           # LA, NYC, and other Socrata portals
    sam_gov.py           # SAM.gov contract opportunities
    grants_gov.py        # Grants.gov federal grants
    nsf.py               # NSF Awards API (market intel)
    usaspending.py       # USAspending.gov (market intel)
    nyc_checkbook.py     # NYC Checkbook (market intel)
    ...

  profile.example.md     # scoring rubric template (copy → profile.md)
  profile.md             # your rubric — gitignored
  targeting.example.toml # search keywords + priority programs template
  targeting.toml         # your keywords/programs — gitignored
  .env.example           # environment variable template (copy → .env)
  .env                   # your config — gitignored

  pyproject.toml         # project dependencies (uv)
  requirements.txt       # pip-compatible dependency list
  tests/                 # pytest test suite
```

---

## Adapting for your use case

To point RFPeer at a different set of opportunities, you only need to:

1. **Edit `profile.md`** — change who you are, what you do, and what scores high
2. **Edit `targeting.toml`** — set the search keywords each source uses and your priority-programs shortlist (copy from `targeting.example.toml`)
3. **Update `ENABLED_SOURCES`** in `.env` — focus on relevant regions
4. **Adjust `MIN_SCORE`** in `.env` — raise for a tighter filter, lower for more coverage

To add a new data source, register it in `rfpeer/config.py` (`SOURCE_REGISTRY`), add a fetcher module to `rfpeer/sources/`, and wire it up in `rfpeer/fetcher.py`. The intake, evaluation, and reporting pipeline picks it up automatically.

---

## License

Copyright © 2026 Karna Goswami. **All rights reserved.** This repository is published for viewing and evaluation only; no rights to use, copy, modify, or redistribute are granted. See [LICENSE](LICENSE).

---

**RFPeer v2.0** — Built with Python, [uv](https://docs.astral.sh/uv/), and the [Anthropic Batch API](https://docs.anthropic.com/en/api/creating-message-batches).
