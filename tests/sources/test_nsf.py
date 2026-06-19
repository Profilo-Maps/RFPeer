import responses
from rfpeer.models import Opportunity
from rfpeer.sources.nsf import NsfSource


@responses.activate
def test_nsf_fetch():
    """Test NSF API fetch from /services/v1/awards.json.

    Mocks NSF awards endpoint (6 keyword searches).
    First search returns one award; remaining five return empty.

    Expected: 1 NSF award returned
    """
    responses.add(
        responses.GET,
        "https://api.nsf.gov/services/v1/awards.json",
        json={
            "response": {
                "award": [
                    {
                        "id": "NSF-2026-001",
                        "title": "Urban Computing and Smart Cities Initiative",
                        "abstractText": "Research on data analytics for smart city applications",
                        "organization": "National Science Foundation",
                        "awardDate": "2026-03-01",
                        "expirationDate": "2027-02-28",
                        "awardUrl": "https://nsf.gov/award/NSF-2026-001",
                        "awardAmount": "750000",
                    }
                ]
            }
        },
        status=200,
    )

    # Mock remaining 5 keyword searches with empty results
    for _ in range(5):
        responses.add(
            responses.GET,
            "https://api.nsf.gov/services/v1/awards.json",
            json={"response": {"award": []}},
            status=200,
        )

    source = NsfSource(rate_limit_delay=0)
    opportunities = source.fetch()

    assert len(opportunities) == 1
    assert opportunities[0].source_id == "nsf"
    assert opportunities[0].opportunity_id == "NSF-2026-001"
    assert opportunities[0].title == "Urban Computing and Smart Cities Initiative"
    assert opportunities[0].issuing_body == "National Science Foundation"
