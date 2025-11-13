"""OpenAI Speech-to-Text transcription."""

import logging
from pathlib import Path
from typing import Optional

from openai import OpenAI
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from podx.core.types import TranscriptionError

logger = logging.getLogger("podx")


class OpenAITranscriber:
    """OpenAI audio transcription client."""

    def __init__(self, model: str = "gpt-4o-mini-transcribe", api_key: Optional[str] = None):
        """
        Initialize transcriber.

        Args:
            model: OpenAI model to use (gpt-4o-mini-transcribe recommended)
            api_key: OpenAI API key (or use OPENAI_API_KEY env var)
        """
        self.model = model
        self.client = OpenAI(api_key=api_key) if api_key else OpenAI()

    @retry(
        retry=retry_if_exception_type(Exception),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=60),
    )
    def transcribe_file(self, file_path: Path) -> str:
        """
        Transcribe an audio file.

        Args:
            file_path: Path to audio file

        Returns:
            Transcription text

        Raises:
            TranscriptionError: If transcription fails
        """
        if not file_path.exists():
            raise TranscriptionError(f"Audio file not found: {file_path}")

        logger.info(f"Transcribing: {file_path.name} (model: {self.model})")

        try:
            with open(file_path, "rb") as audio_file:
                response = self.client.audio.transcriptions.create(
                    model=self.model,
                    file=audio_file,
                    response_format="text",
                )

            # Response can be a string or an object depending on response_format
            if isinstance(response, str):
                text = response
            else:
                text = getattr(response, "text", str(response))

            if not text:
                raise TranscriptionError("Empty transcription received")

            logger.info(f"Transcribed {len(text)} characters")
            return text.strip()

        except Exception as e:
            error_msg = f"Transcription failed for {file_path.name}: {e}"
            logger.error(error_msg)
            raise TranscriptionError(error_msg) from e

    def transcribe_chunks(self, chunk_paths: list[Path]) -> str:
        """
        Transcribe multiple audio chunks and stitch them together.

        Args:
            chunk_paths: List of paths to audio chunk files

        Returns:
            Combined transcription text

        Raises:
            TranscriptionError: If transcription fails
        """
        if not chunk_paths:
            raise TranscriptionError("No chunks to transcribe")

        logger.info(f"Transcribing {len(chunk_paths)} chunks")

        transcripts = []
        for i, chunk_path in enumerate(chunk_paths):
            logger.info(f"Transcribing chunk {i + 1}/{len(chunk_paths)}")
            transcript = self.transcribe_file(chunk_path)
            transcripts.append(transcript)

        # Join with double newlines to separate chunks
        combined = "\n\n".join(transcripts)
        logger.info(f"Combined transcript: {len(combined)} characters")

        return combined


def transcribe_audio(
    file_path: Path,
    model: str = "gpt-4o-mini-transcribe",
    api_key: Optional[str] = None,
) -> str:
    """
    Convenience function to transcribe an audio file.

    Args:
        file_path: Path to audio file
        model: OpenAI model to use
        api_key: OpenAI API key (optional)

    Returns:
        Transcription text

    Raises:
        TranscriptionError: If transcription fails
    """
    transcriber = OpenAITranscriber(model=model, api_key=api_key)
    return transcriber.transcribe_file(file_path)


def transcribe_chunks(
    chunk_paths: list[Path],
    model: str = "gpt-4o-mini-transcribe",
    api_key: Optional[str] = None,
) -> str:
    """
    Convenience function to transcribe multiple audio chunks.

    Args:
        chunk_paths: List of paths to audio chunk files
        model: OpenAI model to use
        api_key: OpenAI API key (optional)

    Returns:
        Combined transcription text

    Raises:
        TranscriptionError: If transcription fails
    """
    transcriber = OpenAITranscriber(model=model, api_key=api_key)
    return transcriber.transcribe_chunks(chunk_paths)
