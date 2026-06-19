import responses
from rfpeer.models import Opportunity
from rfpeer.sources.sbir import SbirSource


@responses.activate
def test_sbir_fetch():
    """Test SBIR API fetch.

    Mocks SBIR /api/solicitations.json endpoint.

    Expected: 1 SBIR opportunity returned
    """
    # Mock SBIR API endpoint
    responses.add(
        responses.GET,
        "https://sbir.gov/api/solicitations.json",
        json={
            "solicitations": [
                {
                    "solicitationID": "SBIR-2026-001",
                    "title": "NSF: Machine Learning for Geospatial Data Analysis",
                    "description": "Small Business Innovation Research for ML applications",
                    "agency": "NSF",
                    "releaseDate": "2026-03-01",
                    "deadlineDate": "2026-06-01",
                    "solicitation_url": "https://sbir.gov/solicitation/SBIR-2026-001",
                    "solicitation_type": "SBIR",
                }
            ]
        },
        status=200,
    )

    source = SbirSource(rate_limit_delay=0)
    opportunities = source.fetch()

    assert len(opportunities) == 1
    assert opportunities[0].source_id == "sbir"
    assert opportunities[0].opportunity_id == "SBIR-2026-001"
    assert opportunities[0].title == "NSF: Machine Learning for Geospatial Data Analysis"
    assert opportunities[0].opportunity_type == "SBIR"
    assert opportunities[0].issuing_body == "NSF"
