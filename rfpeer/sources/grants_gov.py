"""Grants.gov grants and funding opportunities scraper.

Fetches opportunities from Grants.gov API using keyword search.
"""

from typing import List, Optional
from rfpeer.models import Opportunity
from rfpeer.sources.base import BaseClient
from rfpeer.config import get_keywords
from tqdm import tqdm


class GrantsGovSource(BaseClient):
    """Scraper for Grants.gov opportunities.

    Searches for grants matching the keywords configured in the targeting
    config (targeting.toml / targeting.example.toml).

    Attributes:
        rate_limit_delay: Seconds to wait between requests
        base_url: Grants.gov API base URL
    """

    def __init__(self, rate_limit_delay: float = 0.5):
        """Initialize Grants.gov source.

        Args:
            rate_limit_delay: Seconds to wait between requests (default 0.5)
        """
        super().__init__(
            base_url="https://api.grants.gov/v1",
            rate_limit_delay=rate_limit_delay,
        )
        # Search keywords come from the targeting config (targeting.toml / example).
        self.keywords = get_keywords("grants_gov")

    def fetch(self) -> List[Opportunity]:
        """Fetch grants from Grants.gov.

        Returns:
            List of Opportunity objects
        """
        opportunities = []
        seen_ids = set()

        for keyword in tqdm(self.keywords, desc="  grants_gov keywords", unit="kw", ncols=80, leave=False):
            results = self._search(keyword)
            if results:
                for grant_data in results:
                    grant_id = str(grant_data.get("id", ""))
                    if grant_id and grant_id not in seen_ids:
                        seen_ids.add(grant_id)
                        opp = self._parse_opportunity(grant_data)
                        if opp:
                            opportunities.append(opp)

        return opportunities

    def _search(self, keyword: str) -> Optional[List]:
        """Search Grants.gov for opportunities matching keyword.

        Uses the /api/search2 POST endpoint (the legacy GET endpoint was retired).

        Args:
            keyword: Search keyword

        Returns:
            List of grant data dictionaries or None on failure
        """
        payload = {
            "keyword": keyword,
            "oppStatuses": "posted",
            "rows": 100,
        }

        result = self.post_json("/api/search2", json_body=payload)
        if result and result.get("errorcode") == 0:
            return result.get("data", {}).get("oppHits", [])

        return None

    def _parse_opportunity(self, data: dict) -> Optional[Opportunity]:
        """Parse Grants.gov opportunity data into Opportunity object.

        Args:
            data: Raw grant data from API

        Returns:
            Opportunity object or None if parsing fails
        """
        try:
            return Opportunity(
                source_id="grants_gov",
                jurisdiction="US Federal",
                opportunity_id=str(data.get("id", "")),
                title=data.get("title", ""),
                description=data.get("synopsis", "") or data.get("title", ""),
                issuing_body=data.get("agency", "") or data.get("agencyCode", ""),
                opportunity_type=data.get("instrumentType", "Grant"),
                status="Open",
                open_date=data.get("openDate", ""),
                close_date=data.get("closeDate", ""),
                url=f"https://grants.gov/search-results-detail/{data.get('id', '')}",
                raw_data=data,
            )
        except Exception:
            return None
