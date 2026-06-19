import json
import responses
from rfpeer.models import Opportunity
from rfpeer.sources.ckan import CkanSource


@responses.activate
def test_ckan_toronto_fetch(sample_toronto_record, sample_toronto_awarded):
    """Test Toronto CKAN fetch filters records with empty Document Number.

    Mocks:
    - datastore_search API for fetching procurement records

    Expected: 1 opportunity (record with empty Document Number filtered out)
    """
    responses.add(
        responses.GET,
        "https://open.toronto.ca/api/3/action/datastore_search",
        json={
            "success": True,
            "result": {
                "records": [sample_toronto_record, sample_toronto_awarded],
                "total": 2,
            },
        },
        status=200,
    )

    source = CkanSource(
        source_id="toronto",
        base_url="https://open.toronto.ca",
        rate_limit_delay=0,
    )

    opportunities = source.fetch()

    assert len(opportunities) == 1
    assert opportunities[0].source_id == "toronto"
    assert opportunities[0].opportunity_id == "4716-24-7201"
    assert opportunities[0].title == "GIS Data Quality Improvement"
    assert opportunities[0].opportunity_type == "RFP"
    assert opportunities[0].status == "Open"


@responses.activate
def test_ckan_generic_package_search():
    """Test generic CKAN package_search for Ontario source.

    Mocks CKAN API to return datasets whose titles contain procurement keywords.
    Six keyword searches are made; first two return datasets, rest return empty.

    Expected: 2 opportunities (one per dataset with procurement keywords in title)
    """
    # Keyword 1: "rfp tender solicitation" — returns dataset with "rfp" in title
    responses.add(
        responses.GET,
        "https://data.ontario.ca/api/3/action/package_search",
        json={
            "success": True,
            "result": {
                "results": [
                    {
                        "id": "dataset-001",
                        "name": "rfp-contracts-2026",
                        "title": "RFP Contracts 2026",
                        "notes": "List of government RFP contracts",
                        "url": "https://data.ontario.ca/dataset/rfp-contracts-2026",
                    },
                ],
                "total": 1,
            },
        },
        status=200,
        match_querystring=False,
    )

    # Keyword 2: "bid procurement" — returns dataset with "solicitation" in title
    responses.add(
        responses.GET,
        "https://data.ontario.ca/api/3/action/package_search",
        json={
            "success": True,
            "result": {
                "results": [
                    {
                        "id": "dataset-002",
                        "name": "government-solicitation-programs",
                        "title": "Government Solicitation Programs",
                        "notes": "Available solicitations for businesses",
                        "url": "https://data.ontario.ca/dataset/government-solicitation-programs",
                    },
                ],
                "total": 1,
            },
        },
        status=200,
        match_querystring=False,
    )

    # Keywords 3-6: return empty
    for _ in range(4):
        responses.add(
            responses.GET,
            "https://data.ontario.ca/api/3/action/package_search",
            json={"success": True, "result": {"results": [], "total": 0}},
            status=200,
            match_querystring=False,
        )

    source = CkanSource(
        source_id="ontario",
        base_url="https://data.ontario.ca",
        rate_limit_delay=0,
    )

    opportunities = source.fetch()

    assert len(opportunities) == 2
    assert opportunities[0].source_id == "ontario"
    assert opportunities[0].opportunity_id == "dataset-001"
    assert opportunities[0].title == "RFP Contracts 2026"
    assert opportunities[1].opportunity_id == "dataset-002"
    assert opportunities[1].title == "Government Solicitation Programs"
