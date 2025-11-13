"""HTML extraction for transcripts, show notes, and metadata."""

import json
import logging
import re
from typing import Optional
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
from readability import Document
import trafilatura

from podx.core.types import EpisodeMeta, MediaRef, TextBlob

logger = logging.getLogger("podx")


def extract_meta(html: str, url: str) -> EpisodeMeta:
    """
    Extract episode metadata from HTML.

    Args:
        html: HTML content
        url: Source URL

    Returns:
        EpisodeMeta object with extracted metadata
    """
    soup = BeautifulSoup(html, "lxml")
    meta = EpisodeMeta(source_url=url)

    # Try title from meta tags first
    title_tag = (
        soup.find("meta", property="og:title")
        or soup.find("meta", attrs={"name": "twitter:title"})
        or soup.find("title")
    )
    if title_tag:
        meta.title = title_tag.get("content") if title_tag.name == "meta" else title_tag.text

    # Try JSON-LD for structured data
    try:
        for script in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(script.string)
                if isinstance(data, dict):
                    if data.get("@type") in ("PodcastEpisode", "AudioObject"):
                        meta.title = meta.title or data.get("name")
                        if "datePublished" in data:
                            from datetime import datetime
                            try:
                                meta.date = datetime.fromisoformat(
                                    data["datePublished"].replace("Z", "+00:00")
                                )
                            except Exception:
                                pass
            except json.JSONDecodeError:
                pass
    except Exception as e:
        logger.debug(f"Error parsing JSON-LD: {e}")

    return meta


def extract_transcript(html: str, url: str) -> Optional[TextBlob]:
    """
    Extract transcript from HTML if present.

    Args:
        html: HTML content
        url: Source URL

    Returns:
        TextBlob with transcript or None
    """
    soup = BeautifulSoup(html, "lxml")

    # Strategy 1: Look for explicit transcript containers
    transcript_patterns = [
        # ID/class attributes
        {"id": re.compile(r"transcript", re.I)},
        {"class": re.compile(r"transcript", re.I)},
        {"data-qa": re.compile(r"transcript", re.I)},
        # Itemprop
        {"itemprop": "transcript"},
        {"itemprop": "articleBody"},
    ]

    for pattern in transcript_patterns:
        candidates = soup.find_all(attrs=pattern)
        for candidate in candidates:
            text = _extract_clean_text(candidate)
            if text and len(text) > 500:  # Substantial content
                logger.info(f"Found transcript via {pattern}")
                return TextBlob(content=text, source="page", confidence=0.9)

    # Strategy 2: Look for headings with "transcript" text
    for heading in soup.find_all(["h1", "h2", "h3", "h4"]):
        if re.search(r"\btranscript\b", heading.get_text(), re.I):
            # Get the next sibling or parent's next sibling
            container = heading.find_next_sibling()
            if not container:
                container = heading.parent.find_next_sibling()

            if container:
                text = _extract_clean_text(container)
                if text and len(text) > 500:
                    logger.info("Found transcript after heading")
                    return TextBlob(content=text, source="page", confidence=0.8)

    # Strategy 3: Try trafilatura (general content extraction)
    try:
        extracted = trafilatura.extract(html, include_comments=False)
        if extracted and len(extracted) > 1000:
            # Only consider this if it's substantial
            logger.info("Extracted content via trafilatura")
            return TextBlob(content=extracted, source="page", confidence=0.5)
    except Exception as e:
        logger.debug(f"Trafilatura extraction failed: {e}")

    return None


def extract_show_notes(html: str) -> Optional[TextBlob]:
    """
    Extract show notes from HTML.

    Args:
        html: HTML content

    Returns:
        TextBlob with show notes or None
    """
    soup = BeautifulSoup(html, "lxml")

    # Look for headings with show notes keywords
    patterns = [
        r"show\s*notes",
        r"episode\s*notes",
        r"resources",
        r"links",
        r"mentioned\s+in\s+this\s+episode",
    ]

    for heading in soup.find_all(["h1", "h2", "h3", "h4", "h5"]):
        heading_text = heading.get_text()
        for pattern in patterns:
            if re.search(pattern, heading_text, re.I):
                # Found a show notes heading, extract content after it
                content_parts = []

                # Get following siblings until next heading
                current = heading.find_next_sibling()
                while current and current.name not in ["h1", "h2", "h3", "h4", "h5"]:
                    if current.name in ["ul", "ol"]:
                        # Preserve list structure
                        for li in current.find_all("li", recursive=False):
                            text = li.get_text(strip=True)
                            content_parts.append(f"- {text}")
                    elif current.name == "p":
                        text = current.get_text(strip=True)
                        if text:
                            content_parts.append(text)

                    current = current.find_next_sibling()

                if content_parts:
                    logger.info(f"Found show notes via heading: {heading_text}")
                    return TextBlob(
                        content="\n".join(content_parts),
                        source="page",
                        confidence=0.9,
                    )

    return None


