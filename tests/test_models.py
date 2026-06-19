import json
from rfpeer.models import Opportunity


def test_opportunity_creation():
    opp = Opportunity(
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
    assert opp.source_id == "toronto"
    assert opp.opportunity_id == "4716-24-7201"


def test_opportunity_to_dict():
    opp = Opportunity(
        source_id="sam_gov",
        jurisdiction="US Federal",
        opportunity_id="SAM-2024-00123",
        title="Data Analytics Platform",
        description="",
        issuing_body="GSA",
        opportunity_type="Contract",
        status="Open",
        open_date="2026-02-01",
        close_date="2026-05-01",
        url="https://sam.gov/opp/SAM-2024-00123",
        raw_data={},
    )
    d = opp.to_dict()
    assert d["source_id"] == "sam_gov"
    assert d["title"] == "Data Analytics Platform"
    assert isinstance(d["raw_data"], dict)


def test_opportunity_from_dict():
    data = {
        "source_id": "grants_gov",
        "jurisdiction": "US Federal",
        "opportunity_id": "GRANT-350122",
        "title": "Smart Cities Research",
        "description": "Grant for urban computing",
        "issuing_body": "NSF",
        "opportunity_type": "Grant",
        "status": "Open",
        "open_date": "2026-03-01",
        "close_date": "2026-06-01",
        "url": "https://grants.gov/view/GRANT-350122",
        "raw_data": {"cfda": "47.070"},
    }
    opp = Opportunity.from_dict(data)
    assert opp.source_id == "grants_gov"
    assert opp.raw_data["cfda"] == "47.070"


def test_opportunity_roundtrip_json():
    opp = Opportunity(
        source_id="sbir_gov",
        jurisdiction="US Federal",
        opportunity_id="SBIR-2024-001",
        title="AI for Transportation",
        description="Phase I SBIR",
        issuing_body="DOT",
        opportunity_type="SBIR",
        status="Open",
        open_date="2026-01-01",
        close_date="2026-04-01",
        url="https://sbir.gov/node/12345",
        raw_data={"phase": "I"},
    )
    json_str = json.dumps(opp.to_dict())
    restored = Opportunity.from_dict(json.loads(json_str))
    assert restored.title == opp.title
    assert restored.raw_data == opp.raw_data


def test_opportunity_is_expired():
    opp = Opportunity(
        source_id="test", jurisdiction="Test", opportunity_id="1",
        title="T", description="", issuing_body="A",
        opportunity_type="RFP", status="Open",
        open_date="2020-01-01", close_date="2020-06-01",
        url="", raw_data={},
    )
    assert opp.is_expired() is True


def test_opportunity_not_expired():
    opp = Opportunity(
        source_id="test", jurisdiction="Test", opportunity_id="1",
        title="T", description="", issuing_body="A",
        opportunity_type="RFP", status="Open",
        open_date="2020-01-01", close_date="2099-12-31",
        url="", raw_data={},
    )
    assert opp.is_expired() is False


def test_opportunity_urgency_high():
    from datetime import date, timedelta
    close = (date.today() + timedelta(days=3)).isoformat()
    opp = Opportunity(
        source_id="test", jurisdiction="Test", opportunity_id="1",
        title="T", description="", issuing_body="A",
        opportunity_type="RFP", status="Open",
        open_date="2020-01-01", close_date=close,
        url="", raw_data={},
    )
    assert opp.urgency() == "HIGH"
    assert opp.days_until_close() == 3


def test_opportunity_urgency_medium():
    from datetime import date, timedelta
    close = (date.today() + timedelta(days=15)).isoformat()
    opp = Opportunity(
        source_id="test", jurisdiction="Test", opportunity_id="1",
        title="T", description="", issuing_body="A",
        opportunity_type="RFP", status="Open",
        open_date="2020-01-01", close_date=close,
        url="", raw_data={},
    )
    assert opp.urgency() == "MEDIUM"


def test_opportunity_urgency_low():
    from datetime import date, timedelta
    close = (date.today() + timedelta(days=60)).isoformat()
    opp = Opportunity(
        source_id="test", jurisdiction="Test", opportunity_id="1",
        title="T", description="", issuing_body="A",
        opportunity_type="RFP", status="Open",
        open_date="2020-01-01", close_date=close,
        url="", raw_data={},
    )
    assert opp.urgency() == "LOW"


def test_opportunity_urgency_expired():
    opp = Opportunity(
        source_id="test", jurisdiction="Test", opportunity_id="1",
        title="T", description="", issuing_body="A",
        opportunity_type="RFP", status="Open",
        open_date="2020-01-01", close_date="2020-06-01",
        url="", raw_data={},
    )
    assert opp.urgency() == "EXPIRED"


def test_opportunity_urgency_unknown():
    opp = Opportunity(
        source_id="test", jurisdiction="Test", opportunity_id="1",
        title="T", description="", issuing_body="A",
        opportunity_type="RFP", status="Open",
        open_date="2020-01-01", close_date="",
        url="", raw_data={},
    )
    assert opp.urgency() == "UNKNOWN"
