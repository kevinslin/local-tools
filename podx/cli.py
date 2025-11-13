"""CLI entry point for podx."""

import sys
from typing import Optional

import typer
from rich.console import Console

from podx.core.pipeline import run

app = typer.Typer(
    name="podx",
    help="Podcast transcript extractor and generator",
    add_completion=False,
)

console = Console()


@app.command()
def main(
    input: str = typer.Argument(
        ...,
        help="Input file path (audio/video) or URL (episode page, YouTube, RSS, etc.)",
    ),
    output: str = typer.Option(
        "output.txt",
        "--output",
        "-o",
        help="Output file path",
    ),
    tempdir: str = typer.Option(
        ".podx",
        "--tempdir",
        help="Temporary directory for downloads and processing",
    ),
    prefer: str = typer.Option(
        "transcript",
        "--prefer",
        help="Prefer 'transcript' (extract from page) or 'audio' (always transcribe)",
    ),
    model: str = typer.Option(
        "gpt-4o-mini-transcribe",
        "--model",
        help="OpenAI model for transcription (gpt-4o-mini-transcribe, whisper-1, etc.)",
    ),
    max_download: str = typer.Option(
        "250MB",
        "--max-download",
        help="Maximum download size (e.g., 250MB, 1GB)",
    ),
    timeout: int = typer.Option(
        60,
        "--timeout",
        help="HTTP timeout in seconds",
    ),
    user_agent: Optional[str] = typer.Option(
        None,
        "--user-agent",
        help="Custom user agent string",
    ),
    no_js: bool = typer.Option(
        False,
        "--no-js",
        help="Disable JavaScript (not implemented)",
    ),
    verbose: bool = typer.Option(
        False,
        "--verbose",
        "-v",
        help="Enable verbose logging",
    ),
):
    """
    Extract or generate transcripts from podcast episodes.

    INPUT can be:
    - Local audio/video file path
    - Episode page URL
    - YouTube URL
    - RSS feed URL

    The tool will prefer existing transcripts on pages, but will download
    and transcribe audio if no transcript is found.

    Examples:

        # Local file
        podx episode.mp3

        # Episode page
        podx https://example.com/podcast/episode-123

        # YouTube video
        podx https://www.youtube.com/watch?v=abc123

        # Custom output path
        podx episode.mp3 --output transcript.txt

        # Verbose mode
        podx https://example.com/episode --verbose
    """
    try:
        run(
            input_arg=input,
            out_path=output,
            prefer=prefer,
            model=model,
            tempdir=tempdir,
            max_download=max_download,
            timeout=timeout,
            user_agent=user_agent,
            no_js=no_js,
            verbose=verbose,
        )

    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted by user[/yellow]")
        sys.exit(130)

    except Exception as e:
        console.print(f"[red]Error:[/red] {e}")
        if verbose:
            console.print_exception()
        sys.exit(1)


def cli_entry():
    """Entry point for console script."""
    app()


if __name__ == "__main__":
    app()
