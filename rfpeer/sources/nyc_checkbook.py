"""New York City Checkbook source scraper.

Fetches contract opportunities from the NYC Checkbook API.
"""
from typing import List, Optional
from rfpeer.models import Opportunity
from rfpeer.sources.base import BaseClient


class NycCheckbookSource(BaseClient):
    """Scraper for NYC Checkbook contract opportunities.

    Attributes:
        api_key: API key for NYC Checkbook API
        base_url: API base URL for NYC Checkbook
        rate_limit_delay: Seconds to wait between requests (default 0.5)
    """

    JURISDICTION = "New York City"
    SOURCE_ID = "nyc_checkbook"

    def __init__(self, api_key: str = "", rate_limit_delay: float = 0.5):
        """Initialize NYC Checkbook source.

        Args:
            api_key: API key for NYC Checkbook API (default "")
            rate_limit_delay: Seconds to wait between requests (default 0.5)
        """
        self.api_key = api_key
        super().__init__(
            base_url="https://api.example.com",
            rate_limit_delay=rate_limit_delay,
        )

    def fetch(self) -> List[Opportunity]:
        """Fetch NYC Checkbook contracts.

        Returns empty list if no API key is configured.
        Otherwise calls the NYC Checkbook API to fetch contracts.

        Returns:
            List of Opportunity records for all contracts found
        """
        if not self.api_key:
            return []

        opportunities = []

        data = self.get_json(
            "/api",
            params={"api_key": self.api_key, "type": "contracts"}
        )

        if not data or "contracts" not in data:
            return opportunities

        contracts = data.get("contracts", [])
        for contract in contracts:
            opportunity = self._convert_to_opportunity(contract)
            opportunities.append(opportunity)

        return opportunities

    def _convert_to_opportunity(self, contract: dict) -> Opportunity:
        """Convert a contract record to an Opportunity.

        Args:
            contract: Contract data from API

        Returns:
            Opportunity record
        """
        return Opportunity(
            source_id=self.SOURCE_ID,
            jurisdiction=self.JURISDICTION,
            opportunity_id=contract.get("id", ""),
            title=contract.get("description", ""),
            description=f"Vendor: {contract.get('vendor', '')}\nAmount: ${contract.get('amount', 0)}",
            issuing_body=contract.get("agency", ""),
            opportunity_type="Contract",
            status="Open",
            open_date=contract.get("date", ""),
            close_date="",
            url=contract.get("url", ""),
            raw_data=contract,
        )
