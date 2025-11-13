"""Media file downloading with size/timeout limits."""

import logging
from pathlib import Path
from typing import Optional

import httpx
from rich.progress import (
    BarColumn,
    DownloadColumn,
    Progress,
    TextColumn,
    TimeRemainingColumn,
    TransferSpeedColumn,
)

from podx.core.utils import format_bytes, get_user_agent

logger = logging.getLogger("podx")


class DownloadError(Exception):
    """Raised when download fails."""
    pass


def download_media(
    url: str,
    output_path: Path,
    max_size: Optional[int] = None,
    timeout: int = 600,
    show_progress: bool = True,
) -> Path:
    """
    Download media file from URL.

    Args:
        url: URL to download from
        output_path: Path to save the file
        max_size: Maximum file size in bytes (None for unlimited)
        timeout: Timeout in seconds
        show_progress: Whether to show progress bar

    Returns:
        Path to downloaded file

    Raises:
        DownloadError: If download fails
    """
    logger.info(f"Downloading: {url}")

    headers = {"User-Agent": get_user_agent()}

    try:
        with httpx.Client(timeout=timeout, headers=headers, follow_redirects=True) as client:
            with client.stream("GET", url) as response:
                response.raise_for_status()

                # Check content length
                content_length = response.headers.get("content-length")
                total_size = int(content_length) if content_length else None

                if max_size and total_size and total_size > max_size:
                    raise DownloadError(
                        f"File size ({format_bytes(total_size)}) exceeds "
                        f"limit ({format_bytes(max_size)})"
                    )

                # Download with progress bar
                output_path.parent.mkdir(parents=True, exist_ok=True)

                if show_progress and total_size:
                    with Progress(
                        TextColumn("[bold blue]{task.description}"),
                        BarColumn(),
                        DownloadColumn(),
                        TransferSpeedColumn(),
                        TimeRemainingColumn(),
                    ) as progress:
                        task = progress.add_task("Downloading", total=total_size)

                        with open(output_path, "wb") as f:
                            downloaded = 0
                            for chunk in response.iter_bytes(chunk_size=8192):
                                f.write(chunk)
                                downloaded += len(chunk)

                                if max_size and downloaded > max_size:
                                    raise DownloadError(
                                        f"Download exceeded size limit ({format_bytes(max_size)})"
                                    )

                                progress.update(task, advance=len(chunk))
                else:
                    # No progress bar
                    with open(output_path, "wb") as f:
                        downloaded = 0
                        for chunk in response.iter_bytes(chunk_size=8192):
                            f.write(chunk)
                            downloaded += len(chunk)

                            if max_size and downloaded > max_size:
                                raise DownloadError(
                                    f"Download exceeded size limit ({format_bytes(max_size)})"
                                )

        file_size = output_path.stat().st_size
        logger.info(f"Downloaded {format_bytes(file_size)} to {output_path}")
        return output_path

    except httpx.HTTPStatusError as e:
        raise DownloadError(f"HTTP {e.response.status_code}: {url}") from e
    except httpx.TimeoutException as e:
        raise DownloadError(f"Download timed out: {url}") from e
    except Exception as e:
        raise DownloadError(f"Download failed: {e}") from e


def get_remote_file_size(url: str, timeout: int = 30) -> Optional[int]:
    """
    Get the size of a remote file without downloading it.

    Args:
        url: URL to check
        timeout: Timeout in seconds

    Returns:
        File size in bytes or None
    """
    try:
        headers = {"User-Agent": get_user_agent()}
        with httpx.Client(timeout=timeout, headers=headers) as client:
            response = client.head(url, follow_redirects=True)
            content_length = response.headers.get("content-length")
            return int(content_length) if content_length else None
    except Exception as e:
        logger.debug(f"Failed to get file size: {e}")
        return None
