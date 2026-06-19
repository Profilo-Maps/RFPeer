import tempfile
from pathlib import Path
import responses
import pytest
from rfpeer.models import Opportunity
from rfpeer.downloader import download_documents, _extract_document_urls


def _make_opp(
    source_id: str = "test_source",
    opportunity_id: str = "opp-001",
    title: str = "Test Opportunity",
    url: str = "https://example.com/opp",
    raw_data: dict = None,
    **kwargs
) -> Opportunity:
    """Helper to create test opportunities."""
    if raw_data is None:
        raw_data = {}

    defaults = {
        "jurisdiction": "Test Jurisdiction",
        "description": "Test description",
        "issuing_body": "Test Body",
        "opportunity_type": "RFP",
        "status": "Open",
        "open_date": "2026-01-01",
        "close_date": "2099-12-31",
    }
    defaults.update(kwargs)
    return Opportunity(
        source_id=source_id,
        opportunity_id=opportunity_id,
        title=title,
        url=url,
        raw_data=raw_data,
        **defaults
    )


@responses.activate
def test_download_documents_success():
    """Test successful download of documents with mocked HTTP response."""
    # Mock HTTP response for PDF download
    pdf_content = b"%PDF-1.4\n%Mock PDF content"
    responses.add(
        responses.GET,
        "https://example.com/docs/proposal.pdf",
        body=pdf_content,
        status=200,
    )

    # Create opportunity with resourceLinks in raw_data
    opp = _make_opp(
        source_id="test_source",
        opportunity_id="opp-001",
        raw_data={
            "resourceLinks": [
                {"href": "https://example.com/docs/proposal.pdf", "title": "Proposal"}
            ]
        }
    )

    with tempfile.TemporaryDirectory() as tmpdir:
        docs_dir = Path(tmpdir)
        result = download_documents(opp, docs_dir)

        # Verify result structure
        assert isinstance(result, dict)
        assert "downloaded" in result
        assert "auth_required" in result

        # Verify documents were downloaded
        assert len(result["downloaded"]) == 1
        assert result["downloaded"][0].name == "document_0.pdf"
        assert result["downloaded"][0].exists()

        # Verify auth_required list is empty
        assert len(result["auth_required"]) == 0

        # Verify file content
        with open(result["downloaded"][0], "rb") as f:
            content = f.read()
        assert content == pdf_content


@responses.activate
def test_download_documents_auth_required():
    """Test handling of 401 authentication required response."""
    # Mock 401 response
    responses.add(
        responses.GET,
        "https://example.com/docs/restricted.pdf",
        status=401,
    )

    # Create opportunity with document_links in raw_data
    opp = _make_opp(
        source_id="test_source",
        opportunity_id="opp-002",
        raw_data={
            "document_links": [
                {
                    "url": "https://example.com/docs/restricted.pdf",
                    "title": "Restricted Document"
                }
            ]
        }
    )

    with tempfile.TemporaryDirectory() as tmpdir:
        docs_dir = Path(tmpdir)
        result = download_documents(opp, docs_dir)

        # Verify result structure
        assert isinstance(result, dict)
        assert "downloaded" in result
        assert "auth_required" in result

        # Verify no documents were downloaded
        assert len(result["downloaded"]) == 0

        # Verify auth_required list contains the document
        assert len(result["auth_required"]) == 1
        auth_doc = result["auth_required"][0]
        assert isinstance(auth_doc, dict)
        assert "title" in auth_doc
        assert "url" in auth_doc
        assert "reason" in auth_doc
        assert auth_doc["reason"] == "auth_required"
        assert auth_doc["url"] == "https://example.com/docs/restricted.pdf"
