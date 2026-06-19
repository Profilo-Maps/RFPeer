#!/usr/bin/env python3
"""Phase 1 CLI orchestrator for RFPeer.

Fetches opportunities from multiple sources, filters expired opportunities,
downloads documents, extracts PDF text, and saves intake packages.

Usage:
    python scrape.py                                    # Fetch all enabled sources
    python scrape.py --sources toronto,sam_gov          # Fetch specific sources
    python scrape.py --sources canada,us                # Fetch by group
    python scrape.py --intel-only                       # Fetch usaspending, nsf_awards
    python scrape.py --intake-dir ./custom/intake       # Override intake directory
"""

import argparse
import json
import logging
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Any

from tqdm import tqdm

from rfpeer.config import load_config, get_enabled_sources, SOURCE_REGISTRY
from rfpeer.fetcher import _fetch_source, deduplicate
from rfpeer.intake import save_raw_package, write_intake_manifest
from rfpeer.downloader import download_documents
from rfpeer.parser import extract_text
from rfpeer.models import Opportunity

# Setup logging — use a simple format so tqdm bars don't get clobbered
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    force=True,
)
logger = logging.getLogger(__name__)


def _check_existing_intake(intake_dir: str) -> Dict[str, Any]:
    """Scan manifest.json for existing opportunities and mark expired.

    Reads the intake manifest if it exists and:
    - Reports total existing opportunities
    - Identifies and logs expired opportunities
    - Returns summary of existing state

    Args:
        intake_dir: Path to intake directory

    Returns:
        Dictionary with:
        - 'exists': bool indicating if manifest exists
        - 'total': count of existing opportunities
        - 'expired_count': count of expired opportunities
    """
    intake_path = Path(intake_dir)
    manifest_path = intake_path / "manifest.json"

    result = {
        "exists": False,
        "total": 0,
        "expired_count": 0,
    }

    if not manifest_path.exists():
        logger.info(f"No existing intake manifest at {manifest_path}")
        return result

    try:
        with open(manifest_path, "r") as f:
            manifest = json.load(f)

        opps = manifest.get("opportunities", [])
        result["exists"] = True
        result["total"] = len(opps)

        # Check for expired opportunities
        expired = 0
        for opp_entry in opps:
            opp_path = Path(opp_entry.get("path", ""))
            if opp_path.exists():
                status_file = opp_path / "status.json"
                if status_file.exists():
                    with open(status_file, "r") as f:
                        status = json.load(f)
                        if status.get("urgency") == "EXPIRED":
                            expired += 1

        result["expired_count"] = expired

        logger.info(
            f"Existing intake: {result['total']} opportunities "
            f"({expired} expired)"
        )

    except Exception as e:
        logger.warning(f"Could not read existing manifest: {e}")

    return result


