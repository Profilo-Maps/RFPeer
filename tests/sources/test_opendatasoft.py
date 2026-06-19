import responses
from rfpeer.sources.opendatasoft import OpendatasoftSource


@responses.activate
def test_opendatasoft_fetch_vancouver():
    """Test fetch from Vancouver Opendatasoft API.

    Mocks:
    - First API call returns datasets list
    - Second call returns records from a dataset
    - Expects at least 1 opportunity with source_id="vancouver", jurisdiction="Vancouver, BC"
    """
    # Mock catalog discovery - returns datasets
    responses.add(
        responses.GET,
        "https://opendata.vancouver.ca/api/v2/catalog/datasets",
        json={
            "datasets": [
                {
                    "dataset_id": "procurement-2024",
                    "metas": {
                        "title": "Procurement Opportunities 2024",
                        "description": "City procurement and RFP opportunities"
                    }
                }
            ],
            "total_count": 1
        },
        status=200,
    )

    # Mock records fetch - returns records from dataset
    responses.add(
        responses.GET,
        "https://opendata.vancouver.ca/api/v2/catalog/datasets/procurement-2024/records",
        json={
            "records": [
                {
                    "record": {
                        "id": "opp-001",
                        "fields": {
                            "title": "RFP: Website Development Services",
                            "description": "City of Vancouver seeking contractor for website redesign",
                            "issuing_body": "Engineering Department",
                            "opportunity_type": "RFP",
                            "status": "Open",
                            "open_date": "2026-03-01",
                            "close_date": "2026-04-15",
                            "url": "https://opendata.vancouver.ca/opp-001"
                        }
                    }
                }
            ],
            "total_count": 1
        },
        status=200,
    )

    client = OpendatasoftSource(
        source_id="vancouver",
        base_url="https://opendata.vancouver.ca/api/v2/",
        rate_limit_delay=0
    )
    opportunities = client.fetch()

    assert len(opportunities) >= 1
    opp = opportunities[0]
    assert opp.source_id == "vancouver"
    assert opp.jurisdiction == "Vancouver, BC"
    assert opp.opportunity_id == "opp-001"
    assert opp.title == "RFP: Website Development Services"
