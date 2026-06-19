"""USAspending.gov federal spending and contracts scraper.

Fetches contract awards from USAspending.gov API using NAICS code filtering.
"""

from typing import List, Optional, Dict, Any
from rfpeer.models import Opportunity
from rfpeer.sources.base import BaseClient


class UsaSpendingSource(BaseClient):
    """Scraper for USAspending.gov federal awards and contracts.

    Searches for contract awards related to data analytics and technology services
    by filtering on NAICS codes and time periods.

    Attributes:
        rate_limit_delay: Seconds to wait between requests
        base_url: USAspending.gov API base URL
    """

    # Relevant NAICS codes for technology and data services
    NAICS_CODES = ["541511", "541512", "541519", "518210"]

    def __init__(self, rate_limit_delay: float = 0.5):
        """Initialize USAspending source.

        Args:
            rate_limit_delay: Seconds to wait between requests (default 0.5)
        """
        super().__init__(
            base_url="https://api.usaspending.gov",
            rate_limit_delay=rate_limit_delay,
        )

    def fetch(self) -> List[Opportunity]:
        """Fetch awards from USAspending.

        Searches for recent contracts filtered by NAICS codes.

        Returns:
            List of Opportunity objects
        """
        opportunities = []

        # Build POST body with NAICS filtering
        payload = self._build_search_payload()

        result = self.post_json(
            "/api/v2/search/spending_by_award/",
            json_body=payload,
        )

        if result and "results" in result:
            for award_data in result["results"]:
                opp = self._parse_opportunity(award_data)
                if opp:
                    opportunities.append(opp)

        return opportunities

    def _build_search_payload(self) -> Dict[str, Any]:
        """Build POST request payload for USAspending API search.

        Returns:
            Dictionary with search filters
        """
        return {
            "filters": {
                "naics_codes": {"require": self.NAICS_CODES},
                "award_type_codes": ["A", "B", "C", "D"],  # Contracts
                "time_period": [{"start_date": "2024-01-01", "end_date": "2026-12-31"}],
            },
            "fields": [
                "Award ID", "Recipient Name", "Award Amount",
                "Awarding Agency", "Contract Award Type",
                "Start Date", "End Date", "Description",
            ],
            "limit": 100,
            "sort": "Start Date",
            "order": "desc",
            "subawards": False,
        }

    def _parse_opportunity(self, data: dict) -> Optional[Opportunity]:
        """Parse USAspending award data into Opportunity object.

        Args:
            data: Raw award data from API

        Returns:
            Opportunity object or None if parsing fails
        """
        try:
            award_id = data.get("Award ID") or str(data.get("internal_id", ""))
            return Opportunity(
                source_id="usaspending",
                jurisdiction="US Federal",
                opportunity_id=award_id,
                title=data.get("Description") or data.get("Recipient Name", ""),
                description=data.get("Description", ""),
                issuing_body=data.get("Awarding Agency", ""),
                opportunity_type=data.get("Contract Award Type") or "Contract",
                status="Awarded",
                open_date=data.get("Start Date", ""),
                close_date=data.get("End Date", ""),
                url=f"https://www.usaspending.gov/award/{data.get('generated_internal_id', '')}",
                raw_data=data,
            )
        except Exception:
            return None
