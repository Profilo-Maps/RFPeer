import responses
from rfpeer.sources.ariba import AribaDownloader


@responses.activate
def test_ariba_download_success(tmp_path):
    """Test successful PDF download from Ariba."""
    pdf_content = b"PDF file content here"
    responses.add(
        responses.GET,
        "https://example.com/ariba/document.pdf",
        body=pdf_content,
        status=200,
    )

    downloader = AribaDownloader(rate_limit_delay=0)
    save_path = tmp_path / "document.pdf"

    result = downloader.download("https://example.com/ariba/document.pdf", str(save_path))

    assert result is True
    assert save_path.exists()
    assert save_path.read_bytes() == pdf_content


@responses.activate
def test_ariba_download_auth_required():
    """Test that download returns False on 401 auth error."""
    responses.add(
        responses.GET,
        "https://example.com/ariba/document.pdf",
        json={"error": "Unauthorized"},
        status=401,
    )

    downloader = AribaDownloader(rate_limit_delay=0)
    result = downloader.download("https://example.com/ariba/document.pdf", "/tmp/document.pdf")

    assert result is False
