import json
import tempfile
from datetime import date, timedelta
from pathlib import Path
from rfpeer.models import Opportunity
from rfpeer.intake import save_raw_package, write_intake_manifest


def _make_opp(
    source_id: str = "test_source",
    opportunity_id: str = "opp-001",
    title: str = "Test Opportunity",
    close_date: str = "2099-12-31",
    **kwargs
) -> Opportunity:
    """Helper to create test opportunities."""
    defaults = {
        "jurisdiction": "Test Jurisdiction",
        "description": "Test description",
        "issuing_body": "Test Body",
        "opportunity_type": "RFP",
        "status": "Open",
        "open_date": "2026-01-01",
        "url": "https://example.com/opp",
        "raw_data": {},
    }
    defaults.update(kwargs)
    return Opportunity(
        source_id=source_id,
        opportunity_id=opportunity_id,
        title=title,
        close_date=close_date,
        **defaults
    )


def test_save_raw_package():
    """Test saving opportunity to intake directory."""
    with tempfile.TemporaryDirectory() as tmpdir:
        # Use a relative close_date so urgency stays MEDIUM (8-30 days out)
        close_date = (date.today() + timedelta(days=15)).strftime("%Y-%m-%d")
        opp = _make_opp(
            source_id="toronto",
            opportunity_id="4716-24-7201",
            close_date=close_date,
        )
        pdf_texts = ["First page content", "Second page content"]
        pdf_paths = ["path/to/doc1.pdf", "path/to/doc2.pdf"]

        opp_dir = save_raw_package(
            opportunity=opp,
            intake_dir=tmpdir,
            pdf_texts=pdf_texts,
            pdf_paths=pdf_paths,
            auth_required=False,
        )

        # Check directory structure
        assert Path(opp_dir).exists()
        assert opp_dir == str(Path(tmpdir) / "toronto" / "4716-24-7201")

        # Check raw_data.json
        raw_data_path = Path(opp_dir) / "raw_data.json"
        assert raw_data_path.exists()
        with open(raw_data_path) as f:
            raw_data = json.load(f)
        assert raw_data["source_id"] == "toronto"
        assert raw_data["opportunity_id"] == "4716-24-7201"
        assert raw_data["auth_required"] is False

        # Check pdf_text.txt
        pdf_text_path = Path(opp_dir) / "pdf_text.txt"
        assert pdf_text_path.exists()
        with open(pdf_text_path) as f:
            text = f.read()
        assert "First page content" in text
        assert "Second page content" in text

        # Check status.json
        status_path = Path(opp_dir) / "status.json"
        assert status_path.exists()
        with open(status_path) as f:
            status = json.load(f)
        assert status["phase"] == "scraped"
        assert status["scored"] is False
        assert status["close_date"] == close_date
        assert status["urgency"] == "MEDIUM"
        assert isinstance(status["days_until_close"], int)
        assert "scraped_at" in status


def test_write_intake_manifest():
    """Test creating intake manifest.json."""
    with tempfile.TemporaryDirectory() as tmpdir:
        # Create some opportunities
        opps = [
            _make_opp(source_id="toronto", opportunity_id="opp-001"),
            _make_opp(source_id="grants_gov", opportunity_id="opp-002"),
            _make_opp(source_id="toronto", opportunity_id="opp-003"),
        ]
        sources_scanned = ["toronto", "grants_gov"]

        write_intake_manifest(
            opportunities=opps,
            sources_scanned=sources_scanned,
            intake_dir=tmpdir,
        )

        # Check manifest.json
        manifest_path = Path(tmpdir) / "manifest.json"
        assert manifest_path.exists()

        with open(manifest_path) as f:
            manifest = json.load(f)

        assert "scraped_at" in manifest
        assert manifest["sources_scanned"] == ["toronto", "grants_gov"]
        assert manifest["total_opportunities"] == 3
        assert len(manifest["opportunities"]) == 3

        # Check opportunity entries
        for opp_entry in manifest["opportunities"]:
            assert "source_id" in opp_entry
            assert "opportunity_id" in opp_entry
            assert "path" in opp_entry
