#!/bin/bash

# RFPeer — Multi-Jurisdiction Opportunity Scanner
# Full pipeline: Phase 1 (scrape) + Phase 2 (evaluate)
# Usage: bash run.sh

set -e

echo ""
echo "==============================================="
echo "RFPeer — Multi-Jurisdiction Opportunity Scanner"
echo "==============================================="
echo ""

# Check required env
if [ -z "$ANTHROPIC_API_KEY" ]; then
  # Try loading from .env
  if [ -f ".env" ]; then
    export $(grep -E '^ANTHROPIC_API_KEY=' .env | xargs)
  fi
  if [ -z "$ANTHROPIC_API_KEY" ]; then
    echo "ERROR: ANTHROPIC_API_KEY not set. Add it to .env or export it before running."
    exit 1
  fi
fi

echo "Starting full pipeline..."
echo ""

# Phase 1: Scraping
echo "[$(date '+%H:%M:%S')] === PHASE 1: SCRAPING ==="
echo "[$(date '+%H:%M:%S')] Fetching opportunities from enabled sources..."
echo ""

if VIRTUAL_ENV="" uv run python scrape.py; then
  echo ""
  echo "[$(date '+%H:%M:%S')] ✓ Phase 1 complete. Opportunities saved to ./intake/"
else
  echo ""
  echo "[$(date '+%H:%M:%S')] ✗ Phase 1 failed. Exiting."
  exit 1
fi

echo ""

# Phase 2: Evaluation
echo "[$(date '+%H:%M:%S')] === PHASE 2: EVALUATION ==="
echo "[$(date '+%H:%M:%S')] Scoring opportunities via Batch API (claude-sonnet-4-6)..."
echo ""

if VIRTUAL_ENV="" uv run python evaluate_batch.py; then
  echo ""
  echo "[$(date '+%H:%M:%S')] ✓ Phase 2 complete. Results saved to ./output/"
else
  echo ""
  echo "[$(date '+%H:%M:%S')] ✗ Phase 2 failed. Exiting."
  exit 1
fi

echo ""
echo "==============================================="
echo "RFPeer Pipeline Complete"
echo "==============================================="
echo ""
echo "Results:"
echo "  Phase 1 (Scrape):   ./intake/manifest.json"
echo "  Phase 2 (Evaluate): ./output/REPORT.md"
echo ""
echo "Next steps:"
echo "  1. Review ./output/REPORT.md"
echo "  2. Check URGENT opportunities (deadline ≤ 7 days)"
echo "  3. Prepare submissions for top-scoring RFPs"
echo ""
