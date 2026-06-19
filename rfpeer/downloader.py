"""
Document downloader for RFPeer.

Handles downloading PDF and document files from opportunities,
tracking authentication failures, and organizing downloaded files.
"""

from pathlib import Path
from typing import Dict, List, Any, Tuple
import requests
from rfpeer.models import Opportunity


def _extract_document_urls(opp: Opportunity) -> List[Tuple[str, str]]:
    """
    Extract document URLs from opportunity raw_data.

    Checks common URL field patterns in raw_data:
    - resourceLinks: list of dicts with 'href' and optional 'title'
    - document_links: list of dicts with 'url' and optional 'title'
    - attachments: list of dicts with 'url' and optional 'title'
    - documents: list of dicts with 'url' and optional 'title'

    Falls back to opp.url if it ends with .pdf.

    Args:
        opp: Opportunity instance

    Returns:
        List of tuples: (url, title)
    """
    urls = []

    raw_data = opp.raw_data or {}

    # Check resourceLinks (common in some sources)
    if "resourceLinks" in raw_data:
        resource_links = raw_data["resourceLinks"]
        if isinstance(resource_links, list):
            for item in resource_links:
                if isinstance(item, dict):
                    url = item.get("href") or item.get("url")
                    if url:
                        title = item.get("title", "Document")
                        # Convert to absolute URL if needed
                        if url.startswith("http://") or url.startswith("https://"):
                            urls.append((url, title))

    # Check document_links
    if "document_links" in raw_data:
        doc_links = raw_data["document_links"]
        if isinstance(doc_links, list):
            for item in doc_links:
                if isinstance(item, dict):
                    url = item.get("url")
                    if url:
                        title = item.get("title", "Document")
                        if url.startswith("http://") or url.startswith("https://"):
                            urls.append((url, title))

    # Check attachments
    if "attachments" in raw_data:
        attachments = raw_data["attachments"]
        if isinstance(attachments, list):
            for item in attachments:
                if isinstance(item, dict):
                    url = item.get("url")
                    if url:
                        title = item.get("title", "Document")
                        if url.startswith("http://") or url.startswith("https://"):
                            urls.append((url, title))

    # Check documents
    if "documents" in raw_data:
        documents = raw_data["documents"]
        if isinstance(documents, list):
            for item in documents:
                if isinstance(item, dict):
                    url = item.get("url")
                    if url:
                        title = item.get("title", "Document")
                        if url.startswith("http://") or url.startswith("https://"):
                            urls.append((url, title))

    # Fallback to opp.url if it's a PDF
    if not urls and opp.url:
        if opp.url.endswith(".pdf") and (
            opp.url.startswith("http://") or opp.url.startswith("https://")
        ):
            urls.append((opp.url, "Document"))

    return urls


def download_documents(
    opportunity: Opportunity, docs_dir: Path
) -> Dict[str, Any]:
    """
    Download documents from an opportunity.

    Extracts document URLs from opportunity.raw_data, downloads them,
    and saves to docs_dir with sequential numbering (document_0.pdf, etc).

    Args:
        opportunity: Opportunity instance with raw_data
        docs_dir: Directory to save downloaded documents

    Returns:
        Dict with keys:
        - 'downloaded': List of Path objects for successfully downloaded files
        - 'auth_required': List of dicts with {title, url, reason} for 401 errors
    """
    docs_dir = Path(docs_dir)
    docs_dir.mkdir(parents=True, exist_ok=True)

    result = {"downloaded": [], "auth_required": []}

    # Extract URLs from opportunity
    urls = _extract_document_urls(opportunity)

    # Download each document
    for idx, (url, title) in enumerate(urls):
        try:
            response = requests.get(url, timeout=30)

            if response.status_code == 401:
                # Authentication required
                result["auth_required"].append(
                    {"title": title, "url": url, "reason": "auth_required"}
                )
                continue

            # Raise for other non-200 responses
            response.raise_for_status()

            # Save the document
            doc_path = docs_dir / f"document_{idx}.pdf"
            with open(doc_path, "wb") as f:
                f.write(response.content)

            result["downloaded"].append(doc_path)

        except requests.exceptions.RequestException as e:
            # Log the error but continue with other documents
            result["auth_required"].append(
                {"title": title, "url": url, "reason": f"request_error: {str(e)}"}
            )

    return result