def find_transcript_links(html: str, base_url: str) -> list[str]:
    """
    Find links to separate transcript pages.

    Args:
        html: HTML content
        base_url: Base URL for resolving relative links

    Returns:
        List of transcript page URLs
    """
    soup = BeautifulSoup(html, "lxml")
    links = []

    # Look for links with transcript-related text or URLs
    for link in soup.find_all("a", href=True):
        link_text = link.get_text().strip()
        link_url = link["href"]

        # Check text
        if re.search(r"\btranscript\b", link_text, re.I):
            full_url = urljoin(base_url, link_url)
            links.append(full_url)
            continue

        # Check URL
        if re.search(r"/transcript|[-_]transcript", link_url, re.I):
            full_url = urljoin(base_url, link_url)
            links.append(full_url)

    return links


def find_audio_urls(html: str, base_url: str) -> list[MediaRef]:
    """
    Find audio URLs in HTML.

    Args:
        html: HTML content
        base_url: Base URL for resolving relative links

    Returns:
        List of MediaRef objects
    """
    soup = BeautifulSoup(html, "lxml")
    media_refs = []

    # Strategy 1: <audio> tags
    for audio in soup.find_all("audio"):
        src = audio.get("src")
        if src:
            media_refs.append(
                MediaRef(
                    url=urljoin(base_url, src),
                    mime_type="audio/mpeg",
                    source="audio_tag",
                )
            )

        # Check <source> children
        for source in audio.find_all("source"):
            src = source.get("src")
            if src:
                media_refs.append(
                    MediaRef(
                        url=urljoin(base_url, src),
                        mime_type=source.get("type", "audio/mpeg"),
                        source="audio_tag",
                    )
                )

    # Strategy 2: Direct links to audio files
    audio_extensions = {".mp3", ".m4a", ".ogg", ".wav", ".aac"}
    for link in soup.find_all("a", href=True):
        href = link["href"]
        parsed = urlparse(href)
        path = parsed.path.lower()

        if any(path.endswith(ext) for ext in audio_extensions):
            full_url = urljoin(base_url, href)
            media_refs.append(
                MediaRef(
                    url=full_url,
                    mime_type=_guess_mime_from_ext(path),
                    source="direct_link",
                )
            )

    # Strategy 3: Meta tags (og:audio, twitter:player:stream)
    for meta in soup.find_all("meta"):
        prop = meta.get("property") or meta.get("name")
        if prop in ("og:audio", "og:audio:url", "twitter:player:stream"):
            content = meta.get("content")
            if content:
                media_refs.append(
                    MediaRef(
                        url=urljoin(base_url, content),
                        mime_type="audio/mpeg",
                        source="meta_tag",
                    )
                )

    return media_refs


def find_rss_links(html: str, base_url: str) -> list[str]:
    """
    Find RSS feed links in HTML.

    Args:
        html: HTML content
        base_url: Base URL for resolving relative links

    Returns:
        List of RSS feed URLs
    """
    soup = BeautifulSoup(html, "lxml")
    feeds = []

    # Look for RSS link tags
    for link in soup.find_all("link", type=re.compile(r"rss|atom|feed", re.I)):
        href = link.get("href")
        if href:
            feeds.append(urljoin(base_url, href))

    # Look for common RSS patterns
    for link in soup.find_all("a", href=True):
        href = link["href"]
        if re.search(r"/(rss|feed|podcast\.xml)", href, re.I):
            feeds.append(urljoin(base_url, href))

    return feeds


def _extract_clean_text(element) -> str:
    """Extract and clean text from an element."""
    # Remove script and style elements
    for script in element.find_all(["script", "style", "nav", "header", "footer"]):
        script.decompose()

    # Get text
    text = element.get_text(separator="\n", strip=True)

    # Clean up whitespace
    lines = [line.strip() for line in text.split("\n")]
    lines = [line for line in lines if line]
    text = "\n".join(lines)

    return text


def _guess_mime_from_ext(path: str) -> str:
    """Guess MIME type from file extension."""
    ext_map = {
        ".mp3": "audio/mpeg",
        ".m4a": "audio/mp4",
        ".ogg": "audio/ogg",
        ".wav": "audio/wav",
        ".aac": "audio/aac",
        ".flac": "audio/flac",
    }

    for ext, mime in ext_map.items():
        if path.endswith(ext):
            return mime

    return "audio/mpeg"  # Default
