"""Core data types for podx."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class EpisodeMeta:
    """Metadata about an episode."""

    title: Optional[str] = None
    source_url: Optional[str] = None
    audio_url: Optional[str] = None
    date: Optional[datetime] = None
    duration_seconds: Optional[int] = None


@dataclass
class TextBlob:
    """A blob of extracted text with source information."""

    content: str
    source: str  # 'page', 'linked_page', 'rss', etc.
    confidence: float = 1.0  # How confident we are in the extraction


@dataclass
class MediaRef:
    """Reference to a media file (audio/video)."""

    url: str
    mime_type: Optional[str] = None
    size_bytes: Optional[int] = None
    duration_seconds: Optional[int] = None
    source: str = "unknown"  # Where we found this (page, rss, platform API, etc.)


@dataclass
class Episode:
    """Complete episode data with all extracted information."""

    meta: EpisodeMeta
    show_notes: Optional[TextBlob] = None
    transcript: Optional[TextBlob] = None
    media_refs: list[MediaRef] = field(default_factory=list)

    def has_transcript(self) -> bool:
        """Check if we have a transcript."""
        return self.transcript is not None and bool(self.transcript.content)

    def has_show_notes(self) -> bool:
        """Check if we have show notes."""
        return self.show_notes is not None and bool(self.show_notes.content)

    def best_audio_ref(self) -> Optional[MediaRef]:
        """Get the best audio reference (prefer direct links)."""
        if not self.media_refs:
            return None

        # Prefer direct audio links over video
        audio_refs = [r for r in self.media_refs
                     if r.mime_type and 'audio' in r.mime_type.lower()]
        if audio_refs:
            return audio_refs[0]

        return self.media_refs[0]


@dataclass
class ExtractionResult:
    """Result of attempting to extract data from a source."""

    success: bool
    data: Optional[any] = None
    error: Optional[str] = None
    source: str = "unknown"


class NoAudioFoundError(Exception):
    """Raised when no audio source can be found for an episode."""
    pass


class TranscriptionError(Exception):
    """Raised when transcription fails."""
    pass


class ExtractionError(Exception):
    """Raised when extraction fails."""
    pass
