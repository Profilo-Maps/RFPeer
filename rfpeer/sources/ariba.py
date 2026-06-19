"""Ariba document downloader.

Downloads procurement documents from Ariba with error handling.
"""
import logging
from pathlib import Path
from typing import Optional
from rfpeer.sources.base import BaseClient

logger = logging.getLogger(__name__)


class AribaDownloader(BaseClient):
    """Downloader for Ariba procurement documents.

    Attributes:
        rate_limit_delay: Seconds to wait between requests (default 0.5)
    """

    def __init__(self, rate_limit_delay: float = 0.5):
        """Initialize Ariba downloader.

        Args:
            rate_limit_delay: Seconds to wait between requests (default 0.5)
        """
        super().__init__(
            base_url="https://example.com",
            rate_limit_delay=rate_limit_delay,
        )

    def download(self, url: str, save_path: Optional[str] = None) -> bool:
        """Download a document from Ariba.

        Downloads bytes from the given URL using get_bytes().
        If save_path is provided, saves the content to that path.
        Returns True on success, False on failure (401, 404, exception).
        Logs download progress.

        Args:
            url: URL to download from
            save_path: Optional path to save the file (if None, returns data without saving)

        Returns:
            True on success, False on failure
        """
        logger.debug(f"Starting download from {url}")

        content = self.get_bytes(url)

        if content is None:
            logger.warning(f"Failed to download from {url}")
            return False

        if save_path:
            try:
                path = Path(save_path)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
                logger.info(f"Successfully saved document to {save_path}")
            except Exception as e:
                logger.error(f"Failed to save document to {save_path}: {e}")
                return False

        return True
