"""Configuration and source registry for RFPeer.

This module manages all source definitions, API configurations, and system settings.
"""

import os
import tomllib
from pathlib import Path
from typing import Dict, List, Optional, Any
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Project root (one level up from this rfpeer/ package).
PROJECT_ROOT = Path(__file__).resolve().parents[1]

# Targeting config: search keywords + priority programs. Your private, customized
# copy is targeting.toml (gitignored); targeting.example.toml ships as a template.
_TARGETING_PATH = PROJECT_ROOT / "targeting.toml"
_TARGETING_EXAMPLE = PROJECT_ROOT / "targeting.example.toml"
_targeting_cache: Optional[Dict[str, Any]] = None


def load_targeting() -> Dict[str, Any]:
    """Load the targeting config (keywords + priority programs).

    Prefers targeting.toml if present, else falls back to targeting.example.toml.
    Cached after first load.
    """
    global _targeting_cache
    if _targeting_cache is None:
        path = _TARGETING_PATH if _TARGETING_PATH.exists() else _TARGETING_EXAMPLE
        with open(path, "rb") as f:
            _targeting_cache = tomllib.load(f)
    return _targeting_cache


def get_keywords(section: str, default: Optional[Any] = None) -> Any:
    """Return the keyword config for a source section.

    Returns a list for most sources, or a dict of named lists for 'ckan'.
    """
    return load_targeting().get("keywords", {}).get(
        section, default if default is not None else []
    )


def get_priority_programs() -> List[Dict[str, Any]]:
    """Return the priority-programs table rows from the targeting config."""
    return load_targeting().get("priority_programs", [])

# Source registry with all 20 sources
SOURCE_REGISTRY: Dict[str, Dict[str, Any]] = {
    # Canadian sources
    "toronto": {
        "api_type": "ckan",
        "base_url": "https://ckan0.cf.opendata.inter.prod-toronto.ca",
        "auth": None,
    },
    "vancouver": {
        "api_type": "opendatasoft",
        "base_url": "https://opendata.vancouver.ca/api/explore/v2.1",
        "auth": None,
        "dead": True,
        "dead_reason": "Only awarded contracts dataset; no open bid/RFP data published",
    },
    "bc_province": {
        "api_type": "ckan",
        "base_url": "https://catalogue.data.gov.bc.ca",
        "auth": None,
    },
    "ontario": {
        "api_type": "ckan",
        "base_url": "https://data.ontario.ca",
        "auth": None,
    },
    "canada_open": {
        "api_type": "ckan",
        "base_url": "https://open.canada.ca/data",
        "auth": None,
    },
    "canada_grants": {
        "api_type": "solr",
        "base_url": "https://search.open.canada.ca/grants/en/select",
        "auth": None,
        "dead": True,
        "dead_reason": "Solr endpoint returns 404",
    },
    "canada_contracts": {
        "api_type": "solr",
        "base_url": "https://search.open.canada.ca/contracts/en/select",
        "auth": None,
        "dead": True,
        "dead_reason": "Solr endpoint returns 404",
    },
    # US Federal sources
    "sam_gov": {
        "api_type": "rest_api",
        "base_url": "https://api.sam.gov/opportunities",
        "auth": "api_key",
    },
    "grants_gov": {
        "api_type": "rest_api",
        "base_url": "https://api.grants.gov/v1",
        "auth": None,
    },
    "sbir_gov": {
        "api_type": "rest_api",
        "base_url": "https://sbir.gov/api",
        "auth": None,
        "dead": True,
        "dead_reason": "DNS resolution failure (api.sbir.gov unreachable)",
    },
    "usaspending": {
        "api_type": "rest_api",
        "base_url": "https://api.usaspending.gov",
        "auth": None,
        "intel_only": True,
    },
    "nsf_awards": {
        "api_type": "rest_api",
        "base_url": "https://api.nsf.gov/services/v1",
        "auth": None,
        "intel_only": True,
    },
    # California sources
    "ca_grants": {
        "api_type": "rest_api",
        "base_url": "https://grants.ca.gov/api",
        "auth": None,
        "dead": True,
        "dead_reason": "Host unreachable (api.grants.ca.gov)",
    },
    "ca_data": {
        "api_type": "socrata",
        "base_url": "https://data.ca.gov",
        "auth": "app_token",
        "dead": True,
        "dead_reason": "Socrata catalog returns 404 (no procurement datasets)",
    },
    "la_data": {
        "api_type": "socrata",
        "base_url": "https://data.lacity.org",
        "auth": "app_token",
    },
    "sf_data": {
        "api_type": "socrata",
        "base_url": "https://data.sfgov.org",
        "auth": "app_token",
        "dead": True,
        "dead_reason": "No procurement datasets found in catalog",
    },
    "sd_data": {
        "api_type": "socrata",
        "base_url": "https://data.sandiego.gov",
        "auth": "app_token",
        "dead": True,
        "dead_reason": "Socrata catalog returns 404",
    },
    # New York sources
    "ny_state": {
        "api_type": "socrata",
        "base_url": "https://data.ny.gov",
        "auth": None,
        "dead": True,
        "dead_reason": "Only awarded contract reports (no open solicitations found)",
    },
    "nyc_data": {
        "api_type": "rest_api",
        "base_url": "https://data.cityofnewyork.us/api",
        "auth": "app_token",
    },
    "nyc_checkbook": {
        "api_type": "rest_api",
        "base_url": "https://api.checkbooknyc.com",
        "auth": "api_key",
        "intel_only": True,
    },
}

