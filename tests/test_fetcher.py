"""Tests for the fetcher orchestrator module.

Tests the fetch_all_opportunities() function and supporting utilities
for fetching and deduplicating opportunities from multiple sources.
"""

from unittest.mock import patch, MagicMock
from rfpeer.models import Opportunity
from rfpeer.fetcher import (
    fetch_all_opportunities,
    deduplicate,
    _normalize,
    _similar,
)


def test_deduplicate_exact_match():
    """Two opportunities with same source_id and opportunity_id should deduplicate to 1."""
    opp1 = Opportunity(
        source_id="toronto",
        jurisdiction="Toronto, ON",
        opportunity_id="4716-24-7201",
        title="GIS Data Quality Improvement",
        description="Seeking vendor for geospatial data cleanup",
        issuing_body="Information & Technology Division",
        opportunity_type="RFP",
        status="Open",
        open_date="2026-01-15",
        close_date="2026-04-01",
        url="https://example.com/rfp/4716-24-7201",
        raw_data={"key": "value"},
    )

    opp2 = Opportunity(
        source_id="toronto",
        jurisdiction="Toronto, ON",
        opportunity_id="4716-24-7201",  # Same ID
        title="GIS Data Quality Improvement",
        description="Seeking vendor for geospatial data cleanup",
        issuing_body="Information & Technology Division",
        opportunity_type="RFP",
        status="Open",
        open_date="2026-01-15",
        close_date="2026-04-01",
        url="https://example.com/rfp/4716-24-7201",
        raw_data={"key": "value"},
    )

    result = deduplicate([opp1, opp2])
    assert len(result) == 1
    assert result[0].opportunity_id == "4716-24-7201"


def test_deduplicate_different():
    """Two opportunities with different titles/bodies should both be kept."""
    opp1 = Opportunity(
        source_id="toronto",
        jurisdiction="Toronto, ON",
        opportunity_id="4716-24-7201",
        title="GIS Data Quality Improvement",
        description="Seeking vendor for geospatial data cleanup project",
        issuing_body="Information & Technology Division",
        opportunity_type="RFP",
        status="Open",
        open_date="2026-01-15",
        close_date="2026-04-01",
        url="https://example.com/rfp/4716-24-7201",
        raw_data={},
    )

    opp2 = Opportunity(
        source_id="sam_gov",
        jurisdiction="US Federal",
        opportunity_id="SAM-2024-00123",
        title="Data Analytics Platform Development",
        description="Seeking contractor for custom analytics platform",
        issuing_body="GSA",
        opportunity_type="Contract",
        status="Open",
        open_date="2026-02-01",
        close_date="2026-05-01",
        url="https://sam.gov/opp/SAM-2024-00123",
        raw_data={},
    )

    result = deduplicate([opp1, opp2])
    assert len(result) == 2


def test_fetch_all_routes_to_sources():
    """fetch_all_opportunities() should route to _fetch_source() for each enabled source."""
    with patch("rfpeer.fetcher._fetch_source") as mock_fetch:
        # Setup mock to return opportunities
        opp1 = Opportunity(
            source_id="toronto",
            jurisdiction="Toronto, ON",
            opportunity_id="4716-24-7201",
            title="Test RFP",
            description="Test description",
            issuing_body="Test Body",
            opportunity_type="RFP",
            status="Open",
            open_date="2026-01-15",
            close_date="2026-04-01",
            url="https://example.com",
            raw_data={},
        )

        opp2 = Opportunity(
            source_id="sam_gov",
            jurisdiction="US Federal",
            opportunity_id="SAM-123",
            title="Federal Opportunity",
            description="Federal opportunity description",
            issuing_body="GSA",
            opportunity_type="Contract",
            status="Open",
            open_date="2026-02-01",
            close_date="2026-05-01",
            url="https://sam.gov/opp/SAM-123",
            raw_data={},
        )

        # Mock returns different opportunities for different sources
        mock_fetch.side_effect = lambda source_id: [opp1] if source_id == "toronto" else [opp2]

        enabled_sources = ["toronto", "sam_gov"]
        result = fetch_all_opportunities(enabled_sources)

        # Should have called _fetch_source for each source
        assert mock_fetch.call_count == 2

        # Should have both opportunities in result
        assert len(result) == 2
        assert any(o.opportunity_id == "4716-24-7201" for o in result)
        assert any(o.opportunity_id == "SAM-123" for o in result)


def test_normalize():
    """_normalize() should lowercase and normalize whitespace."""
    assert _normalize("HELLO WORLD") == "hello world"
    assert _normalize("Hello   World") == "hello world"
    assert _normalize("  test  ") == "test"
    assert _normalize("MixedCase Multiple  Spaces") == "mixedcase multiple spaces"


def test_similar():
    """_similar() should detect >70% word overlap."""
    # Very similar strings should match
    s1 = "data analytics platform development"
    s2 = "data analytics platform implementation"
    assert _similar(s1, s2) is True

    # Completely different strings should not match
    s1 = "gis data quality"
    s2 = "database administration"
    assert _similar(s1, s2) is False

    # Empty strings
    assert _similar("", "") is True  # Both empty should be similar
