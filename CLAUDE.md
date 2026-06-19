# RFPeer — Multi-Jurisdiction RFP & Grant Intelligence Tool
NEVER READ MY .env
## Two-Phase Architecture
- Phase 1 (`scrape.py`): Python scraper that fetches opportunities to `./intake/`
- Phase 2 (`evaluate_batch.py`): Uses Anthropic Batch API (claude-sonnet-4-6, 50% cost savings) to score opportunities and write to `./output/`

## Project Structure
- `scrape.py` — Phase 1 CLI entrypoint
- `evaluate_batch.py` — Phase 2 CLI entrypoint
- `generate_report.py` — Report regeneration CLI
- `rfpeer/` — Core library package (config, models, fetcher, intake, downloader, parser)
- `rfpeer/sources/` — Source scraper implementations (20 sources)
- `tests/` — Test suite

## Key Files
- `./intake/manifest.json` — list of all scraped opportunities (Phase 1 output)
- `./intake/<source_id>/<opportunity_id>/raw_data.json` — opportunity metadata
- `./intake/<source_id>/<opportunity_id>/pdf_text.txt` — extracted PDF text
- `./intake/<source_id>/<opportunity_id>/status.json` — processing status
- `./output/REPORT.md` — final ranked report (Phase 2 output)

## Evaluation Rules
- Score threshold: MIN_SCORE from .env (default 6)
- Relevance criteria live in profile.md (scoring rubric) and targeting.toml (search keywords)
- Write score_result.json for EVERY opportunity (even irrelevant ones, for audit trail)
- Only copy to ./output/ if score >= threshold

## Running
- Phase 1: `uv run python scrape.py` (or `uv run python scrape.py --sources toronto,sam_gov`)
- Phase 2: `uv run python evaluate_batch.py` (requires ANTHROPIC_API_KEY in .env)
- Full pipeline: `bash run.sh`

## Source Status (as of 2026-03-19)
- **Active:** toronto, bc_province, ontario, canada_open, grants_gov, usaspending, nsf_awards, la_data, nyc_data, nyc_checkbook
- **Degraded (no API key):** sam_gov, la_data, nyc_data — rate limits apply; add keys to .env
- **Dead:** vancouver (awarded contracts only), canada_grants, canada_contracts (Solr 404), sbir_gov (DNS failure), ca_grants (unreachable), ca_data, sf_data, sd_data (Socrata 404), ny_state (no open solicitations)


## Testing
- `uv run pytest` from project root
- Tests use `responses` library to mock HTTP calls — no live API hits in tests

## Package Management
ALWAYS USE UV FOR LIBRARY AND ENVIRONMENT MANAGEMENT
uv init: Create a new Python project.
uv add: Add a dependency to the project.
uv remove: Remove a dependency from the project.
uv sync: Sync the project's dependencies with the environment.
uv lock: Create a lockfile for the project's dependencies.
uv run: Run a command in the project environment.