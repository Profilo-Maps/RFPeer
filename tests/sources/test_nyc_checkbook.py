import responses
from rfpeer.sources.nyc_checkbook import NycCheckbookSource


@responses.activate
def test_nyc_checkbook_fetch():
    """Test fetching NYC contracts from Checkbook API."""
    responses.add(
        responses.GET,
        "https://api.example.com/api",
        json={
            "contracts": [
                {
                    "id": "contract-001",
                    "agency": "NYC Department of Transportation",
                    "vendor": "ABC Construction",
                    "amount": 500000,
                    "description": "Road repair contract",
                    "date": "2026-03-15",
                    "url": "https://example.com/contract-001"
                }
            ]
        },
        status=200,
    )

    source = NycCheckbookSource(api_key="test-key-123", rate_limit_delay=0)
    opportunities = source.fetch()

    assert len(opportunities) == 1
    assert opportunities[0].source_id == "nyc_checkbook"
    assert opportunities[0].jurisdiction == "New York City"
    assert opportunities[0].title == "Road repair contract"
