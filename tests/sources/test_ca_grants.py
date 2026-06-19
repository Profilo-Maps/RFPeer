import responses
from rfpeer.sources.ca_grants import CaGrantsSource


@responses.activate
def test_ca_grants_fetch():
    """Test fetching CA grants from API."""
    responses.add(
        responses.GET,
        "https://api.example.com/api/grants",
        json={
            "grants": [
                {
                    "id": "grant-001",
                    "title": "California Small Business Grant",
                    "description": "Grant for small businesses in California",
                    "agency": "CA Department of Economic Development",
                    "amount": 50000,
                    "deadline": "2026-06-30",
                    "url": "https://example.com/grant-001"
                }
            ]
        },
        status=200,
    )
    # Empty second page terminates the pagination loop
    responses.add(
        responses.GET,
        "https://api.example.com/api/grants",
        json={"grants": []},
        status=200,
    )

    source = CaGrantsSource(rate_limit_delay=0)
    opportunities = source.fetch()

    assert len(opportunities) == 1
    assert opportunities[0].source_id == "ca_grants"
    assert opportunities[0].jurisdiction == "California"
    assert opportunities[0].title == "California Small Business Grant"
