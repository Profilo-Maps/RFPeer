"""CKAN source client for Toronto, Ontario, BC, Open Canada and other CKAN-based portals."""

from typing import List, Optional, Dict, Any
from rfpeer.models import Opportunity
from rfpeer.sources.base import BaseClient
from rfpeer.config import get_keywords
from tqdm import tqdm


class CkanSource(BaseClient):
    """CKAN-based source client for fetching procurement opportunities.

    Supports:
    - Toronto City (Toronto.ca Open Data): Datastore-based procurement records
    - Ontario (data.ontario.ca): Package search for procurement datasets
    - BC (data.gov.bc.ca): Package search for contracts/grants
    - Open Canada (open.canada.ca): Package search for federal opportunities

    Attributes:
        source_id: Unique identifier for this source (e.g., 'toronto', 'ontario')
        base_url: Base URL of CKAN instance
        rate_limit_delay: Seconds to wait between requests (default 0.5)
    """

    def __init__(
        self,
        source_id: str,
        base_url: str,
        rate_limit_delay: float = 0.1,
    ):
        """Initialize CKAN source client.

        Args:
            source_id: Unique identifier for this source
            base_url: Base URL of CKAN instance (will be normalized)
            rate_limit_delay: Seconds to wait between requests (default 0.5)
        """
        super().__init__(
            base_url=base_url,
            rate_limit_delay=rate_limit_delay,
        )
        self.source_id = source_id
        # Search/filter keywords come from the targeting config (targeting.toml / example).
        ckan_kw = get_keywords("ckan", {})
        self.procurement_searches = ckan_kw.get("procurement_searches", [])
        self.intel_searches = ckan_kw.get("intel_searches", [])
        self.procurement_title_keywords = ckan_kw.get("procurement_title_keywords", [])
        self.intel_content_keywords = ckan_kw.get("intel_content_keywords", [])

    def fetch(self) -> List[Opportunity]:
        """Fetch opportunities from CKAN source.

        Routes to Toronto-specific method for Toronto source,
        generic package search for all others.

        Returns:
            List of Opportunity objects
        """
        if self.source_id == "toronto":
            return self._fetch_toronto()
        else:
            return self._fetch_generic()

    # Toronto open solicitations datastore resource ID (tobids-all-open-solicitations)
    TORONTO_SOLICITATIONS_RESOURCE_ID = "f676f46c-de76-4e94-bba7-0a3951aa0603"

    def _fetch_toronto(self) -> List[Opportunity]:
        """Fetch Toronto open solicitations from CKAN datastore.

        Uses the 'tobids-all-open-solicitations' dataset which contains all
        open RFPs, RFQs, tenders, etc. with a known stable resource ID.

        Fields: Document Number, RFx (Solicitation) Type, Issue Date,
        Submission Deadline, Solicitation Document Description, Division

        Returns:
            List of Opportunity objects
        """
        opportunities = []
        offset = 0
        limit = 100

        with tqdm(desc="  toronto pages", unit="pg", ncols=80, leave=False) as page_bar:
            while True:
                records_response = self.get_json(
                    "/api/3/action/datastore_search",
                    params={
                        "resource_id": self.TORONTO_SOLICITATIONS_RESOURCE_ID,
                        "offset": offset,
                        "limit": limit,
                    },
                )

                if not records_response or not records_response.get("success"):
                    break

                records = records_response.get("result", {}).get("records", [])
                if not records:
                    break

                for record in records:
                    opp_type = (record.get("RFx (Solicitation) Type") or "Solicitation").strip()
                    doc_num = str(record.get("Document Number") or "").strip()
                    title = (record.get("Solicitation Document Description") or "").strip()

                    if not doc_num or not title:
                        continue

                    opp = Opportunity(
                        source_id=self.source_id,
                        jurisdiction="Toronto, ON",
                        opportunity_id=doc_num,
                        title=title,
                        description=title,
                        issuing_body=record.get("Division", ""),
                        opportunity_type=opp_type,
                        status="Open",
                        open_date=record.get("Issue Date", ""),
                        close_date=record.get("Submission Deadline", ""),
                        url=f"https://toronto.ca/business-economy/doing-business-with-the-city/searching-for-a-city-procurement-opportunity/",
                        raw_data=record,
                    )
                    opportunities.append(opp)

                offset += limit
                total = records_response.get("result", {}).get("total", 0)
                page_bar.set_postfix_str(f"{len(opportunities)}/{total} records")
                page_bar.update(1)
                if offset >= total:
                    break

        return opportunities

    def _fetch_generic(self) -> List[Opportunity]:
        """Fetch from generic CKAN package_search.

        Two passes:
        1. Procurement search — only keeps datasets whose title contains
           procurement keywords (RFP, tender, solicitation, etc.)
        2. Intel search — keeps datasets relevant to the configured domain
           (software, data, analytics, etc.) as status="Intel"

        Returns:
            List of Opportunity objects
        """
        opportunities = []
        seen_ids: set = set()

        for keyword in tqdm(
            self.procurement_searches + self.intel_searches,
            desc=f"  {self.source_id} searches",
            unit="q",
            ncols=80,
            leave=False,
        ):
            is_intel_pass = keyword in self.intel_searches
            search_response = self.get_json(
                "/api/3/action/package_search",
                params={"q": keyword, "rows": 100},
            )
            if not search_response or not search_response.get("success"):
                continue

            for dataset in search_response.get("result", {}).get("results", []):
                dataset_id = dataset.get("id", "")
                if not dataset_id or dataset_id in seen_ids:
                    continue

                title = (dataset.get("title") or dataset.get("name") or "").strip()
                notes = (dataset.get("notes") or "").strip()
                title_lower = title.lower()
                content_lower = (title + " " + notes).lower()

                if not is_intel_pass:
                    # Procurement pass: only keep if title looks like an actual notice
                    if not any(kw in title_lower for kw in self.procurement_title_keywords):
                        continue
                    status = "Open"
                    opp_type = "Solicitation"
                else:
                    # Intel pass: only keep if content is domain-relevant
                    if not any(kw in content_lower for kw in self.intel_content_keywords):
                        continue
                    # Skip anything already captured as procurement
                    status = "Intel"
                    opp_type = "Dataset"

                seen_ids.add(dataset_id)
                opportunities.append(Opportunity(
                    source_id=self.source_id,
                    jurisdiction=self._get_jurisdiction_for_source(),
                    opportunity_id=dataset_id,
                    title=title,
                    description=notes,
                    issuing_body=dataset.get("organization", {}).get("title", "") if isinstance(dataset.get("organization"), dict) else "",
                    opportunity_type=opp_type,
                    status=status,
                    open_date=dataset.get("metadata_created", "")[:10] if dataset.get("metadata_created") else "",
                    close_date="",
                    url=dataset.get("url") or f"https://{self.base_url.split('//')[1]}/dataset/{dataset.get('name', '')}",
                    raw_data=dataset,
                ))

        return opportunities

    def _get_jurisdiction_for_source(self) -> str:
        """Get jurisdiction name for the source.

        Args:
            source_id: The source identifier

        Returns:
            Jurisdiction name
        """
        jurisdiction_map = {
            "ontario": "Ontario, CA",
            "bc": "British Columbia, CA",
            "open_canada": "Canada (Federal)",
        }
        return jurisdiction_map.get(self.source_id, "Canada")
