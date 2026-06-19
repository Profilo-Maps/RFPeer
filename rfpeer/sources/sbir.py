"""SBIR (Small Business Innovation Research) program solicitations scraper.

Fetches solicitations from SBIR.gov API filtered by relevant agencies and keywords.
"""

from typing import List, Optional
from rfpeer.models import Opportunity
from rfpeer.sources.base import BaseClient
from rfpeer.config import get_keywords


class SbirSource(BaseClient):
    """Scraper for SBIR program solicitations.

    Fetches solicitations from participating agencies matching specific
    NAICS codes and keywords related to technology and data analytics.

    Attributes:
        rate_limit_delay: Seconds to wait between requests
        base_url: SBIR.gov API base URL
    """

    # Relevant federal agencies for SBIR
    RELEVANT_AGENCIES = {"NSF", "DOE", "DOD", "NASA", "DOT", "EPA", "DHS", "NIST", "NIH"}

    def __init__(self, rate_limit_delay: float = 0.5):
        """Initialize SBIR source.

        Args:
            rate_limit_delay: Seconds to wait between requests (default 0.5)
        """
        super().__init__(
            base_url="https://sbir.gov",
            rate_limit_delay=rate_limit_delay,
        )
        # Title-filter keywords come from the targeting config (targeting.toml / example).
        self.keywords = get_keywords("sbir_gov")

    def fetch(self) -> List[Opportunity]:
        """Fetch solicitations from SBIR.

        Returns:
            List of Opportunity objects
        """
        result = self.get_json("/api/solicitations.json")
        if not result or "solicitations" not in result:
            return []

        opportunities = []

        for sol_data in result["solicitations"]:
            # Filter by agency
            agency = sol_data.get("agency", "").upper()
            if agency not in self.RELEVANT_AGENCIES:
                continue

            # Filter by keywords in title
            title = sol_data.get("title", "").lower()
            if not any(keyword in title for keyword in self.keywords):
                continue

            opp = self._parse_opportunity(sol_data)
            if opp:
                opportunities.append(opp)

        return opportunities

    def _parse_opportunity(self, data: dict) -> Optional[Opportunity]:
        """Parse SBIR solicitation data into Opportunity object.

        Args:
            data: Raw solicitation data from API

        Returns:
            Opportunity object or None if parsing fails
        """
        try:
            return Opportunity(
                source_id="sbir",
                jurisdiction="US Federal",
                opportunity_id=data.get("solicitationID", ""),
                title=data.get("title", ""),
                description=data.get("description", ""),
                issuing_body=data.get("agency", ""),
                opportunity_type=data.get("solicitation_type", "SBIR"),
                status="Open",
                open_date=data.get("releaseDate", ""),
                close_date=data.get("deadlineDate", ""),
                url=data.get("solicitation_url", ""),
                raw_data=data,
            )
        except Exception:
            return None
