import responses
from rfpeer.models import Opportunity
from rfpeer.sources.sam_gov import SamGovSource


@responses.activate
def test_sam_gov_fetch():
    """Test SAM.gov API fetch with valid API key.

    Mocks SAM.gov /opportunities/v2/search endpoint.

    Expected: 1 opportunity returned
    """
    # Mock SAM.gov API search endpoint
    responses.add(
        responses.GET,
        "https://api.sam.gov/opportunities/v2/search",
        json={
            "opportunitiesData": [
                {
                    "opportunityID": "SAM-2026-12345",
                    "title": "Machine Learning Data Analytics Platform",
                    "description": "RFP for developing a machine learning platform",
                    "agency": "NSF",
                    "postedDate": "2026-03-01",
                    "closeDate": "2026-06-01",
                    "opportunityUrl": "https://sam.gov/opportunity/SAM-2026-12345",
                    "naicsCode": "541511",
                    "opportunityType": "RFP",
                }
            ]
        },
        status=200,
    )

    source = SamGovSource(api_key="test-key-123", rate_limit_delay=0)
    opportunities = source.fetch()

    assert len(opportunities) == 1
    assert opportunities[0].source_id == "sam_gov"
    assert opportunities[0].opportunity_id == "SAM-2026-12345"
    assert opportunities[0].title == "Machine Learning Data Analytics Platform"
    assert opportunities[0].opportunity_type == "RFP"
    assert opportunities[0].issuing_body == "NSF"


@responses.activate
def test_sam_gov_no_key():
    """Test SAM.gov returns empty list when API key is not provided.

    Expected: Empty list returned
    """
    source = SamGovSource(api_key="", rate_limit_delay=0)
    opportunities = source.fetch()

    assert opportunities == []
    assert len(responses.calls) == 0
