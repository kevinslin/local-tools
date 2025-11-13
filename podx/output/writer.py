"""Output file writer for episode data."""

import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from podx.core.types import Episode

logger = logging.getLogger("podx")


def write_output(episode: Episode, output_path: Path):
    """
    Write episode data to output file.

    Format:
        Title: <title>
        Source URL: <url>
        Downloaded Audio: <audio_url>
        Date: <date>

        === SHOW NOTES ===
        <show notes>

        === TRANSCRIPT ===
        <transcript>

    Args:
        episode: Episode data
        output_path: Path to output file
    """
    logger.info(f"Writing output to: {output_path}")

    lines = []

    # Header with metadata
    if episode.meta.title:
        lines.append(f"Title: {episode.meta.title}")

    if episode.meta.source_url:
        lines.append(f"Source URL: {episode.meta.source_url}")

    if episode.meta.audio_url:
        lines.append(f"Downloaded Audio: {episode.meta.audio_url}")

    if episode.meta.date:
        lines.append(f"Date: {_format_date(episode.meta.date)}")

    if episode.meta.duration_seconds:
        lines.append(f"Duration: {_format_duration(episode.meta.duration_seconds)}")

    lines.append("")  # Blank line after header

    # Show notes section
    if episode.has_show_notes():
        lines.append("=== SHOW NOTES ===")
        lines.append("")
        lines.append(episode.show_notes.content)
        lines.append("")

    # Transcript section
    if episode.has_transcript():
        lines.append("=== TRANSCRIPT ===")
        lines.append("")
        lines.append(episode.transcript.content)
    else:
        lines.append("=== TRANSCRIPT ===")
        lines.append("")
        lines.append("(No transcript available)")

    # Write to file
    output_path.parent.mkdir(parents=True, exist_ok=True)
    content = "\n".join(lines)

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(content)

    logger.info(f"Wrote {len(content)} characters to {output_path}")


def _format_date(dt: datetime) -> str:
    """Format datetime for output."""
    return dt.strftime("%Y-%m-%d %H:%M:%S %Z").strip()


def _format_duration(seconds: int) -> str:
    """Format duration in seconds to HH:MM:SS."""
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60

    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    else:
        return f"{minutes}:{secs:02d}"
