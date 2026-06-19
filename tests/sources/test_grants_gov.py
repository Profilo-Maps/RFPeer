import responses
from rfpeer.models import Opportunity
from rfpeer.sources.grants_gov import GrantsGovSource


@responses.activate
def test_grants_gov_fetch():
    """Test Grants.gov API fetch via POST to /api/search2.

    Mocks Grants.gov /api/search2 endpoint (6 keyword searches).
    First search returns one grant; remaining five return empty.

    Expected: 1 grant returned
    """
    responses.add(
        responses.POST,
        "https://api.grants.gov/v1/api/search2",
        json={
            "errorcode": 0,
            "data": {
                "oppHits": [
                    {
                        "id": "GRANTS-2026-001",
                        "title": "Smart Cities Data Analytics Initiative",
                        "synopsis": "Federal grant for urban data analytics research",
                        "agencyCode": "NSF",
                        "openDate": "2026-03-01",
                        "closeDate": "2026-07-01",
                        "instrumentType": "Grant",
                    }
                ]
            },
        },
        status=200,
    )

    # Mock remaining 5 keyword searches with empty results
    for _ in range(5):
        responses.add(
            responses.POST,
            "https://api.grants.gov/v1/api/search2",
            json={"errorcode": 0, "data": {"oppHits": []}},
            status=200,
        )

    source = GrantsGovSource(rate_limit_delay=0)
    opportunities = source.fetch()

    assert len(opportunities) == 1
    assert opportunities[0].source_id == "grants_gov"
    assert opportunities[0].opportunity_id == "GRANTS-2026-001"
    assert opportunities[0].title == "Smart Cities Data Analytics Initiative"
    assert opportunities[0].opportunity_type == "Grant"
    assert opportunities[0].issuing_body == "NSF"
