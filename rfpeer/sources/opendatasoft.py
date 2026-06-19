"""Opendatasoft API source client for fetching procurement opportunities.

Supports any Opendatasoft instance, but primarily designed for Vancouver Open Data.
"""

from typing import List, Optional, Dict, Any
from rfpeer.models import Opportunity
from rfpeer.sources.base import BaseClient


class OpendatasoftSource(BaseClient):
    """Opendatasoft API source client.

    Fetches procurement opportunities from Opendatasoft portals by:
    1. Discovering datasets via /catalog/datasets endpoint
    2. Filtering datasets by procurement-related keywords
    3. Fetching records from each dataset via /catalog/datasets/{id}/records
    4. Converting records to Opportunity objects

    Attributes:
        source_id: Identifier for this source (e.g., "vancouver")
        base_url: Base URL for Opendatasoft API (e.g., "https://opendata.vancouver.ca/api/v2/")
        rate_limit_delay: Seconds to wait between API requests (default 0.5)
        jurisdiction: Geographic jurisdiction for opportunities from this source
    """

    # Keywords to filter datasets by procurement relevance
    PROCUREMENT_KEYWORDS = [
        "contract",
        "procurement",
        "bid",
        "rfp",
        "solicitation",
        "tender",
        "vendor",
    ]

    def __init__(
        self,
        source_id: str,
        base_url: str,
        rate_limit_delay: float = 0.5,
        jurisdiction: str = "Vancouver, BC",
    ):
        """Initialize Opendatasoft source client.

        Args:
            source_id: Identifier for this source (e.g., "vancouver")
            base_url: Base URL for Opendatasoft API
            rate_limit_delay: Seconds to wait between requests (default 0.5)
            jurisdiction: Geographic jurisdiction for opportunities (default "Vancouver, BC")
        """
        super().__init__(base_url=base_url, rate_limit_delay=rate_limit_delay)
        self.source_id = source_id
        self.jurisdiction = jurisdiction

    def fetch(self) -> List[Opportunity]:
        """Fetch opportunities from Opendatasoft portal.

        Discovers datasets, filters by procurement keywords, fetches records,
        and converts to Opportunity objects.

        Returns:
            List of Opportunity objects
        """
        opportunities = []

        # Discover datasets
        datasets = self._discover_datasets()
        if not datasets:
            return opportunities

        # Fetch records from each dataset
        for dataset in datasets:
            dataset_id = dataset.get("dataset_id")
            dataset_title = dataset.get("metas", {}).get("title", "Unknown")

            if not dataset_id:
                continue

            records = self._fetch_records(dataset_id)
            if not records:
                continue

            # Convert records to opportunities
            for record in records:
                opp = self._to_opportunity(record, dataset_id, dataset_title)
                if opp:
                    opportunities.append(opp)

        return opportunities

    def _discover_datasets(self) -> List[Dict[str, Any]]:
        """Discover datasets from catalog using the explore v2.1 API.

        Calls /catalog/datasets with keyword where-filter and checks titles
        for procurement relevance.

        Returns:
            List of datasets matching procurement criteria
        """
        relevant_datasets = []

        response = self.get_json("/catalog/datasets", params={"limit": 100})
        if not response:
            return relevant_datasets

        # explore v2.1 returns {"total_count": N, "results": [...]}
        datasets = response.get("results") or response.get("datasets", [])

        for dataset in datasets:
            # v2.1: dataset_id at top level; metas nested under metas.default
            dataset_id = dataset.get("dataset_id", "")
            metas = dataset.get("metas", {})
            default_metas = metas.get("default", metas)  # v2.1 nests under "default"
            title = (default_metas.get("title") or "").lower()
            description = (default_metas.get("description") or "").lower()
            combined = f"{title} {description}"

            if dataset_id and any(kw in combined for kw in self.PROCUREMENT_KEYWORDS):
                relevant_datasets.append({"dataset_id": dataset_id, "metas": metas})

        return relevant_datasets

    def _fetch_records(self, dataset_id: str) -> List[Dict[str, Any]]:
        """Fetch records from a specific dataset using the explore v2.1 API.

        Args:
            dataset_id: ID of the dataset to fetch records from

        Returns:
            List of records from the dataset
        """
        all_records = []
        offset = 0
        limit = 100

        while True:
            response = self.get_json(
                f"/catalog/datasets/{dataset_id}/records",
                params={"limit": limit, "offset": offset},
            )

            if not response:
                break

            # v2.1 returns {"total_count": N, "results": [...]}
            records = response.get("results") or response.get("records", [])
            if not records:
                break

            all_records.extend(records)

            total_count = response.get("total_count", 0)
            if offset + limit >= total_count:
                break

            offset += limit

        return all_records

    def _to_opportunity(
        self,
        record: Dict[str, Any],
        dataset_id: str,
        dataset_title: str
    ) -> Optional[Opportunity]:
        """Convert an Opendatasoft record to an Opportunity object.

        Args:
            record: Record from Opendatasoft API
            dataset_id: ID of the dataset the record came from
            dataset_title: Title of the dataset

        Returns:
            Opportunity object or None if required fields are missing
        """
        # v2.1: fields live directly on the record dict (not nested under "record.fields")
        # Fall back to old v2 structure just in case
        if "record" in record and "fields" in record["record"]:
            fields = record["record"]["fields"]
            opportunity_id = record["record"].get("id")
        else:
            fields = record
            opportunity_id = record.get("id") or record.get("record_id")

        # Required fields
        title = fields.get("title") or fields.get("bid_description") or fields.get("name")
        description = fields.get("description") or fields.get("bid_description") or ""
        url = fields.get("url", "")

        # Validation: must have at least title and ID
        if not opportunity_id or not title:
            return None

        # Optional fields with defaults
        issuing_body = fields.get("issuing_body", "")
        opportunity_type = fields.get("opportunity_type", "RFP")
        status = fields.get("status", "Open")
        open_date = fields.get("open_date", "")
        close_date = fields.get("close_date", "")

        return Opportunity(
            source_id=self.source_id,
            jurisdiction=self.jurisdiction,
            opportunity_id=str(opportunity_id),
            title=title,
            description=description,
            issuing_body=issuing_body,
            opportunity_type=opportunity_type,
            status=status,
            open_date=open_date,
            close_date=close_date,
            url=url,
            raw_data={
                "record": record,
                "dataset_id": dataset_id,
                "dataset_title": dataset_title
            }
        )