# Source grouping by region
SOURCE_GROUPS: Dict[str, List[str]] = {
    "canada": [
        "toronto",
        "vancouver",
        "bc_province",
        "ontario",
        "canada_open",
        "canada_grants",
        "canada_contracts",
    ],
    "us": [
        "sam_gov",
        "grants_gov",
        "sbir_gov",
        "usaspending",
        "nsf_awards",
    ],
    "california": [
        "ca_grants",
        "ca_data",
        "la_data",
        "sf_data",
        "sd_data",
    ],
    "newyork": [
        "ny_state",
        "nyc_data",
        "nyc_checkbook",
    ],
}


def get_enabled_sources(override: Optional[str] = None) -> List[str]:
    """Parse ENABLED_SOURCES env var and return list of source IDs.

    Supports:
    - "all" — returns all 20 sources
    - "canada", "us", "california", "newyork" — returns sources in that group
    - "toronto,sam_gov" — returns specific sources (comma-separated)

    Args:
        override: If provided, use this instead of ENABLED_SOURCES env var

    Returns:
        List of source IDs to process
    """
    sources_str = override or os.environ.get("ENABLED_SOURCES", "all")
    sources_str = sources_str.strip()

    # Handle "all"
    if sources_str.lower() == "all":
        return list(SOURCE_REGISTRY.keys())

    # Handle comma-separated list or group names
    items = [item.strip() for item in sources_str.split(",")]
    result = []

    for item in items:
        item = item.lower()
        # Check if it's a group name
        if item in SOURCE_GROUPS:
            result.extend(SOURCE_GROUPS[item])
        # Check if it's a source ID
        elif item in SOURCE_REGISTRY:
            result.append(item)

    return result


def load_config() -> Dict[str, Any]:
    """Load configuration from environment variables with defaults.

    Returns:
        Dictionary with keys:
        - intake_dir: Path to intake directory (default: "./intake")
        - output_dir: Path to output directory (default: "./output")
        - min_score: Minimum relevance score threshold (default: 6)
        - api_keys: Dictionary of API keys for services that need auth
    """
    config = {
        "intake_dir": os.environ.get("INTAKE_DIR", "./intake"),
        "output_dir": os.environ.get("OUTPUT_DIR", "./output"),
        "min_score": int(os.environ.get("MIN_SCORE", "6")),
        "api_keys": {
            "sam_gov": os.environ.get("SAM_GOV_API_KEY"),
            "socrata": os.environ.get("SOCRATA_APP_TOKEN"),
            "nyc_checkbook": os.environ.get("NYC_CHECKBOOK_API_KEY"),
        },
    }
    return config
