"""Fetcher orchestrator for RFPeer.

Coordinates fetching opportunities from all enabled sources and deduplicates results.
Routes to appropriate source implementations based on SOURCE_REGISTRY configuration.
"""

from typing import List, Optional, Set
from rfpeer.models import Opportunity
from rfpeer.config import SOURCE_REGISTRY


def _normalize(text: str) -> str:
    """Lowercase and normalize whitespace."""
    return " ".join(text.lower().split())


def _similar(a: str, b: str, threshold: float = 0.7) -> bool:
    """Return True if two strings share >= threshold fraction of words."""
    words_a = set(_normalize(a).split())
    words_b = set(_normalize(b).split())
    if not words_a and not words_b:
        return True
    if not words_a or not words_b:
        return False
    overlap = len(words_a & words_b) / max(len(words_a), len(words_b))
    return overlap >= threshold


def deduplicate(opportunities: List[Opportunity]) -> List[Opportunity]:
    """Remove exact duplicate opportunities (same source_id + opportunity_id).

    Preserves order of first occurrence.
    """
    seen_ids: Set[tuple] = set()
    unique = []

    for opp in opportunities:
        id_pair = (opp.source_id, opp.opportunity_id)
        if id_pair not in seen_ids:
            seen_ids.add(id_pair)
            unique.append(opp)

    return unique


def _fetch_source(source_id: str) -> List[Opportunity]:
    """Fetch opportunities from a specific source.

    Routes to the appropriate source implementation based on source_id.
    Uses generic clients (CkanSource, SocrataSource, etc.) configured with
    URLs from SOURCE_REGISTRY.

    Returns empty list on error.

    Args:
        source_id: Source identifier from SOURCE_REGISTRY

    Returns:
        List of Opportunity objects from that source
    """
    import logging
    logger = logging.getLogger(__name__)

    if source_id not in SOURCE_REGISTRY:
        return []

    source_config = SOURCE_REGISTRY[source_id]
    base_url = source_config.get("base_url", "")

    try:
        # --- Canadian CKAN sources ---
        if source_id in ("toronto", "bc_province", "ontario", "canada_open"):
            from rfpeer.sources.ckan import CkanSource
            return CkanSource(source_id=source_id, base_url=base_url).fetch()

        # --- Canadian Solr sources ---
        elif source_id in ("canada_grants", "canada_contracts"):
            from rfpeer.sources.solr import SolrSource
            return SolrSource(source_id=source_id, base_url=base_url).fetch()

        # --- Vancouver (Opendatasoft) ---
        elif source_id == "vancouver":
            from rfpeer.sources.opendatasoft import OpendatasoftSource
            return OpendatasoftSource(
                source_id=source_id,
                base_url=base_url,
                jurisdiction="Vancouver, BC",
            ).fetch()

        # --- SAM.gov ---
        elif source_id == "sam_gov":
            from rfpeer.sources.sam_gov import SamGovSource
            from rfpeer.config import load_config
            config = load_config()
            api_key = config["api_keys"].get("sam_gov") or ""
            return SamGovSource(api_key=api_key).fetch()

        # --- Grants.gov ---
        elif source_id == "grants_gov":
            from rfpeer.sources.grants_gov import GrantsGovSource
            return GrantsGovSource().fetch()

        # --- SBIR ---
        elif source_id == "sbir_gov":
            from rfpeer.sources.sbir import SbirSource
            return SbirSource().fetch()

        # --- USASpending ---
        elif source_id == "usaspending":
            from rfpeer.sources.usaspending import UsaSpendingSource
            return UsaSpendingSource().fetch()

        # --- NSF Awards ---
        elif source_id == "nsf_awards":
            from rfpeer.sources.nsf import NsfSource
            return NsfSource().fetch()

        # --- CA Grants (WordPress REST) ---
        elif source_id == "ca_grants":
            from rfpeer.sources.ca_grants import CaGrantsSource
            return CaGrantsSource().fetch()

        # --- Socrata sources (LA, NYC) ---
        elif source_id in ("la_data", "nyc_data"):
            from rfpeer.sources.socrata import SocrataSource
            from rfpeer.config import load_config
            config = load_config()
            app_token = config["api_keys"].get("socrata") or ""
            if source_id == "nyc_data":
                # City Record Online (dg92-zbpx) filtered to open Solicitations only
                return SocrataSource(
                    source_id=source_id,
                    base_url=base_url,
                    app_token=app_token,
                    dataset_ids=["dg92-zbpx"],
                    where_filter="type_of_notice_description='Solicitation' AND end_date >= '2025-01-01T00:00:00.000'",
                ).fetch()
            return SocrataSource(
                source_id=source_id,
                base_url=base_url,
                app_token=app_token,
            ).fetch()

        # --- NYC Checkbook ---
        elif source_id == "nyc_checkbook":
            from rfpeer.sources.nyc_checkbook import NycCheckbookSource
            from rfpeer.config import load_config
            config = load_config()
            api_key = config["api_keys"].get("nyc_checkbook") or ""
            return NycCheckbookSource(api_key=api_key).fetch()

        else:
            return []

    except Exception as e:
        logger.warning(f"Error fetching {source_id}: {e}")
        return []


def fetch_all_opportunities(enabled_sources: List[str]) -> List[Opportunity]:
    """Fetch opportunities from all enabled sources and deduplicate.

    Routes to _fetch_source() for each source in enabled_sources,
    collects all results, deduplicates, and returns unique list.

    Args:
        enabled_sources: List of source IDs to fetch from

    Returns:
        Deduplicated list of Opportunity objects
    """
    all_opportunities = []

    for source_id in enabled_sources:
        opportunities = _fetch_source(source_id)
        all_opportunities.extend(opportunities)

    # Deduplicate and return
    return deduplicate(all_opportunities)
