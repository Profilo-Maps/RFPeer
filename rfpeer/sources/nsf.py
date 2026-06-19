"""NSF (National Science Foundation) awards scraper.

Fetches research awards from NSF API using keyword search.
"""

from typing import List, Optional
from rfpeer.models import Opportunity
from rfpeer.sources.base import BaseClient
from rfpeer.config import get_keywords


class NsfSource(BaseClient):
    """Scraper for NSF research awards.

    Searches for NSF awards matching the keywords configured in the targeting
    config (targeting.toml / targeting.example.toml).

    Attributes:
        rate_limit_delay: Seconds to wait between requests
        base_url: NSF API base URL
    """

    def __init__(self, rate_limit_delay: float = 0.5):
        """Initialize NSF source.

        Args:
            rate_limit_delay: Seconds to wait between requests (default 0.5)
        """
        super().__init__(
            base_url="https://api.nsf.gov",
            rate_limit_delay=rate_limit_delay,
        )
        # Search keywords come from the targeting config (targeting.toml / example).
        self.keywords = get_keywords("nsf_awards")

    def fetch(self) -> List[Opportunity]:
        """Fetch awards from NSF.

        Searches using keywords and deduplicates by award ID.

        Returns:
            List of Opportunity objects
        """
        opportunities = []
        seen_ids = set()

        for keyword in self.keywords:
            results = self._search(keyword)
            if results:
                for award_data in results:
                    award_id = award_data.get("id")
                    if award_id and award_id not in seen_ids:
                        seen_ids.add(award_id)
                        opp = self._parse_opportunity(award_data)
                        if opp:
                            opportunities.append(opp)

        return opportunities

    def _search(self, keyword: str) -> Optional[List]:
        """Search NSF for awards matching keyword.

        Args:
            keyword: Search keyword

        Returns:
            List of award data dictionaries or None on failure
        """
        params = {
            "keyword": keyword,
            "printFields": "id,title,abstractText,awardDate,expirationDate,awardAmount,organization",
        }

        result = self.get_json(
            "/services/v1/awards.json",
            params=params,
        )

        if result and "response" in result and "award" in result["response"]:
            return result["response"]["award"]

        return None

    def _parse_opportunity(self, data: dict) -> Optional[Opportunity]:
        """Parse NSF award data into Opportunity object.

        Args:
            data: Raw award data from API

        Returns:
            Opportunity object or None if parsing fails
        """
        try:
            return Opportunity(
                source_id="nsf",
                jurisdiction="US Federal",
                opportunity_id=data.get("id", ""),
                title=data.get("title", ""),
                description=data.get("abstractText", ""),
                issuing_body=data.get("organization", "National Science Foundation"),
                opportunity_type="Research Award",
                status="Active",
                open_date=data.get("awardDate", "") or data.get("date", ""),
                close_date=data.get("expDate", "") or data.get("expirationDate", ""),
                url=data.get("awardUrl", ""),
                raw_data=data,
            )
        except Exception:
            return None