def _check_credentials(cfg: Dict[str, Any], enabled: List[str]) -> Dict[str, str]:
    """Check API credentials for each enabled source.

    Logs status for each source:
    - OK: has required credentials
    - DEGRADED: source works without auth but can be slow
    - SKIP: source requires auth but no credentials provided

    Args:
        cfg: Configuration dict with api_keys
        enabled: List of enabled source IDs

    Returns:
        Dictionary mapping source_id to status ("OK", "DEGRADED", "SKIP")
    """
    statuses = {}
    api_keys = cfg.get("api_keys", {})

    for source_id in tqdm(enabled, desc="Checking credentials", unit="source", ncols=80, leave=False):
        if source_id not in SOURCE_REGISTRY:
            statuses[source_id] = "SKIP"
            continue

        source_config = SOURCE_REGISTRY[source_id]

        # Dead APIs — skip entirely
        if source_config.get("dead"):
            reason = source_config.get("dead_reason", "API unavailable")
            statuses[source_id] = "DEAD"
            logger.warning(f"✗ {source_id}: DEAD ({reason})")
            continue

        # Intel-only sources — fetched but flagged as market intelligence, not open bids
        if source_config.get("intel_only"):
            statuses[source_id] = "INTEL"
            logger.info(f"◆ {source_id}: INTEL (spending transparency / awarded records)")
            continue

        auth = source_config.get("auth")

        if auth is None:
            statuses[source_id] = "OK"
            logger.info(f"✓ {source_id}: OK (no auth required)")
        elif auth == "api_key":
            key_name = f"{source_id}_api_key" if source_id != "nyc_checkbook" else "nyc_checkbook"
            if api_keys.get(key_name) or api_keys.get("sam_gov"):
                statuses[source_id] = "OK"
                logger.info(f"✓ {source_id}: OK (API key found)")
            else:
                statuses[source_id] = "DEGRADED"
                logger.warning(
                    f"⚠ {source_id}: DEGRADED (no API key, rate limits apply)"
                )
        elif auth == "app_token":
            if api_keys.get("socrata"):
                statuses[source_id] = "OK"
                logger.info(f"✓ {source_id}: OK (app token found)")
            else:
                statuses[source_id] = "DEGRADED"
                logger.warning(
                    f"⚠ {source_id}: DEGRADED (no app token, rate limits apply)"
                )
        else:
            statuses[source_id] = "OK"

    return statuses


def _filter_expired(opportunities: List[Opportunity]) -> List[Opportunity]:
    """Filter out expired opportunities.

    Args:
        opportunities: List of opportunities to filter

    Returns:
        List of non-expired opportunities
    """
    active = [
        opp for opp in tqdm(opportunities, desc="Filtering expired", unit="opp", ncols=80, leave=False)
        if not opp.is_expired()
    ]
    expired = len(opportunities) - len(active)

    if expired > 0:
        logger.info(f"Filtered {expired} expired opportunities")

    return active


def _log_urgency_breakdown(opportunities: List[Opportunity]) -> None:
    """Log breakdown of opportunities by urgency.

    Args:
        opportunities: List of opportunities to analyze
    """
    urgency_counts: Dict[str, int] = defaultdict(int)

    for opp in tqdm(opportunities, desc="Analyzing urgency", unit="opp", ncols=80, leave=False):
        urgency = opp.urgency()
        urgency_counts[urgency] += 1

    logger.info("Urgency breakdown:")
    for urgency in ["HIGH", "MEDIUM", "LOW", "UNKNOWN"]:
        count = urgency_counts.get(urgency, 0)
        if count > 0:
            logger.info(f"  {urgency}: {count}")


