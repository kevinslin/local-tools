"""YouTube video resolver using yt-dlp."""

import logging
import re
from typing import Optional

import yt_dlp

from podx.core.types import MediaRef, TextBlob

logger = logging.getLogger("podx")


def is_youtube_url(url: str) -> bool:
    """Check if URL is a YouTube video."""
    patterns = [
        r"youtube\.com/watch\?v=",
        r"youtu\.be/",
        r"youtube\.com/embed/",
        r"youtube\.com/v/",
    ]
    return any(re.search(pattern, url, re.I) for pattern in patterns)


def extract_captions(url: str) -> Optional[TextBlob]:
    """
    Extract captions/subtitles from YouTube video.

    Args:
        url: YouTube video URL

    Returns:
        TextBlob with captions or None
    """
    logger.info("Attempting to extract YouTube captions...")

    ydl_opts = {
        "writesubtitles": True,
        "writeautomaticsub": True,
        "subtitleslangs": ["en"],
        "skip_download": True,
        "quiet": True,
        "no_warnings": True,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)

            # Try manual subtitles first
            subtitles = info.get("subtitles", {})
            if "en" in subtitles:
                caption_text = _fetch_subtitle_text(subtitles["en"])
                if caption_text:
                    logger.info("Extracted manual captions from YouTube")
                    return TextBlob(
                        content=caption_text,
                        source="youtube_captions",
                        confidence=0.95,
                    )

            # Try automatic subtitles
            auto_subs = info.get("automatic_captions", {})
            if "en" in auto_subs:
                caption_text = _fetch_subtitle_text(auto_subs["en"])
                if caption_text:
                    logger.info("Extracted auto-generated captions from YouTube")
                    return TextBlob(
                        content=caption_text,
                        source="youtube_auto_captions",
                        confidence=0.8,
                    )

    except Exception as e:
        logger.warning(f"Failed to extract YouTube captions: {e}")

    return None


def extract_audio_url(url: str) -> Optional[MediaRef]:
    """
    Extract best audio stream URL from YouTube video.

    Args:
        url: YouTube video URL

    Returns:
        MediaRef with audio URL or None
    """
    logger.info("Extracting YouTube audio URL...")

    ydl_opts = {
        "format": "bestaudio/best",
        "quiet": True,
        "no_warnings": True,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)

            # Get the best audio format
            formats = info.get("formats", [])
            audio_format = None

            # Prefer audio-only formats
            for fmt in formats:
                if fmt.get("acodec") != "none" and fmt.get("vcodec") == "none":
                    audio_format = fmt
                    break

            # Fallback to any format with audio
            if not audio_format:
                for fmt in formats:
                    if fmt.get("acodec") != "none":
                        audio_format = fmt
                        break

            if audio_format:
                return MediaRef(
                    url=audio_format["url"],
                    mime_type="audio/mp4",
                    size_bytes=audio_format.get("filesize"),
                    duration_seconds=info.get("duration"),
                    source="youtube_audio",
                )

    except Exception as e:
        logger.error(f"Failed to extract YouTube audio URL: {e}")

    return None


def _fetch_subtitle_text(subtitle_formats: list) -> Optional[str]:
    """
    Fetch and parse subtitle text from subtitle format list.

    Args:
        subtitle_formats: List of subtitle format dicts

    Returns:
        Cleaned subtitle text or None
    """
    # Prefer VTT or SRT formats
    preferred_exts = ["vtt", "srv3", "json3"]

    for ext in preferred_exts:
        for fmt in subtitle_formats:
            if fmt.get("ext") == ext:
                url = fmt.get("url")
                if url:
                    try:
                        import httpx
                        response = httpx.get(url, timeout=30)
                        response.raise_for_status()
                        return _clean_subtitle_text(response.text, ext)
                    except Exception as e:
                        logger.debug(f"Failed to fetch subtitle: {e}")

    return None


def _clean_subtitle_text(subtitle_content: str, format_ext: str) -> str:
    """
    Clean subtitle content to plain text.

    Args:
        subtitle_content: Raw subtitle file content
        format_ext: Format extension (vtt, srv3, etc.)

    Returns:
        Cleaned text
    """
    lines = []

    if format_ext in ("vtt", "srv3"):
        # WebVTT format
        for line in subtitle_content.split("\n"):
            line = line.strip()

            # Skip metadata, timestamps, and empty lines
            if not line or line.startswith("WEBVTT") or "-->" in line:
                continue

            # Skip cue identifiers (usually just numbers)
            if line.isdigit():
                continue

            # Remove HTML tags
            line = re.sub(r"<[^>]+>", "", line)

            if line:
                lines.append(line)

    elif format_ext == "json3":
        # JSON format (YouTube specific)
        try:
            import json
            data = json.loads(subtitle_content)
            events = data.get("events", [])
            for event in events:
                segs = event.get("segs", [])
                for seg in segs:
                    text = seg.get("utf8", "").strip()
                    if text:
                        lines.append(text)
        except Exception:
            pass

    # Join and clean up
    text = " ".join(lines)
    text = re.sub(r"\s+", " ", text)
    return text.strip()
