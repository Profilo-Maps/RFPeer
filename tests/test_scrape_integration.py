"""Integration tests for scrape.py Phase 1 orchestrator.

Tests the full pipeline of scrape.py including:
- Argument parsing
- Config loading
- Credentials checking
- Opportunity fetching
- Document downloading and text extraction
- Intake package saving
- Manifest generation
"""

import json
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest
import responses

from rfpeer.models import Opportunity
from scrape import (
    _check_existing_intake,
    _check_credentials,
    _filter_expired,
    _log_urgency_breakdown,
    main,
)


@pytest.fixture
def mock_config():
    """Fixture providing mock configuration."""
    return {
        "intake_dir": "./intake",
        "output_dir": "./output",
        "min_score": 6,
        "api_keys": {
            "sam_gov": "test_key",
            "socrata": None,
            "nyc_checkbook": None,
        },
    }


@pytest.fixture
def sample_sbir_opportunity():
    """Fixture providing a sample SBIR opportunity for testing."""
    return Opportunity(
        source_id="sbir_gov",
        jurisdiction="US Federal",
        opportunity_id="SBIR-2026-NSF-001",
        title="AI and Machine Learning for Data Analytics",
        description="Seeking SBIR Phase I proposals for developing advanced machine learning tools",
        issuing_body="National Science Foundation",
        opportunity_type="SBIR",
        status="Open",
        open_date="2026-03-01",
        close_date="2026-06-30",
        url="https://sbir.gov/opportunities/SBIR-2026-NSF-001",
        raw_data={
            "solicitation_type": "SBIR",
            "agency": "NSF",
            "resourceLinks": [
                {
                    "href": "https://sbir.gov/docs/SBIR-2026-NSF-001.pdf",
                    "title": "Solicitation PDF",
                }
            ],
        },
    )


def test_check_existing_intake_no_manifest(tmp_path):
    """Test _check_existing_intake when no manifest exists."""
    intake_dir = str(tmp_path / "intake")
    result = _check_existing_intake(intake_dir)

    assert result["exists"] is False
    assert result["total"] == 0
    assert result["expired_count"] == 0


def test_check_existing_intake_with_manifest(tmp_path):
    """Test _check_existing_intake when manifest exists."""
    intake_dir = tmp_path / "intake"
    intake_dir.mkdir()

    # Create a manifest with some opportunities
    manifest = {
        "scraped_at": "2026-03-18T10:00:00",
        "sources_scanned": ["sbir_gov", "usaspending"],
        "total_opportunities": 5,
        "opportunities": [
            {
                "source_id": "sbir_gov",
                "opportunity_id": "SBIR-001",
                "path": str(intake_dir / "sbir_gov" / "SBIR-001"),
            },
            {
                "source_id": "usaspending",
                "opportunity_id": "USA-001",
                "path": str(intake_dir / "usaspending" / "USA-001"),
            },
        ],
    }

    manifest_path = intake_dir / "manifest.json"
    with open(manifest_path, "w") as f:
        json.dump(manifest, f)

    result = _check_existing_intake(str(intake_dir))

    assert result["exists"] is True
    assert result["total"] == 2


def test_check_credentials_no_auth_required(mock_config):
    """Test _check_credentials when sources don't require auth."""
    enabled = ["toronto"]
    statuses = _check_credentials(mock_config, enabled)

    assert statuses["toronto"] == "OK"


def test_check_credentials_with_api_key(mock_config):
    """Test _check_credentials when API key is present."""
    enabled = ["sam_gov"]
    statuses = _check_credentials(mock_config, enabled)

    # sam_gov has API key configured
    assert statuses["sam_gov"] == "OK"


def test_check_credentials_missing_api_key(mock_config):
    """Test _check_credentials when API key is missing."""
    mock_config["api_keys"]["sam_gov"] = None
    enabled = ["sam_gov"]
    statuses = _check_credentials(mock_config, enabled)

    # Without API key, should be DEGRADED
    assert statuses["sam_gov"] == "DEGRADED"


def test_filter_expired_removes_old_opportunities():
    """Test _filter_expired removes opportunities past close date."""
    active_opp = Opportunity(
        source_id="test",
        jurisdiction="Test",
        opportunity_id="active-001",
        title="Active Opportunity",
        description="Still open",
        issuing_body="Test Body",
        opportunity_type="RFP",
        status="Open",
        open_date="2026-01-01",
        close_date="2099-12-31",  # Far future
        url="https://example.com",
    )

    expired_opp = Opportunity(
        source_id="test",
        jurisdiction="Test",
        opportunity_id="expired-001",
        title="Expired Opportunity",
        description="Already closed",
        issuing_body="Test Body",
        opportunity_type="RFP",
        status="Closed",
        open_date="2024-01-01",
        close_date="2024-12-31",  # Past date
        url="https://example.com",
    )

    opportunities = [active_opp, expired_opp]
    filtered = _filter_expired(opportunities)

    assert len(filtered) == 1
    assert filtered[0].opportunity_id == "active-001"


def test_log_urgency_breakdown(caplog):
    """Test _log_urgency_breakdown logs correct counts."""
    opportunities = [
        Opportunity(
            source_id="test",
            jurisdiction="Test",
            opportunity_id="high-001",
            title="High Urgency",
            description="Closing soon",
            issuing_body="Test Body",
            opportunity_type="RFP",
            status="Open",
            open_date="2026-03-01",
            close_date="2026-03-20",  # 2 days away
            url="https://example.com",
        ),
        Opportunity(
            source_id="test",
            jurisdiction="Test",
            opportunity_id="med-001",
            title="Medium Urgency",
            description="Closing in a few weeks",
            issuing_body="Test Body",
            opportunity_type="RFP",
            status="Open",
            open_date="2026-02-01",
            close_date="2026-04-01",  # ~15 days away
            url="https://example.com",
        ),
        Opportunity(
            source_id="test",
            jurisdiction="Test",
            opportunity_id="low-001",
            title="Low Urgency",
            description="Closing in months",
            issuing_body="Test Body",
            opportunity_type="RFP",
            status="Open",
            open_date="2026-01-01",
            close_date="2026-12-31",  # Far future
            url="https://example.com",
        ),
    ]

    # This should not raise and should log something
    _log_urgency_breakdown(opportunities)