def main():
    """Main Phase 1 orchestrator.

    Execution flow:
    1. Parse CLI arguments
    2. Load config from .env
    3. Check existing intake (report summary)
    4. Check credentials (log OK/DEGRADED/SKIP for each source)
    5. Fetch all opportunities from enabled sources
    6. Filter out expired opportunities
    7. Log urgency breakdown
    8. Download documents for each opportunity
    9. Extract PDF text
    10. Save intake packages
    11. Write manifest.json
    12. Print final summary
    """
    parser = argparse.ArgumentParser(
        description="Phase 1: Fetch and scrape opportunities"
    )
    parser.add_argument(
        "--sources",
        type=str,
        help="Comma-separated source IDs or group names (e.g., 'toronto,sam_gov' or 'canada,us')",
    )
    parser.add_argument(
        "--intake-dir",
        type=str,
        help="Override intake directory (default from .env INTAKE_DIR)",
    )
    parser.add_argument(
        "--intel-only",
        action="store_true",
        help="Only fetch usaspending and nsf_awards (intelligence sources)",
    )

    args = parser.parse_args()

    # Load configuration
    cfg = load_config()
    intake_dir = args.intake_dir or cfg["intake_dir"]

    logger.info("=" * 60)
    logger.info("RFPeer Phase 1: Scrape & Fetch")
    logger.info("=" * 60)

    # Determine enabled sources
    if args.intel_only:
        enabled = ["usaspending", "nsf_awards"]
        logger.info("Intel-only mode: fetching usaspending, nsf_awards")
    elif args.sources:
        enabled = get_enabled_sources(args.sources)
        logger.info(f"Fetching {len(enabled)} sources: {', '.join(enabled)}")
    else:
        enabled = get_enabled_sources()
        logger.info(f"Fetching all {len(enabled)} sources")

    # Check existing intake
    existing = _check_existing_intake(intake_dir)

    # Check credentials
    logger.info("Checking credentials...")
    cred_statuses = _check_credentials(cfg, enabled)

    # Fetch opportunities — one progress bar per source
    logger.info(f"Fetching opportunities from {len(enabled)} sources...")
    all_raw: List[Opportunity] = []
    with tqdm(enabled, desc="Fetching sources", unit="source", ncols=80) as src_bar:
        for source_id in src_bar:
            src_bar.set_postfix_str(source_id)
            if cred_statuses.get(source_id) == "DEAD":
                continue
            try:
                opps = _fetch_source(source_id)
                all_raw.extend(opps)
            except Exception as e:
                logger.warning(f"Error fetching {source_id}: {e}")
    opportunities = deduplicate(all_raw)
    logger.info(f"Fetched {len(opportunities)} opportunities (after deduplication)")

    # Filter expired
    opportunities = _filter_expired(opportunities)
    logger.info(f"After filtering expired: {len(opportunities)} opportunities")

    # Log urgency breakdown
    _log_urgency_breakdown(opportunities)

    # Process each opportunity — progress bar with live status
    logger.info("Processing opportunities (download docs, extract text, save)...")
    processed_count = 0
    failed_count = 0

    with tqdm(opportunities, desc="Processing", unit="opp", ncols=80) as opp_bar:
        for opp in opp_bar:
            label = f"{opp.source_id}/{opp.opportunity_id[:20]}"
            opp_bar.set_postfix_str(label)
            try:
                # Create temp docs directory for this opportunity
                intake_path = Path(intake_dir)
                opp_temp_docs = (
                    intake_path / ".temp" / opp.source_id / opp.opportunity_id / "docs"
                )
                opp_temp_docs.mkdir(parents=True, exist_ok=True)

                # Download documents
                dl_result = download_documents(opp, opp_temp_docs)
                downloaded_paths = [str(p) for p in dl_result["downloaded"]]
                auth_required = len(dl_result["auth_required"]) > 0

                # Extract PDF text
                pdf_texts = []
                for pdf_path in downloaded_paths:
                    try:
                        text = extract_text(pdf_path)
                        if text:
                            pdf_texts.append(text)
                    except Exception as e:
                        logger.debug(f"Error extracting text from {pdf_path}: {e}")

                # Save intake package
                save_raw_package(
                    opp,
                    intake_dir,
                    pdf_texts,
                    downloaded_paths,
                    auth_required,
                )
                processed_count += 1

            except Exception as e:
                logger.warning(
                    f"Error processing {opp.source_id}/{opp.opportunity_id}: {e}"
                )
                failed_count += 1

    # Write manifest
    try:
        write_intake_manifest(opportunities, enabled, intake_dir)
        logger.info(f"Wrote manifest to {intake_dir}/manifest.json")
    except Exception as e:
        logger.error(f"Error writing manifest: {e}")
        sys.exit(1)

    # Final summary
    logger.info("=" * 60)
    logger.info("PHASE 1 COMPLETE")
    logger.info("=" * 60)
    logger.info(f"Total opportunities: {len(opportunities)}")
    logger.info(f"Successfully processed: {processed_count}")
    logger.info(f"Failed: {failed_count}")
    logger.info(f"Intake directory: {intake_dir}")
    logger.info(f"Manifest: {intake_dir}/manifest.json")
    logger.info("")
    logger.info("Next: Run 'uv run python evaluate_batch.py' for Phase 2 (evaluation)")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
