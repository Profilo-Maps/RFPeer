import responses
from rfpeer.models import Opportunity
from rfpeer.sources.socrata import SocrataSource


@responses.activate
def test_socrata_fetch_with_known_dataset():
    """Test Socrata fetch with known dataset ID via /resource/{id}.json.

    Mocks:
    - Socrata /resource/cqi5-hm2d.json endpoint for fetching records

    Expected: 1 opportunity from the dataset
    """
    responses.add(
        responses.GET,
        "https://data.sfgov.org/resource/cqi5-hm2d.json",
        json=[
            {
                "id": "rec-001",
                "title": "City Consulting Services RFP",
                "description": "Seeking consultants for infrastructure project",
                "date_posted": "2026-03-01",
                "date_due": "2026-04-15",
                "url": "https://data.sfgov.org/dataset/cqi5-hm2d",
            }
        ],
        status=200,
    )

    source = SocrataSource(
        source_id="sf_data",
        base_url="https://data.sfgov.org",
        dataset_ids=["cqi5-hm2d"],
        rate_limit_delay=0,
    )

    opportunities = source.fetch()

    assert len(opportunities) == 1
    assert opportunities[0].source_id == "sf_data"
    assert opportunities[0].opportunity_id == "rec-001"
    assert opportunities[0].title == "City Consulting Services RFP"


@responses.activate
def test_socrata_fetch_with_catalog_discovery():
    """Test Socrata fetch with catalog discovery via /api/catalog/v1.

    Mocks:
    - /api/catalog/v1 for dataset discovery (returns datasets with procurement keywords)
    - /resource/{id}.json for fetching rows from discovered dataset

    Expected: Records found from discovered dataset
    """
    responses.add(
        responses.GET,
        "https://data.example.ca/api/catalog/v1",
        json={
            "results": [
                {
                    "resource": {
                        "id": "dataset-001",
                        "name": "procurement-opportunities",
                        "description": "Procurement data including contracts",
                    }
                },
                {
                    "resource": {
                        "id": "dataset-002",
                        "name": "grant-programs",
                        "description": "Available grants and funding",
                    }
                },
            ]
        },
        status=200,
    )

    # dataset-001 matches procurement keywords ("procurement" in name) → fetched
    responses.add(
        responses.GET,
        "https://data.example.ca/resource/dataset-001.json",
        json=[
            {
                "id": "grant-001",
                "title": "Small Business Grant",
                "description": "Grants for small businesses",
                "date_posted": "2026-03-10",
                "date_due": "2026-05-01",
                "url": "https://data.example.ca/dataset/dataset-001",
            }
        ],
        status=200,
    )

    source = SocrataSource(
        source_id="ca_local",
        base_url="https://data.example.ca",
        rate_limit_delay=0,
    )

    opportunities = source.fetch()

    assert len(opportunities) >= 1
    assert opportunities[0].source_id == "ca_local"
    assert opportunities[0].opportunity_id == "grant-001"


@responses.activate
def test_socrata_pagination():
    """Test Socrata pagination with offset and limit via /resource/{id}.json.

    Mocks:
    - First page: 1000 records
    - Second page: 1 record (triggers stop since len < limit)

    Expected: Both pages combined (1001 records)
    """
    page1_records = [
        {
            "id": f"rec-{i:04d}",
            "title": f"Opportunity {i}",
            "description": f"Description {i}",
            "date_posted": "2026-03-01",
            "date_due": "2026-04-15",
            "url": f"https://data.sfgov.org/dataset/rec-{i:04d}",
        }
        for i in range(1000)
    ]

    page2_records = [
        {
            "id": "rec-1000",
            "title": "Last Opportunity",
            "description": "Final record",
            "date_posted": "2026-03-01",
            "date_due": "2026-04-15",
            "url": "https://data.sfgov.org/dataset/rec-1000",
        }
    ]

    responses.add(
        responses.GET,
        "https://data.sfgov.org/resource/cqi5-hm2d.json",
        json=page1_records,
        status=200,
    )

    responses.add(
        responses.GET,
        "https://data.sfgov.org/resource/cqi5-hm2d.json",
        json=page2_records,
        status=200,
    )

    source = SocrataSource(
        source_id="sf_data",
        base_url="https://data.sfgov.org",
        dataset_ids=["cqi5-hm2d"],
        rate_limit_delay=0,
    )

    opportunities = source.fetch()

    assert len(opportunities) == 1001
    assert opportunities[0].opportunity_id == "rec-0000"
    assert opportunities[1000].opportunity_id == "rec-1000"
