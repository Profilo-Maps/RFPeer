"""Socrata source client for LA, NY, NYC open data portals."""

import logging
from urllib.parse import urlparse
from typing import List, Optional, Dict, Any
from rfpeer.models import Opportunity
from rfpeer.sources.base import BaseClient
from rfpeer.config import get_keywords
from tqdm import tqdm


logger = logging.getLogger(__name__)

JURISDICTION_MAP = {
    "la_data": "Los Angeles, CA",
    "ny_state": "New York State, NY",
    "nyc_data": "New York City, NY",
    "ca_data": "California, CA",
    "sf_data": "San Francisco, CA",
    "sd_data": "San Diego, CA",
}


class SocrataSource(BaseClient):
    """Socrata-based source client for fetching procurement opportunities.

    Supports any Socrata open data portal. Uses:
    - /api/catalog/v1?domains={domain}&only=dataset for discovery
    - /resource/{id}.json for fetching rows

    Attributes:
        source_id: Unique identifier for this source
        base_url: Base URL of Socrata instance
        app_token: Optional Socrata app token for increased rate limits
    """

    def __init__(
        self,
        source_id: str,
        base_url: str,
        app_token: str = "",
        rate_limit_delay: float = 0.1,
        where_filter: str = "",
        dataset_ids: Optional[List[str]] = None,
        max_records: int = 5000,
    ):
        headers = {}
        if app_token:
            headers["X-App-Token"] = app_token

        super().__init__(base_url=base_url, rate_limit_delay=rate_limit_delay, headers=headers)
        self.source_id = source_id
        # Discovery keywords come from the targeting config (targeting.toml / example).
        self.keywords = get_keywords("socrata")
        self._domain = urlparse(base_url).netloc
        # Optional SoQL $where clause applied when fetching rows (e.g. to filter out awarded records)
        self._where_filter = where_filter
        # Optional explicit dataset IDs (bypasses catalog discovery)
        self._dataset_ids = dataset_ids or []
        self._max_records = max_records

    def fetch(self) -> List[Opportunity]:
        dataset_ids = self._dataset_ids if self._dataset_ids else self._discover_datasets()
        opportunities = []
        for dataset_id in dataset_ids:
            opportunities.extend(self._fetch_dataset(dataset_id))
        return opportunities

    def _discover_datasets(self) -> List[str]:
        """Discover datasets matching procurement keywords via Socrata catalog API.

        Uses /api/catalog/v1 with domain filter to avoid federated results
        from other portals.

        Returns:
            List of dataset IDs on this portal matching procurement keywords
        """
        response = self.get_json(
            "/api/catalog/v1",
            params={
                "domains": self._domain,
                "q": " ".join(self.keywords[:4]),
                "only": "dataset",
                "limit": 50,
            },
        )

        if not response:
            return []

        dataset_ids = []
        for result in response.get("results", []):
            resource = result.get("resource", {})
            dataset_id = resource.get("id", "")
            name = (resource.get("name") or "").lower()
            description = (resource.get("description") or "").lower()
            if dataset_id and any(kw in name or kw in description for kw in self.keywords):
                dataset_ids.append(dataset_id)

        return dataset_ids

    def _fetch_dataset(self, dataset_id: str) -> List[Opportunity]:
        """Fetch rows from a Socrata dataset using the /resource/{id}.json API.

        Args:
            dataset_id: Socrata dataset ID (e.g. "hf3r-utnq")

        Returns:
            List of Opportunity objects
        """
        opportunities = []
        limit = 1000
        offset = 0

        with tqdm(desc=f"  {self.source_id} rows", unit="rec", ncols=80, leave=False) as row_bar:
            while True:
                params: Dict[str, Any] = {"$limit": limit, "$offset": offset}
                if self._where_filter:
                    params["$where"] = self._where_filter
                response = self.get_json(f"/resource/{dataset_id}.json", params=params)

                if not response or not isinstance(response, list):
                    break

                for record in response:
                    opp = self._record_to_opportunity(record, dataset_id)
                    if opp.opportunity_id and opp.title:
                        opportunities.append(opp)

                row_bar.update(len(response))

                if len(response) < limit or len(opportunities) >= self._max_records:
                    break
                offset += limit

        return opportunities

    def _record_to_opportunity(self, record: Dict[str, Any], dataset_id: str) -> Opportunity:
        """Map a Socrata record to an Opportunity, handling field name variations."""
        # ID: try common field names
        opportunity_id = (
            record.get("rampid")
            or record.get("request_id")
            or record.get("solicitation_number")
            or record.get("contract_number")
            or record.get("id")
            or ""
        )
        # Title
        title = (
            record.get("title")
            or record.get("short_title")
            or record.get("solicitation_title")
            or record.get("contract_description")
            or record.get("name")
            or ""
        )
        # Dates
        open_date = (
            record.get("bidpost")
            or record.get("start_date")
            or record.get("posted_date")
            or record.get("open_date")
            or ""
        )
        close_date = (
            record.get("bidclose")
            or record.get("end_date")
            or record.get("due_date")
            or record.get("close_date")
            or record.get("closedate")   # LA RAMPLA uses no underscore
            or record.get("duedate")
            or ""
        )
        # Issuing body
        issuing_body = (
            record.get("agency_name")
            or record.get("department")
            or record.get("division")
            or record.get("issuing_body")
            or ""
        )

        url_raw = record.get("url") or record.get("link") or ""
        url = url_raw.get("url", "") if isinstance(url_raw, dict) else str(url_raw) if url_raw else ""

        return Opportunity(
            source_id=self.source_id,
            jurisdiction=JURISDICTION_MAP.get(self.source_id, "Unknown"),
            opportunity_id=str(opportunity_id),
            title=str(title),
            description=record.get("description") or str(title),
            issuing_body=str(issuing_body),
            opportunity_type=record.get("type") or record.get("procurement_type") or "Opportunity",
            status=record.get("status") or "Open",
            open_date=str(open_date),
            close_date=str(close_date),
            url=url,
            raw_data=record,
        )
