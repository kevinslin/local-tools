"""Main pipeline orchestration for podx."""

import logging
from pathlib import Path
from typing import Optional

from podx.core.types import Episode, EpisodeMeta, MediaRef, NoAudioFoundError, TextBlob
from podx.core.utils import (
    Timer,
    get_download_dir,
    is_audio_file,
    is_url,
    is_video_file,
    parse_size_limit,
)
from podx.crawl.fetch import Fetcher
from podx.crawl.html_extract import (
    extract_meta,
    extract_show_notes,
    extract_transcript,
    find_audio_urls,
    find_rss_links,
    find_transcript_links,
)
from podx.crawl.resolvers.generic import is_podcast_platform, resolve_platform_url
from podx.crawl.resolvers.youtube import (
    extract_audio_url as youtube_extract_audio,
    extract_captions as youtube_extract_captions,
    is_youtube_url,
)
from podx.crawl.rss import find_episode_by_title, parse_rss_feed
from podx.media.download import download_media
from podx.media.ffmpeg import (
    FFmpegError,
    check_ffmpeg,
    get_media_info,
    normalize_audio,
    split_audio,
)
from podx.output.writer import write_output
from podx.stt.openai_stt import transcribe_audio, transcribe_chunks

logger = logging.getLogger("podx")


def run(
    input_arg: str,
    out_path: str = "output.txt",
    prefer: str = "transcript",
    model: str = "gpt-4o-mini-transcribe",
    tempdir: str = ".podx",
    max_download: str = "250MB",
    timeout: int = 60,
    user_agent: Optional[str] = None,
    no_js: bool = False,
    verbose: bool = False,
):
    """
    Main pipeline entry point.

    Args:
        input_arg: File path or URL
        out_path: Output file path
        prefer: Preference mode ("transcript" or "audio")
        model: OpenAI model for transcription
        tempdir: Temporary directory for downloads
        max_download: Maximum download size (e.g., "250MB")
        timeout: HTTP timeout in seconds
        user_agent: Custom user agent
        no_js: Disable JavaScript (not implemented)
        verbose: Verbose logging
    """
    # Set up logging
    from podx.core.utils import setup_logging
    setup_logging(verbose)

    with Timer("Total pipeline"):
        episode = process_input(
            input_arg,
            prefer=prefer,
            model=model,
            tempdir=tempdir,
            max_download=max_download,
            timeout=timeout,
            user_agent=user_agent,
        )

        # Write output
        output_path = Path(out_path)
        write_output(episode, output_path)

        logger.info(f"✓ Successfully created: {output_path}")


def process_input(
    input_arg: str,
    prefer: str = "transcript",
    model: str = "gpt-4o-mini-transcribe",
    tempdir: str = ".podx",
    max_download: str = "250MB",
    timeout: int = 60,
    user_agent: Optional[str] = None,
) -> Episode:
    """
    Process input (file or URL) and return Episode data.

    Args:
        input_arg: File path or URL
        prefer: Preference mode
        model: OpenAI model
        tempdir: Temporary directory
        max_download: Max download size
        timeout: Timeout in seconds
        user_agent: Custom user agent

    Returns:
        Episode object with extracted data
    """
    max_size_bytes = parse_size_limit(max_download)

    # Check if input is a local file
    if not is_url(input_arg):
        return process_local_file(input_arg, model)

    # Input is a URL
    return process_url(
        input_arg,
        prefer=prefer,
        model=model,
        tempdir=tempdir,
        max_size_bytes=max_size_bytes,
        timeout=timeout,
        user_agent=user_agent,
    )


