import responses
from rfpeer.sources.solr import SolrSource
from rfpeer.models import Opportunity


@responses.activate
def test_solr_fetch_grants():
    """Test fetching grants from Solr and converting to opportunities."""
    # Mock Solr grants response
    solr_url = "https://open.canada.ca/solr/grants"

    # Mock response for all keyword searches - return data for first, empty for rest
    grant_data = {
        "response": {
            "docs": [
                {
                    "ref_number": "GRANT-001",
                    "title_en": "Data Analytics Research Program",
                    "owner_org_title": "National Research Council",
                    "agreement_start_date": "2026-04-01",
                    "agreement_end_date": "2027-03-31",
                }
            ],
            "numFound": 1,
        }
    }

    empty_response = {"response": {"docs": [], "numFound": 0}}

    # First search returns data, subsequent searches return empty
    responses.add(
        responses.GET,
        solr_url,
        json=grant_data,
        status=200,
    )
    # Mock remaining keyword searches
    for _ in range(9):
        responses.add(
            responses.GET,
            solr_url,
            json=empty_response,
            status=200,
        )

    client = SolrSource(
        source_id="solr_grants",
        base_url=solr_url,
        rate_limit_delay=0,
    )
    opportunities = client.fetch()

    # Should have at least one opportunity
    assert len(opportunities) >= 1

    # Check first opportunity
    opp = opportunities[0]
    assert isinstance(opp, Opportunity)
    assert opp.source_id == "solr_grants"
    assert opp.opportunity_id == "GRANT-001"
    assert opp.title == "Data Analytics Research Program"
    assert opp.issuing_body == "National Research Council"
    assert opp.opportunity_type == "Grant"
    assert opp.raw_data.get("is_grants") is True


@responses.activate
def test_solr_fetch_contracts():
    """Test fetching contracts from Solr and converting to opportunities."""
    # Mock Solr contracts response
    solr_url = "https://open.canada.ca/solr/contracts"

    # Mock response for all keyword searches - return data for first, empty for rest
    contract_data = {
        "response": {
            "docs": [
                {
                    "reference_number": "CONTRACT-001",
                    "description_en": "Web Development Services for Smart City Platform",
                    "owner_org_title": "Transport Canada",
                    "contract_date": "2026-03-01",
                    "delivery_date": "2027-02-28",
                }
            ],
            "numFound": 1,
        }
    }

    empty_response = {"response": {"docs": [], "numFound": 0}}

    # First search returns data, subsequent searches return empty
    responses.add(
        responses.GET,
        solr_url,
        json=contract_data,
        status=200,
    )
    # Mock remaining keyword searches
    for _ in range(9):
        responses.add(
            responses.GET,
            solr_url,
            json=empty_response,
            status=200,
        )

    client = SolrSource(
        source_id="solr_contracts",
        base_url=solr_url,
        rate_limit_delay=0,
    )
    opportunities = client.fetch()

    # Should have at least one opportunity
    assert len(opportunities) >= 1

    # Check first opportunity
    opp = opportunities[0]
    assert isinstance(opp, Opportunity)
    assert opp.source_id == "solr_contracts"
    assert opp.opportunity_id == "CONTRACT-001"
    assert opp.title == "Web Development Services for Smart City Platform"
    assert opp.issuing_body == "Transport Canada"
    assert opp.opportunity_type == "Contract"
    assert opp.raw_data.get("is_grants") is False
