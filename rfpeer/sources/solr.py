from typing import List, Dict, Any, Optional
from rfpeer.sources.base import BaseClient
from rfpeer.models import Opportunity
from rfpeer.config import get_keywords


class SolrSource(BaseClient):
    """Solr source client for Canada grants and contracts.

    Searches the Government of Canada's Solr instances for grants and contracts
    matching the keywords configured in the targeting config.

    Attributes:
        source_id: Identifier for this source (e.g., "solr_grants", "solr_contracts")
        base_url: Base URL for the Solr instance
        rate_limit_delay: Seconds to wait between requests
        is_grants: True if searching grants, False if searching contracts
    """

    def __init__(
        self,
        source_id: str,
        base_url: str,
        rate_limit_delay: float = 0.5,
    ):
        """Initialize the Solr source client.

        Args:
            source_id: Identifier for this source (e.g., "solr_grants", "solr_contracts")
            base_url: Base URL for the Solr instance
            rate_limit_delay: Seconds to wait between requests (default 0.5)
        """
        super().__init__(base_url=base_url, rate_limit_delay=rate_limit_delay)
        self.source_id = source_id
        # Determine if this is a grants or contracts source based on base_url
        self.is_grants = "grants" in base_url.lower()
        # Search keywords come from the targeting config (targeting.toml / example).
        self.keywords = get_keywords("solr")

    def fetch(self) -> List[Opportunity]:
        """Fetch opportunities from Solr by searching keywords.

        Searches all SEARCH_KEYWORDS and converts matching documents to Opportunity objects.

        Returns:
            List of Opportunity objects
        """
        opportunities = []
        seen_ids = set()

        for keyword in self.keywords:
            results = self._search(keyword)
            if results:
                for doc in results:
                    opp = self._doc_to_opportunity(doc)
                    # Avoid duplicates
                    if opp.opportunity_id not in seen_ids:
                        opportunities.append(opp)
                        seen_ids.add(opp.opportunity_id)

        return opportunities

    def _search(self, keyword: str) -> Optional[List[Dict[str, Any]]]:
        """Search Solr for opportunities matching a keyword.

        Calls the Solr API with the keyword and returns matching documents.

        Args:
            keyword: Search keyword (e.g., "data analytics")

        Returns:
            List of Solr documents, or None on failure
        """
        params = {
            "q": keyword,
            "rows": 100,
            "wt": "json",
        }

        response = self.get_json("", params=params)
        if response and "response" in response and "docs" in response["response"]:
            return response["response"]["docs"]

        return None

    def _doc_to_opportunity(self, doc: Dict[str, Any]) -> Opportunity:
        """Convert a Solr document to an Opportunity object.

        Handles both grants and contracts with different field mappings:
        - Grants: ref_number, title_en, owner_org_title, agreement_start_date, agreement_end_date
        - Contracts: reference_number, description_en, owner_org_title, contract_date, delivery_date

        Args:
            doc: Solr document

        Returns:
            Opportunity object
        """
        if self.is_grants:
            opportunity_id = doc.get("ref_number", "")
            title = doc.get("title_en", "")
            open_date = doc.get("agreement_start_date", "")
            close_date = doc.get("agreement_end_date", "")
            opportunity_type = "Grant"
        else:
            opportunity_id = doc.get("reference_number", "")
            title = doc.get("description_en", "")
            open_date = doc.get("contract_date", "")
            close_date = doc.get("delivery_date", "")
            opportunity_type = "Contract"

        issuing_body = doc.get("owner_org_title", "Government of Canada")
        jurisdiction = "Canada"
        url = ""

        return Opportunity(
            source_id=self.source_id,
            jurisdiction=jurisdiction,
            opportunity_id=opportunity_id,
            title=title,
            description=title,
            issuing_body=issuing_body,
            opportunity_type=opportunity_type,
            status="Open",
            open_date=open_date,
            close_date=close_date,
            url=url,
            raw_data={
                "is_grants": self.is_grants,
                "solr_doc": doc,
            },
        )
