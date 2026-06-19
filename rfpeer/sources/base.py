import time
from typing import Any, Dict, Optional
import requests


class BaseClient:
    """Shared HTTP client base for all source scrapers.

    Handles:
    - GET and POST requests with JSON support
    - Retry logic with exponential backoff for 500+ errors
    - Rate limiting with configurable delay
    - Request exceptions with automatic retry
    - Download of raw bytes (for PDFs)

    Attributes:
        base_url: Base URL for all requests
        rate_limit_delay: Seconds to wait between requests (default 0.5)
        timeout: Request timeout in seconds (default 30)
        max_retries: Maximum number of retry attempts (default 3)
        retry_backoff: Multiplier for exponential backoff (default 1.0)
        headers: Default headers to include in all requests
    """

    def __init__(
        self,
        base_url: str,
        rate_limit_delay: float = 0.5,
        timeout: int = 30,
        max_retries: int = 3,
        retry_backoff: float = 1.0,
        headers: Optional[Dict[str, str]] = None,
    ):
        """Initialize the HTTP client.

        Args:
            base_url: Base URL for all requests
            rate_limit_delay: Seconds to wait between requests (default 0.5)
            timeout: Request timeout in seconds (default 30)
            max_retries: Maximum number of retry attempts (default 3)
            retry_backoff: Multiplier for exponential backoff (default 1.0)
            headers: Optional custom headers to include in all requests
        """
        self.base_url = base_url.rstrip("/")
        self.rate_limit_delay = rate_limit_delay
        self.timeout = timeout
        self.max_retries = max_retries
        self.retry_backoff = retry_backoff
        self.headers = headers or {}
        self._last_request_time = 0

    def _wait_for_rate_limit(self) -> None:
        """Sleep if needed to respect rate limit.

        Ensures at least rate_limit_delay seconds have passed since the last request.
        """
        if self.rate_limit_delay <= 0:
            return

        elapsed = time.time() - self._last_request_time
        if elapsed < self.rate_limit_delay:
            time.sleep(self.rate_limit_delay - elapsed)

    def _build_url(self, path: str) -> str:
        """Build full URL from base URL and path.

        Args:
            path: Path to append to base URL (should start with /)

        Returns:
            Full URL
        """
        if path.startswith("http://") or path.startswith("https://"):
            return path
        if not path:
            return self.base_url
        if not path.startswith("/"):
            path = "/" + path
        return self.base_url + path

    def _should_retry(self, status_code: int) -> bool:
        """Determine if a request should be retried based on status code.

        Retries on 500+ errors. Does NOT retry on 401/403 (auth errors).

        Args:
            status_code: HTTP status code

        Returns:
            True if should retry, False otherwise
        """
        # Don't retry on auth errors
        if status_code in (401, 403):
            return False
        # Retry on server errors (500+)
        return status_code >= 500

    def _exponential_backoff(self, attempt: int) -> float:
        """Calculate exponential backoff time.

        Formula: retry_backoff * (2 ^ attempt)

        Args:
            attempt: Zero-indexed attempt number (0, 1, 2, ...)

        Returns:
            Seconds to wait
        """
        return self.retry_backoff * (2 ** attempt)

    def get_json(
        self,
        path: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        """Make GET request and return JSON response.

        Implements retry logic with exponential backoff for 500+ errors.
        Returns None on 401/403 auth errors or after max retries exhausted.

        Args:
            path: URL path (can be relative to base_url or absolute)
            params: Optional query parameters

        Returns:
            Parsed JSON response or None on failure
        """
        url = self._build_url(path)

        for attempt in range(self.max_retries + 1):
            self._wait_for_rate_limit()

            try:
                response = requests.get(
                    url,
                    params=params,
                    headers=self.headers,
                    timeout=self.timeout,
                )
                self._last_request_time = time.time()

                # Don't retry on auth errors
                if response.status_code in (401, 403):
                    return None

                # Success
                if response.status_code < 500:
                    return response.json()

                # Server error - retry if we have attempts left
                if attempt < self.max_retries:
                    backoff = self._exponential_backoff(attempt)
                    time.sleep(backoff)
                    continue

                # Out of retries
                return None

            except requests.RequestException:
                # Connection/timeout error - retry if we have attempts left
                if attempt < self.max_retries:
                    backoff = self._exponential_backoff(attempt)
                    time.sleep(backoff)
                    continue

                # Out of retries
                return None

        return None

    def post_json(
        self,
        path: str,
        json_body: Optional[Dict[str, Any]] = None,
        params: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        """Make POST request with JSON body and return JSON response.

        Implements retry logic with exponential backoff for 500+ errors.
        Returns None on 401/403 auth errors or after max retries exhausted.

        Args:
            path: URL path (can be relative to base_url or absolute)
            json_body: Optional JSON body to send
            params: Optional query parameters

        Returns:
            Parsed JSON response or None on failure
        """
        url = self._build_url(path)

        for attempt in range(self.max_retries + 1):
            self._wait_for_rate_limit()

            try:
                response = requests.post(
                    url,
                    json=json_body,
                    params=params,
                    headers=self.headers,
                    timeout=self.timeout,
                )
                self._last_request_time = time.time()

                # Don't retry on auth errors
                if response.status_code in (401, 403):
                    return None

                # Success
                if response.status_code < 500:
                    return response.json()

                # Server error - retry if we have attempts left
                if attempt < self.max_retries:
                    backoff = self._exponential_backoff(attempt)
                    time.sleep(backoff)
                    continue

                # Out of retries
                return None

            except requests.RequestException:
                # Connection/timeout error - retry if we have attempts left
                if attempt < self.max_retries:
                    backoff = self._exponential_backoff(attempt)
                    time.sleep(backoff)
                    continue

                # Out of retries
                return None

        return None

    def get_bytes(self, url: str) -> Optional[bytes]:
        """Download raw bytes from absolute URL.

        Useful for downloading PDFs and other binary files.
        Does not use rate limiting (for direct file downloads).

        Args:
            url: Absolute URL to download from

        Returns:
            Raw bytes or None on failure
        """
        for attempt in range(self.max_retries + 1):
            try:
                response = requests.get(
                    url,
                    headers=self.headers,
                    timeout=self.timeout,
                )

                # Don't retry on auth errors
                if response.status_code in (401, 403):
                    return None

                # Success
                if response.status_code < 500:
                    return response.content

                # Server error - retry if we have attempts left
                if attempt < self.max_retries:
                    backoff = self._exponential_backoff(attempt)
                    time.sleep(backoff)
                    continue

                # Out of retries
                return None

            except requests.RequestException:
                # Connection/timeout error - retry if we have attempts left
                if attempt < self.max_retries:
                    backoff = self._exponential_backoff(attempt)
                    time.sleep(backoff)
                    continue

                # Out of retries
                return None

        return None
