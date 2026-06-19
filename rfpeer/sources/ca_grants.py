"""California Grants source scraper.

Fetches grant opportunities from the California grants API.
"""
from typing import List, Optional
from rfpeer.models import Opportunity
from rfpeer.sources.base import BaseClient


class CaGrantsSource(BaseClient):
    """Scraper for California grant opportunities.

    Attributes:
        base_url: API base URL for California grants
        rate_limit_delay: Seconds to wait between requests (default 0.5)
    """

    JURISDICTION = "California"
    SOURCE_ID = "ca_grants"

    def __init__(self, rate_limit_delay: float = 0.5):
        """Initialize CA Grants source.

        Args:
            rate_limit_delay: Seconds to wait between requests (default 0.5)
        """
        super().__init__(
            base_url="https://api.example.com",
            rate_limit_delay=rate_limit_delay,
        )

    def fetch(self) -> List[Opportunity]:
        """Fetch California grants.

        Calls the CA grants API with pagination support.
        Converts each grant record to an Opportunity.

        Returns:
            List of Opportunity records for all grants found
        """
        opportunities = []
        page = 1

        while True:
            data = self.get_json("/api/grants", params={"page": page})

            if not data or "grants" not in data:
                break

            grants = data.get("grants", [])
            if not grants:
                break

            for grant in grants:
                opportunity = self._convert_to_opportunity(grant)
                opportunities.append(opportunity)

            page += 1

        return opportunities

    def _convert_to_opportunity(self, grant: dict) -> Opportunity:
        """Convert a grant record to an Opportunity.

        Args:
            grant: Grant data from API

        Returns:
            Opportunity record
        """
        return Opportunity(
            source_id=self.SOURCE_ID,
            jurisdiction=self.JURISDICTION,
            opportunity_id=grant.get("id", ""),
            title=grant.get("title", ""),
            description=grant.get("description", ""),
            issuing_body=grant.get("agency", ""),
            opportunity_type="Grant",
            status="Open",
            open_date=grant.get("open_date", ""),
            close_date=grant.get("deadline", ""),
            url=grant.get("url", ""),
            raw_data=grant,
        )
