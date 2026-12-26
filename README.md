# Process macOS screen recordings

This command line tool finds standard macOS screen recordings on your Desktop,
compresses each MOV to MP4, and creates English TXT and SRT transcripts. Original
MOV files are preserved.

## System requirements

- macOS and Python 3.10 or newer
- [`uv`](https://docs.astral.sh/uv/)
- FFmpeg available as `ffmpeg` on `PATH` (for example, `brew install ffmpeg`)
- OpenAI Whisper CLI available as `whisper` on `PATH`, with the `turbo` model
  available to Whisper

FFmpeg and Whisper are external system dependencies. This project does not
install them as Python packages.

## Setup

Install the project and development tools into a uv managed environment:

```sh
uv sync --all-groups
```

This creates `.venv` and installs the CLI package, pytest, Ruff, and pre-commit.
To enable the hooks for future commits:

```sh
uv run pre-commit install
```

## Usage

Run the interactive processor:

```sh
uv run process-recordings
```

The tool asks for an optional name for each recording. Press Enter to name the
output `YYYY-MM-DD.mp4`; entering `Demo` produces `YYYY-MM-DD Demo.mp4`. Then
choose a quality and destination. Existing video or transcript files are
detected before processing, and FFmpeg is also instructed not to overwrite.

The full quality option uses the source dimensions. Compression uses FFmpeg
`libx265` at CRF 28 with AAC audio. Whisper runs with English and the `turbo`
model, retaining TXT and SRT transcripts. The original MOV is never deleted.

## Development

```sh
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

GitHub Actions runs the Ruff lint and formatting checks on pushes and pull
requests.
