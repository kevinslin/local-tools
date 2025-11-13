"""RSS feed parsing for podcast episodes."""

import logging
from datetime import datetime
from typing import Optional

import feedparser

from podx.core.types import EpisodeMeta, MediaRef

logger = logging.getLogger("podx")


def parse_rss_feed(xml_content: str, episode_url: Optional[str] = None) -> list[dict]:
    """
    Parse RSS feed and extract episodes.

    Args:
        xml_content: RSS feed XML content
        episode_url: Optional episode URL to filter for specific episode

    Returns:
        List of episode data dictionaries
    """
    feed = feedparser.parse(xml_content)

    episodes = []
    for entry in feed.entries:
        episode_data = _parse_entry(entry)

        # If we have a specific episode URL, try to match it
        if episode_url:
            entry_link = entry.get("link", "")
            if episode_url in entry_link or entry_link in episode_url:
                return [episode_data]

        episodes.append(episode_data)

    return episodes


def find_episode_by_title(xml_content: str, title: str) -> Optional[dict]:
    """
    Find an episode in RSS feed by title.

    Args:
        xml_content: RSS feed XML content
        title: Episode title to search for

    Returns:
        Episode data dictionary or None
    """
    feed = feedparser.parse(xml_content)

    title_lower = title.lower()
    best_match = None
    best_score = 0

    for entry in feed.entries:
        entry_title = entry.get("title", "").lower()

        # Exact match
        if entry_title == title_lower:
            return _parse_entry(entry)

        # Substring match
        if title_lower in entry_title or entry_title in title_lower:
            score = len(title_lower) / max(len(entry_title), 1)
            if score > best_score:
                best_score = score
                best_match = entry

    if best_match and best_score > 0.5:
        return _parse_entry(best_match)

    return None


def _parse_entry(entry) -> dict:
    """
    Parse a feed entry into episode data.

    Args:
        entry: feedparser entry object

    Returns:
        Dictionary with episode metadata and media references
    """
    meta = EpisodeMeta()

    # Title
    meta.title = entry.get("title")

    # URL
    meta.source_url = entry.get("link")

    # Date
    if "published_parsed" in entry and entry.published_parsed:
        try:
            meta.date = datetime(*entry.published_parsed[:6])
        except Exception:
            pass

    # Duration (iTunes extension)
    duration_str = entry.get("itunes_duration")
    if duration_str:
        meta.duration_seconds = _parse_duration(duration_str)

    # Find enclosures (audio files)
    media_refs = []

    # Standard enclosures
    for enclosure in entry.get("enclosures", []):
        url = enclosure.get("href") or enclosure.get("url")
        if url:
            media_refs.append(
                MediaRef(
                    url=url,
                    mime_type=enclosure.get("type"),
                    size_bytes=_parse_int(enclosure.get("length")),
                    source="rss_enclosure",
                )
            )

    # Media content (Media RSS)
    for media in entry.get("media_content", []):
        url = media.get("url")
        if url:
            media_refs.append(
                MediaRef(
                    url=url,
                    mime_type=media.get("type"),
                    source="rss_media",
                )
            )

    # Show notes from description
    show_notes = None
    if "summary" in entry:
        show_notes = entry.summary
    elif "description" in entry:
        show_notes = entry.description

    return {
        "meta": meta,
        "media_refs": media_refs,
        "show_notes": show_notes,
    }


def _parse_duration(duration_str: str) -> Optional[int]:
    """
    Parse iTunes duration string to seconds.

    Formats: "HH:MM:SS", "MM:SS", or just seconds

    Args:
        duration_str: Duration string

    Returns:
        Duration in seconds or None
    """
    try:
        parts = duration_str.split(":")
        if len(parts) == 3:
            # HH:MM:SS
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
        elif len(parts) == 2:
            # MM:SS
            return int(parts[0]) * 60 + int(parts[1])
        else:
            # Just seconds
            return int(duration_str)
    except Exception:
        return None


def _parse_int(value) -> Optional[int]:
    """Safely parse an integer."""
    if value is None:
        return None
    try:
        return int(value)
    except (ValueError, TypeError):
        return None
