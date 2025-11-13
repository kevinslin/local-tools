# podx - Podcast Transcript Extractor

A command-line tool for extracting and generating transcripts from podcast episodes. `podx` intelligently prefers existing transcripts but can download and transcribe audio when needed.

## Features

- **Smart transcript extraction**: Automatically finds transcripts on episode pages
- **Multiple input types**: Local files, episode URLs, YouTube videos, RSS feeds
- **Audio transcription**: Uses OpenAI's Whisper API for high-quality transcription
- **Show notes extraction**: Captures episode show notes and resources
- **Platform support**: Works with YouTube, Buzzsprout, Libsyn, and many other platforms
- **Efficient**: Prefers existing transcripts to save time and API costs

## Installation

### Prerequisites

- Python 3.9 or higher
- FFmpeg (required for audio processing)
- OpenAI API key (for transcription)

#### Install FFmpeg

**macOS:**
```bash
brew install ffmpeg
```

**Ubuntu/Debian:**
```bash
sudo apt update
sudo apt install ffmpeg
```

**Windows:**
Download from [ffmpeg.org](https://ffmpeg.org/download.html)

### Install podx

```bash
# Clone the repository
git clone https://github.com/yourusername/podx.git
cd podx

# Install dependencies
pip install -e .

# Or install directly from requirements.txt
pip install -r requirements.txt
```

### Set up OpenAI API key

```bash
export OPENAI_API_KEY="your-api-key-here"
```

## Usage

### Basic Usage

```bash
# Local audio file
podx episode.mp3

# Episode page URL
podx https://example.com/podcast/episode-123

# YouTube video
podx https://www.youtube.com/watch?v=abc123

# Specify output file
podx episode.mp3 --output transcript.txt

# Verbose mode for debugging
podx https://example.com/episode --verbose
```

### Command Options

```
podx [INPUT] [OPTIONS]

Arguments:
  INPUT                   File path or URL (required)

Options:
  --output, -o PATH       Output file path [default: output.txt]
  --tempdir PATH          Temporary directory [default: .podx]
  --prefer TEXT           Prefer 'transcript' or 'audio' [default: transcript]
  --model TEXT            OpenAI model [default: gpt-4o-mini-transcribe]
  --max-download TEXT     Max download size [default: 250MB]
  --timeout INT           HTTP timeout in seconds [default: 60]
  --user-agent TEXT       Custom user agent string
  --no-js                 Disable JavaScript (not implemented)
  --verbose, -v           Enable verbose logging
  --help                  Show help message
```

### Examples

#### Extract transcript from episode page

```bash
podx https://example.com/podcast/episode-123
```

If the page has a transcript, it will be extracted. If not, `podx` will:
1. Look for audio files on the page
2. Check RSS feeds
3. Download and transcribe the audio

#### Transcribe local audio file

```bash
podx my-podcast-episode.mp3 --output transcript.txt
```

#### Process YouTube video

```bash
podx https://www.youtube.com/watch?v=dQw4w9WgXcQ
```

`podx` will try to extract captions first. If unavailable, it will download and transcribe the audio.

#### Limit download size

```bash
podx https://example.com/episode --max-download 100MB
```

#### Use different OpenAI model

```bash
podx episode.mp3 --model whisper-1
```

## Output Format

The output file contains:

```
Title: Episode Title
Source URL: https://example.com/episode
Downloaded Audio: https://example.com/audio.mp3
Date: 2024-01-15 10:30:00
Duration: 45:23

=== SHOW NOTES ===
- Topic 1
- Topic 2
- Resource links

=== TRANSCRIPT ===
[Full transcript text here...]
```

## How It Works

1. **Input normalization**: Determines if input is a local file or URL
2. **Transcript extraction**:
   - Searches page for existing transcripts
   - Follows transcript links if found
   - Extracts show notes
3. **Audio discovery**: If no transcript found:
   - Looks for `<audio>` tags and direct links
   - Checks meta tags (og:audio)
   - Parses RSS feeds
   - Uses platform-specific resolvers (YouTube, etc.)
4. **Transcription**:
   - Downloads audio with size/timeout limits
   - Normalizes audio (16kHz mono WAV)
   - Splits long files into chunks
   - Transcribes using OpenAI API
   - Stitches chunks together
5. **Output**: Writes formatted text file

## Supported Platforms

- **Generic podcast hosts**: Buzzsprout, Libsyn, Transistor, Anchor, Simplecast, etc.
- **Video platforms**: YouTube (with caption extraction)
- **RSS feeds**: Any standard podcast RSS feed
- **Episode pages**: Any webpage with transcripts or audio

Note: Apple Podcasts and Spotify don't provide direct audio access. For these platforms, you'll need to find the original publisher's episode page.

## Caching

Downloaded files and extracted data are cached in the temp directory (default: `.podx/`) to avoid redundant work:

```
.podx/
├── cache/       # Cached extractions
└── downloads/   # Downloaded audio files
```

## API Costs

`podx` uses OpenAI's Whisper API for transcription:

- **gpt-4o-mini-transcribe**: Recommended for best quality (check current pricing)
- **whisper-1**: Alternative model

To minimize costs:
- `podx` always prefers existing transcripts
- Only transcribes when necessary
- Caches results

Check [OpenAI pricing](https://openai.com/pricing) for current rates.

## Troubleshooting

### FFmpeg not found

Ensure FFmpeg is installed and in your PATH:

```bash
ffmpeg -version
```

### OpenAI API errors

Make sure your API key is set:

```bash
echo $OPENAI_API_KEY
```

### No audio found

Some platforms (Apple Podcasts, Spotify) don't provide direct audio. Try:
1. Finding the original publisher's episode page
2. Using an RSS feed URL instead
3. Downloading the audio manually and using the local file

### Robots.txt blocking

If a site blocks the crawler, you can:
1. Download the page manually and extract locally
2. Use a custom user agent: `--user-agent "your-agent"`
3. Respect the site's TOS and don't circumvent blocks

## Development

### Project Structure

```
podx/
├── cli.py                 # CLI entry point
├── core/
│   ├── pipeline.py        # Main orchestration
│   ├── types.py           # Data types
│   └── utils.py           # Utilities
├── crawl/
│   ├── fetch.py           # HTTP client
│   ├── html_extract.py    # HTML extraction
│   ├── rss.py             # RSS parsing
│   └── resolvers/         # Platform-specific resolvers
│       ├── youtube.py
│       └── generic.py
├── media/
│   ├── download.py        # Media downloading
│   └── ffmpeg.py          # Audio processing
├── stt/
│   └── openai_stt.py      # Transcription
└── output/
    └── writer.py          # Output formatting
```

### Running Tests

```bash
# Install dev dependencies
pip install -e ".[dev]"

# Run tests
pytest
```

## License

See [LICENSE](LICENSE) file.

## Contributing

Contributions welcome! Please:

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Submit a pull request

## Acknowledgments

- OpenAI Whisper for transcription
- yt-dlp for YouTube support
- All the open-source libraries that made this possible

## Roadmap

- [ ] JSON output format
- [ ] SRT/VTT subtitle generation
- [ ] Speaker diarization
- [ ] Multi-language support
- [ ] Web interface
- [ ] Batch processing
- [ ] Summary generation
