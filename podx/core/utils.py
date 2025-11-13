"""Core utilities for podx."""

import hashlib
import logging
import os
import time
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import tldextract

# Configure logging
logger = logging.getLogger("podx")


def setup_logging(verbose: bool = False):
    """Set up logging configuration."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    )


def hash_url(url: str) -> str:
    """Generate a hash from a URL for caching."""
    return hashlib.sha256(url.encode()).hexdigest()[:16]


def hash_file(file_path: Path) -> str:
    """Generate a hash from a file's contents."""
    hasher = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(4096), b""):
            hasher.update(chunk)
    return hasher.hexdigest()[:16]


def ensure_dir(path: Path) -> Path:
    """Ensure a directory exists."""
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_cache_dir(tempdir: str = ".podx") -> Path:
    """Get the cache directory."""
    cache_dir = Path(tempdir) / "cache"
    return ensure_dir(cache_dir)


def get_download_dir(tempdir: str = ".podx") -> Path:
    """Get the download directory."""
    download_dir = Path(tempdir) / "downloads"
    return ensure_dir(download_dir)


def is_url(string: str) -> bool:
    """Check if a string is a URL."""
    try:
        result = urlparse(string)
        return all([result.scheme, result.netloc])
    except Exception:
        return False


def is_audio_file(path: str) -> bool:
    """Check if a file path points to an audio file."""
    audio_extensions = {".mp3", ".m4a", ".wav", ".ogg", ".flac", ".aac", ".wma"}
    return Path(path).suffix.lower() in audio_extensions


def is_video_file(path: str) -> bool:
    """Check if a file path points to a video file."""
    video_extensions = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".flv"}
    return Path(path).suffix.lower() in video_extensions


def get_domain(url: str) -> str:
    """Extract the domain from a URL."""
    extracted = tldextract.extract(url)
    return f"{extracted.domain}.{extracted.suffix}"


def get_user_agent() -> str:
    """Get the default user agent string."""
    return "podx/0.1.0 (+https://github.com/yourusername/podx)"


class RobotsChecker:
    """Check robots.txt for crawl permission."""

    def __init__(self, user_agent: str):
        self.user_agent = user_agent
        self._parsers: dict[str, RobotFileParser] = {}

    def can_fetch(self, url: str) -> bool:
        """Check if we can fetch a URL according to robots.txt."""
        try:
            parsed = urlparse(url)
            base_url = f"{parsed.scheme}://{parsed.netloc}"

            if base_url not in self._parsers:
                parser = RobotFileParser()
                parser.set_url(f"{base_url}/robots.txt")
                try:
                    parser.read()
                    self._parsers[base_url] = parser
                except Exception:
                    # If we can't read robots.txt, allow the fetch
                    return True

            return self._parsers[base_url].can_fetch(self.user_agent, url)
        except Exception:
            # On error, be conservative and allow
            return True


class Timer:
    """Simple timer for logging."""

    def __init__(self, name: str):
        self.name = name
        self.start_time: Optional[float] = None

    def __enter__(self):
        self.start_time = time.time()
        logger.debug(f"Starting: {self.name}")
        return self

    def __exit__(self, *args):
        elapsed = time.time() - self.start_time
        logger.info(f"Completed: {self.name} ({elapsed:.2f}s)")


def format_bytes(size_bytes: int) -> str:
    """Format bytes as human-readable string."""
    for unit in ["B", "KB", "MB", "GB"]:
        if size_bytes < 1024:
            return f"{size_bytes:.1f}{unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f}TB"


def parse_size_limit(limit_str: str) -> int:
    """Parse a size limit string like '250MB' to bytes."""
    limit_str = limit_str.upper().strip()

    multipliers = {
        "B": 1,
        "KB": 1024,
        "MB": 1024 ** 2,
        "GB": 1024 ** 3,
    }

    for unit, multiplier in multipliers.items():
        if limit_str.endswith(unit):
            try:
                value = float(limit_str[:-len(unit)])
                return int(value * multiplier)
            except ValueError:
                pass

    # Try parsing as plain number (bytes)
    try:
        return int(limit_str)
    except ValueError:
        raise ValueError(f"Invalid size limit: {limit_str}")
