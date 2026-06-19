import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import List
from rfpeer.models import Opportunity


def save_raw_package(
    opportunity: Opportunity,
    intake_dir: str,
    pdf_texts: List[str],
    pdf_paths: List[str],
    auth_required: bool,
) -> str:
    """Save opportunity to intake directory with raw_data, pdf text, and status.

    Creates directory structure:
        intake_dir/source_id/opportunity_id/
            - raw_data.json: opportunity metadata with auth_required field
            - pdf_text.txt: combined PDF text content
            - docs/: copied PDFs
            - status.json: processing status with phase, dates, urgency

    Args:
        opportunity: The Opportunity to save
        intake_dir: Base intake directory path
        pdf_texts: List of extracted PDF text content
        pdf_paths: List of PDF file paths to copy
        auth_required: Whether authentication is required for this opportunity

    Returns:
        str: Path to the created opportunity directory
    """
    # Create directory structure
    intake_path = Path(intake_dir)
    opp_dir = intake_path / opportunity.source_id / opportunity.opportunity_id
    opp_dir.mkdir(parents=True, exist_ok=True)

    # Create docs subdirectory for PDFs
    docs_dir = opp_dir / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)

    # Save raw_data.json with auth_required field
    raw_data_dict = opportunity.to_dict()
    raw_data_dict["auth_required"] = auth_required
    raw_data_path = opp_dir / "raw_data.json"
    with open(raw_data_path, "w") as f:
        json.dump(raw_data_dict, f, indent=2)

    # Save pdf_text.txt with combined PDF content
    pdf_text_path = opp_dir / "pdf_text.txt"
    combined_text = "\n".join(pdf_texts)
    with open(pdf_text_path, "w") as f:
        f.write(combined_text)

    # Copy PDFs to docs/ subdirectory
    for pdf_path in pdf_paths:
        source_pdf = Path(pdf_path)
        if source_pdf.exists():
            dest_pdf = docs_dir / source_pdf.name
            shutil.copy2(source_pdf, dest_pdf)

    # Save status.json with processing metadata
    days_until = opportunity.days_until_close()
    urgency = opportunity.urgency()

    status = {
        "phase": "scraped",
        "scraped_at": datetime.now(timezone.utc).isoformat(),
        "scored": False,
        "close_date": opportunity.close_date,
        "urgency": urgency,
        "days_until_close": days_until,
    }
    status_path = opp_dir / "status.json"
    with open(status_path, "w") as f:
        json.dump(status, f, indent=2)

    return str(opp_dir)


def write_intake_manifest(
    opportunities: List[Opportunity],
    sources_scanned: List[str],
    intake_dir: str,
) -> None:
    """Create manifest.json listing all scraped opportunities.

    Manifest includes:
        - scraped_at: timestamp
        - sources_scanned: list of source IDs that were scanned
        - total_opportunities: count of opportunities
        - opportunities: array with source_id, opportunity_id, path for each

    Args:
        opportunities: List of Opportunity objects to include in manifest
        sources_scanned: List of source_ids that were scanned
        intake_dir: Base intake directory path
    """
    intake_path = Path(intake_dir)
    intake_path.mkdir(parents=True, exist_ok=True)

    # Build opportunities array
    opp_entries = []
    for opp in opportunities:
        opp_path = intake_path / opp.source_id / opp.opportunity_id
        opp_entries.append({
            "source_id": opp.source_id,
            "opportunity_id": opp.opportunity_id,
            "path": str(opp_path),
        })

    # Create manifest
    manifest = {
        "scraped_at": datetime.now(timezone.utc).isoformat(),
        "sources_scanned": sources_scanned,
        "total_opportunities": len(opportunities),
        "opportunities": opp_entries,
    }

    # Write manifest.json
    manifest_path = intake_path / "manifest.json"
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)
