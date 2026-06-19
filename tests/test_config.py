import os
import pytest
from rfpeer.config import SOURCE_REGISTRY, SOURCE_GROUPS, get_enabled_sources, load_config


def test_source_registry_has_all_sources():
    """Verify all 20 sources are registered."""
    expected_sources = [
        "toronto", "vancouver", "bc_province", "ontario", "canada_open",
        "canada_grants", "canada_contracts", "sam_gov", "grants_gov",
        "sbir_gov", "usaspending", "nsf_awards", "ca_grants", "ca_data",
        "la_data", "sf_data", "sd_data", "ny_state", "nyc_data",
        "nyc_checkbook"
    ]
    assert len(SOURCE_REGISTRY) == 20
    assert set(SOURCE_REGISTRY.keys()) == set(expected_sources)

    # Verify each source has required fields
    for source_id, config in SOURCE_REGISTRY.items():
        assert "api_type" in config
        assert "base_url" in config
        assert "auth" in config


def test_source_groups():
    """Verify SOURCE_GROUPS has canada, us, california, newyork groups."""
    expected_groups = ["canada", "us", "california", "newyork"]
    assert set(SOURCE_GROUPS.keys()) == set(expected_groups)

    # Verify each group has sources
    for group in expected_groups:
        assert len(SOURCE_GROUPS[group]) > 0
        assert all(source_id in SOURCE_REGISTRY for source_id in SOURCE_GROUPS[group])


def test_get_enabled_sources_all():
    """When ENABLED_SOURCES='all', returns all sources."""
    sources = get_enabled_sources(override="all")
    assert len(sources) == 20
    assert set(sources) == set(SOURCE_REGISTRY.keys())


def test_get_enabled_sources_specific():
    """When ENABLED_SOURCES='toronto,sam_gov', returns those two."""
    sources = get_enabled_sources(override="toronto,sam_gov")
    assert set(sources) == {"toronto", "sam_gov"}


def test_get_enabled_sources_group():
    """When ENABLED_SOURCES='canada', returns all Canada sources."""
    sources = get_enabled_sources(override="canada")
    expected = set(SOURCE_GROUPS["canada"])
    assert set(sources) == expected


def test_load_config_defaults():
    """Verify defaults work when env vars not set."""
    # Save original env vars
    orig_intake = os.environ.get("INTAKE_DIR")
    orig_output = os.environ.get("OUTPUT_DIR")
    orig_min_score = os.environ.get("MIN_SCORE")

    try:
        # Remove env vars to test defaults
        os.environ.pop("INTAKE_DIR", None)
        os.environ.pop("OUTPUT_DIR", None)
        os.environ.pop("MIN_SCORE", None)

        config = load_config()
        assert config["intake_dir"] == "./intake"
        assert config["output_dir"] == "./output"
        assert config["min_score"] == 6
        assert "api_keys" in config

    finally:
        # Restore original env vars
        if orig_intake:
            os.environ["INTAKE_DIR"] = orig_intake
        if orig_output:
            os.environ["OUTPUT_DIR"] = orig_output
        if orig_min_score:
            os.environ["MIN_SCORE"] = orig_min_score
