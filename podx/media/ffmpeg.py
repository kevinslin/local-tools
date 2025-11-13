"""FFmpeg-based media processing and normalization."""

import logging
import subprocess
from pathlib import Path
from typing import Optional

logger = logging.getLogger("podx")


class FFmpegError(Exception):
    """Raised when FFmpeg operation fails."""
    pass


def check_ffmpeg() -> bool:
    """
    Check if ffmpeg is available.

    Returns:
        True if ffmpeg is available
    """
    try:
        subprocess.run(
            ["ffmpeg", "-version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
        )
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False


def get_media_info(file_path: Path) -> dict:
    """
    Get media file information using ffprobe.

    Args:
        file_path: Path to media file

    Returns:
        Dictionary with duration_seconds, format, codec, etc.
    """
    if not file_path.exists():
        raise FFmpegError(f"File not found: {file_path}")

    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v", "quiet",
                "-print_format", "json",
                "-show_format",
                "-show_streams",
                str(file_path),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
            text=True,
        )

        import json
        data = json.loads(result.stdout)

        info = {}

        # Get duration
        if "format" in data and "duration" in data["format"]:
            info["duration_seconds"] = float(data["format"]["duration"])

        # Get format
        if "format" in data and "format_name" in data["format"]:
            info["format"] = data["format"]["format_name"]

        # Get audio codec
        for stream in data.get("streams", []):
            if stream.get("codec_type") == "audio":
                info["audio_codec"] = stream.get("codec_name")
                info["sample_rate"] = int(stream.get("sample_rate", 0))
                info["channels"] = int(stream.get("channels", 0))
                break

        return info

    except subprocess.CalledProcessError as e:
        raise FFmpegError(f"ffprobe failed: {e.stderr}") from e
    except Exception as e:
        raise FFmpegError(f"Failed to get media info: {e}") from e


def normalize_audio(
    input_path: Path,
    output_path: Path,
    sample_rate: int = 16000,
    channels: int = 1,
    format: str = "wav",
) -> Path:
    """
    Normalize audio file for transcription.

    Args:
        input_path: Path to input audio/video file
        output_path: Path to output audio file
        sample_rate: Target sample rate (Hz)
        channels: Target number of channels (1 = mono)
        format: Output format (wav, mp3, etc.)

    Returns:
        Path to normalized file

    Raises:
        FFmpegError: If normalization fails
    """
    if not input_path.exists():
        raise FFmpegError(f"Input file not found: {input_path}")

    logger.info(f"Normalizing audio: {input_path.name}")

    output_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        # Build ffmpeg command
        cmd = [
            "ffmpeg",
            "-i", str(input_path),
            "-vn",  # No video
            "-ac", str(channels),  # Audio channels
            "-ar", str(sample_rate),  # Audio sample rate
            "-y",  # Overwrite output
        ]

        # Add format-specific options
        if format == "wav":
            cmd.extend(["-acodec", "pcm_s16le"])  # 16-bit PCM

        cmd.append(str(output_path))

        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
        )

        logger.info(f"Normalized audio saved to: {output_path}")
        return output_path

    except subprocess.CalledProcessError as e:
        error_msg = e.stderr.decode("utf-8", errors="replace") if e.stderr else str(e)
        raise FFmpegError(f"FFmpeg normalization failed: {error_msg}") from e


def split_audio(
    input_path: Path,
    output_dir: Path,
    chunk_duration: int = 1800,  # 30 minutes
    overlap: int = 5,  # 5 seconds
) -> list[Path]:
    """
    Split audio file into chunks for transcription.

    Args:
        input_path: Path to input audio file
        output_dir: Directory to save chunks
        chunk_duration: Chunk duration in seconds
        overlap: Overlap between chunks in seconds

    Returns:
        List of chunk file paths

    Raises:
        FFmpegError: If splitting fails
    """
    # Get total duration
    info = get_media_info(input_path)
    total_duration = info.get("duration_seconds", 0)

    if total_duration <= chunk_duration:
        # No need to split
        return [input_path]

    logger.info(f"Splitting {total_duration:.0f}s audio into {chunk_duration}s chunks")

    output_dir.mkdir(parents=True, exist_ok=True)
    chunks = []

    start = 0
    chunk_num = 0

    while start < total_duration:
        chunk_path = output_dir / f"chunk_{chunk_num:03d}.wav"
        duration = min(chunk_duration, total_duration - start)

        try:
            subprocess.run(
                [
                    "ffmpeg",
                    "-i", str(input_path),
                    "-ss", str(start),
                    "-t", str(duration),
                    "-vn",
                    "-y",
                    str(chunk_path),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=True,
            )

            chunks.append(chunk_path)
            logger.debug(f"Created chunk {chunk_num}: {start:.0f}s - {start + duration:.0f}s")

            start += chunk_duration - overlap
            chunk_num += 1

        except subprocess.CalledProcessError as e:
            raise FFmpegError(f"Failed to split audio: {e}") from e

    logger.info(f"Split into {len(chunks)} chunks")
    return chunks


def extract_audio_from_video(video_path: Path, output_path: Path) -> Path:
    """
    Extract audio from video file.

    Args:
        video_path: Path to video file
        output_path: Path to output audio file

    Returns:
        Path to extracted audio file

    Raises:
        FFmpegError: If extraction fails
    """
    logger.info(f"Extracting audio from video: {video_path.name}")

    output_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        subprocess.run(
            [
                "ffmpeg",
                "-i", str(video_path),
                "-vn",  # No video
                "-acodec", "copy",  # Copy audio codec
                "-y",
                str(output_path),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
        )

        logger.info(f"Audio extracted to: {output_path}")
        return output_path

    except subprocess.CalledProcessError as e:
        raise FFmpegError(f"Failed to extract audio: {e}") from e