def process_local_file(file_path: str, model: str) -> Episode:
    """
    Process a local audio/video file.

    Args:
        file_path: Path to local file
        model: OpenAI model

    Returns:
        Episode with transcription
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    logger.info(f"Processing local file: {file_path}")

    # Check ffmpeg
    if not check_ffmpeg():
        raise RuntimeError("ffmpeg is required but not found in PATH")

    # Get media info
    try:
        media_info = get_media_info(path)
        duration = media_info.get("duration_seconds")
    except FFmpegError:
        duration = None

    # Normalize audio
    tempdir = Path(".podx")
    tempdir.mkdir(exist_ok=True)
    normalized_path = tempdir / "normalized.wav"

    with Timer("Audio normalization"):
        normalize_audio(path, normalized_path)

    # Check if we need to split (>30 min)
    if duration and duration > 1800:
        logger.info("Long audio detected, splitting into chunks")
        chunk_dir = tempdir / "chunks"
        chunks = split_audio(normalized_path, chunk_dir, chunk_duration=1800, overlap=5)

        with Timer("Transcription"):
            transcript_text = transcribe_chunks(chunks, model=model)
    else:
        with Timer("Transcription"):
            transcript_text = transcribe_audio(normalized_path, model=model)

    # Create episode
    episode = Episode(
        meta=EpisodeMeta(
            title=path.stem,
            duration_seconds=int(duration) if duration else None,
        ),
        transcript=TextBlob(
            content=transcript_text,
            source="transcription",
            confidence=1.0,
        ),
    )

    return episode


def process_url(
    url: str,
    prefer: str,
    model: str,
    tempdir: str,
    max_size_bytes: int,
    timeout: int,
    user_agent: Optional[str],
) -> Episode:
    """
    Process a URL (episode page, YouTube, etc.).

    Args:
        url: URL to process
        prefer: Preference mode
        model: OpenAI model
        tempdir: Temporary directory
        max_size_bytes: Max download size
        timeout: Timeout
        user_agent: User agent

    Returns:
        Episode with extracted data
    """
    fetcher = Fetcher(user_agent=user_agent, timeout=timeout)

    # Special handling for YouTube
    if is_youtube_url(url):
        return process_youtube(url, model, tempdir, max_size_bytes)

    # Resolve platform-specific URLs
    resolved_url = resolve_platform_url(url)
    if resolved_url and resolved_url != url:
        url = resolved_url

    # Fetch HTML
    with Timer("Fetching page"):
        html = fetcher.fetch_text(url)

    # Extract metadata
    meta = extract_meta(html, url)
    episode = Episode(meta=meta)

    # Try to extract transcript from page
    if prefer in ("transcript", "auto"):
        with Timer("Extracting transcript"):
            transcript = extract_transcript(html, url)

            if transcript:
                episode.transcript = transcript
                logger.info("✓ Found transcript on page")
            else:
                # Try following transcript links
                transcript_links = find_transcript_links(html, url)
                for link in transcript_links[:3]:  # Try up to 3 links
                    logger.info(f"Following transcript link: {link}")
                    try:
                        linked_html = fetcher.fetch_text(link)
                        transcript = extract_transcript(linked_html, link)
                        if transcript:
                            episode.transcript = transcript
                            logger.info("✓ Found transcript on linked page")
                            break
                    except Exception as e:
                        logger.warning(f"Failed to fetch transcript link: {e}")

    # Extract show notes
    with Timer("Extracting show notes"):
        show_notes = extract_show_notes(html)
        if show_notes:
            episode.show_notes = show_notes
            logger.info("✓ Found show notes")

    # If we have a transcript, we're done
    if episode.has_transcript():
        return episode

    # Otherwise, we need to find and transcribe audio
    logger.info("No transcript found, looking for audio...")

    # Find audio URLs
    audio_urls = find_audio_urls(html, url)
    if audio_urls:
        episode.media_refs.extend(audio_urls)

    # Try RSS feeds
    if not episode.media_refs:
        rss_links = find_rss_links(html, url)
        for rss_url in rss_links[:2]:  # Try up to 2 RSS feeds
            logger.info(f"Checking RSS feed: {rss_url}")
            try:
                rss_xml = fetcher.fetch_text(rss_url)
                rss_episodes = parse_rss_feed(rss_xml, url)

                if rss_episodes:
                    # Try to match by title
                    if meta.title:
                        episode_data = find_episode_by_title(rss_xml, meta.title)
                        if episode_data:
                            episode.media_refs.extend(episode_data["media_refs"])
                            if episode_data["show_notes"] and not episode.has_show_notes():
                                episode.show_notes = TextBlob(
                                    content=episode_data["show_notes"],
                                    source="rss",
                                )
                    else:
                        # Use first episode
                        episode.media_refs.extend(rss_episodes[0]["media_refs"])

                if episode.media_refs:
                    logger.info("✓ Found audio in RSS feed")
                    break

            except Exception as e:
                logger.warning(f"Failed to parse RSS feed: {e}")

    # Download and transcribe audio
    if episode.media_refs:
        best_ref = episode.best_audio_ref()
        if best_ref:
            return transcribe_from_media_ref(
                episode,
                best_ref,
                model,
                tempdir,
                max_size_bytes,
            )

    raise NoAudioFoundError(f"Could not find audio source for: {url}")


def process_youtube(
    url: str,
    model: str,
    tempdir: str,
    max_size_bytes: int,
) -> Episode:
    """
    Process a YouTube URL.

    Args:
        url: YouTube URL
        model: OpenAI model
        tempdir: Temporary directory
        max_size_bytes: Max download size

    Returns:
        Episode with captions or transcription
    """
    logger.info("Processing YouTube URL")

    episode = Episode(meta=EpisodeMeta(source_url=url))

    # Try to extract captions first
    captions = youtube_extract_captions(url)
    if captions:
        episode.transcript = captions
        logger.info("✓ Extracted YouTube captions")
        return episode

    # No captions, need to download and transcribe audio
    logger.info("No captions found, will download and transcribe audio")

    audio_ref = youtube_extract_audio(url)
    if not audio_ref:
        raise NoAudioFoundError(f"Could not extract audio from YouTube: {url}")

    return transcribe_from_media_ref(
        episode,
        audio_ref,
        model,
        tempdir,
        max_size_bytes,
    )


def transcribe_from_media_ref(
    episode: Episode,
    media_ref: MediaRef,
    model: str,
    tempdir: str,
    max_size_bytes: int,
) -> Episode:
    """
    Download and transcribe audio from a MediaRef.

    Args:
        episode: Episode to add transcript to
        media_ref: Media reference to download
        model: OpenAI model
        tempdir: Temporary directory
        max_size_bytes: Max download size

    Returns:
        Episode with transcription
    """
    # Check ffmpeg
    if not check_ffmpeg():
        raise RuntimeError("ffmpeg is required but not found in PATH")

    download_dir = get_download_dir(tempdir)

    # Download audio
    filename = f"audio_{Path(media_ref.url).name}"
    download_path = download_dir / filename

    with Timer("Downloading audio"):
        download_media(
            media_ref.url,
            download_path,
            max_size=max_size_bytes,
        )

    episode.meta.audio_url = media_ref.url

    # Normalize audio
    normalized_path = download_dir / "normalized.wav"
    with Timer("Normalizing audio"):
        normalize_audio(download_path, normalized_path)

    # Check duration and split if needed
    try:
        media_info = get_media_info(normalized_path)
        duration = media_info.get("duration_seconds", 0)
        episode.meta.duration_seconds = int(duration) if duration else None

        if duration > 1800:  # 30 minutes
            logger.info("Long audio detected, splitting into chunks")
            chunk_dir = download_dir / "chunks"
            chunks = split_audio(normalized_path, chunk_dir)

            with Timer("Transcription"):
                transcript_text = transcribe_chunks(chunks, model=model)
        else:
            with Timer("Transcription"):
                transcript_text = transcribe_audio(normalized_path, model=model)

    except FFmpegError as e:
        logger.warning(f"Could not get media info: {e}, proceeding anyway")
        with Timer("Transcription"):
            transcript_text = transcribe_audio(normalized_path, model=model)

    episode.transcript = TextBlob(
        content=transcript_text,
        source="transcription",
        confidence=1.0,
    )

    return episode
