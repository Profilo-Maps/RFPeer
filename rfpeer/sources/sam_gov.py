"""SAM.gov (System for Award Management) federal opportunities scraper.

Fetches opportunities from SAM.gov API using keyword search and NAICS code filtering.
"""

from typing import List, Optional
from rfpeer.models import Opportunity
from rfpeer.sources.base import BaseClient
from rfpeer.config import get_keywords


class SamGovSource(BaseClient):
    """Scraper for SAM.gov federal opportunities.

    Searches for opportunities matching specific NAICS codes and keywords
    related to data analytics, machine learning, and artificial intelligence.

    Attributes:
        api_key: SAM.gov API key (required to fetch data)
        rate_limit_delay: Seconds to wait between requests
        base_url: SAM.gov API base URL
    """

    # Relevant NAICS codes for technology and data services
    RELEVANT_NAICS = ["541511", "541512", "541519", "518210", "541715"]

    def __init__(self, api_key: str = "", rate_limit_delay: float = 0.5):
        """Initialize SAM.gov source.

        Args:
            api_key: SAM.gov API key (required)
            rate_limit_delay: Seconds to wait between requests (default 0.5)
        """
        super().__init__(
            base_url="https://api.sam.gov",
            rate_limit_delay=rate_limit_delay,
        )
        self.api_key = api_key
        # Search keywords come from the targeting config (targeting.toml / example).
        self.keywords = get_keywords("sam_gov")

    def fetch(self) -> List[Opportunity]:
        """Fetch opportunities from SAM.gov.

        Returns empty list if API key is not provided.

        Returns:
            List of Opportunity objects
        """
        if not self.api_key:
            return []

        opportunities = []
        seen_ids = set()

        for keyword in self.keywords:
            results = self._search(keyword)
            if results:
                for opp_data in results:
                    opp_id = opp_data.get("opportunityID")
                    if opp_id and opp_id not in seen_ids:
                        seen_ids.add(opp_id)
                        opp = self._parse_opportunity(opp_data)
                        if opp:
                            opportunities.append(opp)

        return opportunities

    def _search(self, keyword: str) -> Optional[List]:
        """Search SAM.gov for opportunities matching keyword and NAICS codes.

        Args:
            keyword: Search keyword

        Returns:
            List of opportunity data dictionaries or None on failure
        """
        params = {
            "keyword": keyword,
            "ptype": "opp",
            "ncode": ",".join(self.RELEVANT_NAICS),
            "limit": 100,
            "api_key": self.api_key,
        }

        result = self.get_json("/opportunities/v2/search", params=params)
        if result and "opportunitiesData" in result:
            return result["opportunitiesData"]

        return None

    def _parse_opportunity(self, data: dict) -> Optional[Opportunity]:
        """Parse SAM.gov opportunity data into Opportunity object.

        Args:
            data: Raw opportunity data from API

        Returns:
            Opportunity object or None if parsing fails
        """
        try:
            return Opportunity(
                source_id="sam_gov",
                jurisdiction="US Federal",
                opportunity_id=data.get("opportunityID", ""),
                title=data.get("title", ""),
                description=data.get("description", ""),
                issuing_body=data.get("agency", ""),
                opportunity_type=data.get("opportunityType", "RFP"),
                status=data.get("status", "Open"),
                open_date=data.get("postedDate", ""),
                close_date=data.get("closeDate", ""),
                url=data.get("opportunityUrl", ""),
                raw_data=data,
            )
        except Exception:
            return None
