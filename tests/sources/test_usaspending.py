import responses
from rfpeer.models import Opportunity
from rfpeer.sources.usaspending import UsaSpendingSource


@responses.activate
def test_usaspending_fetch():
    """Test USAspending API fetch via POST to /api/v2/search/spending_by_award/.

    Mocks USAspending endpoint with field names matching the API response format
    (space-separated capitalized keys as returned by the spending_by_award endpoint).

    Expected: 1 award returned
    """
    responses.add(
        responses.POST,
        "https://api.usaspending.gov/api/v2/search/spending_by_award/",
        json={
            "results": [
                {
                    "Award ID": "USA-2026-001",
                    "Recipient Name": "Tech Innovation Inc.",
                    "Description": "Data analytics platform development",
                    "Awarding Agency": "NSF",
                    "Contract Award Type": "A",
                    "Start Date": "2026-01-01",
                    "End Date": "2026-12-31",
                }
            ]
        },
        status=200,
    )

    source = UsaSpendingSource(rate_limit_delay=0)
    opportunities = source.fetch()

    assert len(opportunities) == 1
    assert opportunities[0].source_id == "usaspending"
    assert opportunities[0].opportunity_id == "USA-2026-001"
    assert opportunities[0].issuing_body == "NSF"