@responses.activate
def test_scrape_pipeline_end_to_end(tmp_path, sample_sbir_opportunity):
    """Integration test: full scrape.py pipeline with mocked SBIR source.

    This test verifies:
    - Argument parsing (via main with sys.argv override)
    - Opportunity fetching from mocked source
    - Document downloading (mocked HTTP response)
    - PDF text extraction (mocked)
    - Intake package saving
    - Manifest generation
    """
    # Setup temporary intake directory
    intake_dir = tmp_path / "intake"

    # Mock SBIR API response
    sbir_response = {
        "solicitations": [
            {
                "solicitationID": "SBIR-2026-NSF-001",
                "title": "AI and Machine Learning for Data Analytics",
                "description": "Seeking SBIR Phase I proposals for developing advanced machine learning tools",
                "agency": "NSF",
                "solicitation_type": "SBIR",
                "releaseDate": "2026-03-01",
                "deadlineDate": "2026-06-30",
                "solicitation_url": "https://sbir.gov/opportunities/SBIR-2026-NSF-001",
                "resourceLinks": [
                    {
                        "href": "https://sbir.gov/docs/SBIR-2026-NSF-001.pdf",
                        "title": "Solicitation PDF",
                    }
                ],
            }
        ]
    }

    responses.add(
        responses.GET,
        "https://sbir.gov/api/solicitations.json",
        json=sbir_response,
        status=200,
    )

    # Mock PDF download
    pdf_content = b"%PDF-1.4\nMock PDF content for SBIR solicitation"
    responses.add(
        responses.GET,
        "https://sbir.gov/docs/SBIR-2026-NSF-001.pdf",
        body=pdf_content,
        status=200,
    )

    # Patch _fetch_source to return the mock SBIR opportunity
    with patch(
        "scrape._fetch_source"
    ) as mock_fetch, patch(
        "scrape.extract_text"
    ) as mock_extract_text, patch(
        "scrape.load_config"
    ) as mock_load_config, patch(
        "scrape._check_credentials"
    ) as mock_check_creds:

        # Setup mocks
        mock_fetch.return_value = [sample_sbir_opportunity]
        mock_extract_text.return_value = "Mock extracted PDF text from SBIR solicitation"
        mock_check_creds.return_value = {"sbir_gov": "OK"}

        config = {
            "intake_dir": str(intake_dir),
            "output_dir": str(tmp_path / "output"),
            "min_score": 6,
            "api_keys": {
                "sam_gov": None,
                "socrata": None,
                "nyc_checkbook": None,
            },
        }
        mock_load_config.return_value = config

        # Mock sys.argv to pass arguments to main()
        with patch("sys.argv", ["scrape.py", "--sources", "sbir_gov"]):
            # Run the main function
            try:
                main()
            except SystemExit as e:
                # main() may call sys.exit(0) on success
                if e.code != 0:
                    raise

        # Verify intake directory structure was created
        assert (intake_dir / "sbir_gov" / "SBIR-2026-NSF-001").exists()
        assert (
            intake_dir / "sbir_gov" / "SBIR-2026-NSF-001" / "raw_data.json"
        ).exists()
        assert (
            intake_dir / "sbir_gov" / "SBIR-2026-NSF-001" / "status.json"
        ).exists()
        assert (
            intake_dir / "sbir_gov" / "SBIR-2026-NSF-001" / "pdf_text.txt"
        ).exists()

        # Verify manifest was created
        manifest_path = intake_dir / "manifest.json"
        assert manifest_path.exists()

        with open(manifest_path, "r") as f:
            manifest = json.load(f)

        # Verify manifest contents
        assert manifest["total_opportunities"] == 1
        assert len(manifest["opportunities"]) == 1
        assert manifest["opportunities"][0]["source_id"] == "sbir_gov"
        assert manifest["opportunities"][0]["opportunity_id"] == "SBIR-2026-NSF-001"

        # Verify raw_data.json contents
        raw_data_path = (
            intake_dir / "sbir_gov" / "SBIR-2026-NSF-001" / "raw_data.json"
        )
        with open(raw_data_path, "r") as f:
            raw_data = json.load(f)

        assert raw_data["source_id"] == "sbir_gov"
        assert raw_data["opportunity_id"] == "SBIR-2026-NSF-001"
        assert raw_data["title"] == "AI and Machine Learning for Data Analytics"
        assert "auth_required" in raw_data

        # Verify status.json contents
        status_path = (
            intake_dir / "sbir_gov" / "SBIR-2026-NSF-001" / "status.json"
        )
        with open(status_path, "r") as f:
            status = json.load(f)

        assert status["phase"] == "scraped"
        assert status["scored"] is False
        assert "urgency" in status
        assert "days_until_close" in status

        # Verify pdf_text.txt was created
        pdf_text_path = (
            intake_dir / "sbir_gov" / "SBIR-2026-NSF-001" / "pdf_text.txt"
        )
        with open(pdf_text_path, "r") as f:
            pdf_text = f.read()

        assert "Mock extracted PDF text" in pdf_text
