"""Generic resolver for common podcast platforms."""

import logging
import re
from typing import Optional
from urllib.parse import urlparse

logger = logging.getLogger("podx")


def resolve_platform_url(url: str) -> Optional[str]:
    """
    Resolve platform-specific URLs to actual episode pages.

    Many platforms (Apple Podcasts, Spotify) don't provide direct audio
    but link to the publisher's episode page.

    Args:
        url: Platform URL

    Returns:
        Resolved episode page URL or None
    """
    domain = _get_domain(url)

    # Apple Podcasts - these typically don't have direct audio
    # but may have a link to the publisher page in the episode data
    if "podcasts.apple.com" in domain:
        logger.info("Apple Podcasts URL detected - note: direct audio not available")
        return None  # Can't resolve automatically

    # Spotify - similar to Apple
    if "open.spotify.com" in domain and "/episode/" in url:
        logger.info("Spotify URL detected - note: direct audio not available")
        return None  # Can't resolve automatically

    # Common podcast hosts that DO provide direct audio
    podcast_hosts = [
        "buzzsprout.com",
        "libsyn.com",
        "transistor.fm",
        "anchor.fm",
        "simplecast.com",
        "megaphone.fm",
        "spreaker.com",
        "podbean.com",
        "soundcloud.com",
    ]

    for host in podcast_hosts:
        if host in domain:
            logger.info(f"Detected podcast host: {host}")
            return url  # These should have direct audio

    return url  # Pass through unknown URLs


def is_podcast_platform(url: str) -> bool:
    """
    Check if URL is from a known podcast platform.

    Args:
        url: URL to check

    Returns:
        True if from a known platform
    """
    domain = _get_domain(url)

    platforms = [
        "podcasts.apple.com",
        "open.spotify.com",
        "youtube.com",
        "youtu.be",
        "buzzsprout.com",
        "libsyn.com",
        "transistor.fm",
        "anchor.fm",
        "simplecast.com",
        "megaphone.fm",
        "spreaker.com",
        "podbean.com",
        "soundcloud.com",
    ]

    return any(platform in domain for platform in platforms)


def _get_domain(url: str) -> str:
    """Extract domain from URL."""
    try:
        parsed = urlparse(url)
        return parsed.netloc.lower()
    except Exception:
        return ""
