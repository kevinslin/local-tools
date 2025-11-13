"""HTTP fetching with retries and rate limiting."""

import logging
import time
from typing import Optional

import httpx
from charset_normalizer import from_bytes
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from podx.core.utils import RobotsChecker, get_user_agent

logger = logging.getLogger("podx")


class FetchError(Exception):
    """Raised when fetching fails."""
    pass


class Fetcher:
    """HTTP client with retries and rate limiting."""

    def __init__(
        self,
        user_agent: Optional[str] = None,
        timeout: int = 60,
        check_robots: bool = True,
    ):
        self.user_agent = user_agent or get_user_agent()
        self.timeout = timeout
        self.check_robots = check_robots
        self.robots_checker = RobotsChecker(self.user_agent) if check_robots else None
        self._last_request_time: dict[str, float] = {}
        self._min_delay = 1.0  # Minimum delay between requests to same domain

    def _get_domain(self, url: str) -> str:
        """Extract domain from URL."""
        from urllib.parse import urlparse
        return urlparse(url).netloc

    def _rate_limit(self, url: str):
        """Apply rate limiting per domain."""
        domain = self._get_domain(url)
        if domain in self._last_request_time:
            elapsed = time.time() - self._last_request_time[domain]
            if elapsed < self._min_delay:
                time.sleep(self._min_delay - elapsed)
        self._last_request_time[domain] = time.time()

    @retry(
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.NetworkError)),
        stop=stop_after_attempt(4),
        wait=wait_exponential(multiplier=1, min=2, max=16),
    )
    def fetch_text(self, url: str, follow_redirects: bool = True) -> str:
        """
        Fetch a URL and return text content.

        Args:
            url: URL to fetch
            follow_redirects: Whether to follow redirects

        Returns:
            Text content of the page

        Raises:
            FetchError: If fetching fails
        """
        # Check robots.txt
        if self.robots_checker and not self.robots_checker.can_fetch(url):
            raise FetchError(f"Blocked by robots.txt: {url}")

        # Rate limit
        self._rate_limit(url)

        logger.debug(f"Fetching: {url}")

        try:
            headers = {
                "User-Agent": self.user_agent,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.5",
                "Accept-Encoding": "gzip, deflate, br",
            }

            with httpx.Client(
                timeout=self.timeout,
                follow_redirects=follow_redirects,
                headers=headers,
            ) as client:
                response = client.get(url)
                response.raise_for_status()

                # Detect charset and decode
                content_bytes = response.content
                if response.encoding:
                    try:
                        return content_bytes.decode(response.encoding)
                    except (UnicodeDecodeError, LookupError):
                        pass

                # Fallback to charset detection
                detected = from_bytes(content_bytes).best()
                if detected:
                    return str(detected)

                # Last resort: UTF-8
                return content_bytes.decode("utf-8", errors="replace")

        except httpx.HTTPStatusError as e:
            raise FetchError(f"HTTP {e.response.status_code}: {url}") from e
        except httpx.TimeoutException as e:
            logger.warning(f"Timeout fetching {url}, retrying...")
            raise  # Let tenacity handle the retry
        except httpx.NetworkError as e:
            logger.warning(f"Network error fetching {url}, retrying...")
            raise  # Let tenacity handle the retry
        except Exception as e:
            raise FetchError(f"Failed to fetch {url}: {e}") from e

    def fetch_bytes(
        self,
        url: str,
        max_size: Optional[int] = None,
        follow_redirects: bool = True,
    ) -> bytes:
        """
        Fetch a URL and return raw bytes.

        Args:
            url: URL to fetch
            max_size: Maximum size in bytes (None for unlimited)
            follow_redirects: Whether to follow redirects

        Returns:
            Raw bytes content

        Raises:
            FetchError: If fetching fails
        """
        # Check robots.txt
        if self.robots_checker and not self.robots_checker.can_fetch(url):
            raise FetchError(f"Blocked by robots.txt: {url}")

        # Rate limit
        self._rate_limit(url)

        logger.debug(f"Fetching bytes: {url}")

        try:
            headers = {"User-Agent": self.user_agent}

            with httpx.Client(
                timeout=self.timeout,
                follow_redirects=follow_redirects,
                headers=headers,
            ) as client:
                with client.stream("GET", url) as response:
                    response.raise_for_status()

                    content = b""
                    for chunk in response.iter_bytes():
                        content += chunk
                        if max_size and len(content) > max_size:
                            raise FetchError(
                                f"Content exceeds max size ({max_size} bytes): {url}"
                            )

                    return content

        except httpx.HTTPStatusError as e:
            raise FetchError(f"HTTP {e.response.status_code}: {url}") from e
        except Exception as e:
            raise FetchError(f"Failed to fetch {url}: {e}") from e

    def head(self, url: str) -> dict[str, str]:
        """
        Send a HEAD request to get headers.

        Args:
            url: URL to check

        Returns:
            Response headers

        Raises:
            FetchError: If request fails
        """
        self._rate_limit(url)

        try:
            headers = {"User-Agent": self.user_agent}

            with httpx.Client(timeout=self.timeout, headers=headers) as client:
                response = client.head(url, follow_redirects=True)
                response.raise_for_status()
                return dict(response.headers)

        except Exception as e:
            raise FetchError(f"HEAD request failed for {url}: {e}") from e
