import tempfile
from pathlib import Path
import pytest
from rfpeer.models import Opportunity


@pytest.fixture
def tmp_intake():
    """Temporary intake directory for testing."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def tmp_output():
    """Temporary output directory for testing."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


# Sample Toronto RFP record with key fields
SAMPLE_TORONTO_RECORD = {
    "Document Number": "4716-24-7201",
    "Solicitation Document Description": "GIS Data Quality Improvement",
    "Division": "Information & Technology Division",
    "RFx (Solicitation) Type": "RFP",
    "Issue Date": "2026-01-15",
    "Submission Deadline": "2026-04-01",
}

# Sample Toronto record filtered out due to missing Document Number
SAMPLE_TORONTO_AWARDED = {
    "Document Number": "",
    "Solicitation Document Description": "Network Infrastructure Upgrade",
    "Division": "Information & Technology Division",
    "RFx (Solicitation) Type": "RFQ",
    "Issue Date": "2025-10-01",
    "Submission Deadline": "2025-12-15",
}


@pytest.fixture
def sample_toronto_record():
    """Fixture providing a sample Toronto RFP record."""
    return SAMPLE_TORONTO_RECORD.copy()


@pytest.fixture
def sample_toronto_awarded():
    """Fixture providing a sample Toronto awarded record (should be filtered)."""
    return SAMPLE_TORONTO_AWARDED.copy()
