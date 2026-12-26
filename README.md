# Process macOS screen recordings

This command line tool finds standard macOS screen recordings in a configured folder,
compresses each MOV to MP4, and creates English TXT and SRT transcripts. Original
MOV files go to Trash by default only after every recording in a batch succeeds.

## System requirements

- macOS and Python 3.15 or newer
- [`uv`](https://docs.astral.sh/uv/)
- FFmpeg available as `ffmpeg` on `PATH` (for example, `brew install ffmpeg`)
- OpenAI Whisper CLI available as `whisper` on `PATH`, with the `turbo` model
  available to Whisper
- the `trash` CLI on `PATH` when `processing.trash_originals_on_success` is enabled

FFmpeg and Whisper are external system dependencies. This project does not
install them as Python packages.

The `trash` command must be available on `PATH`. macOS provides `/usr/bin/trash`
on supported versions. If it is missing, Homebrew provides a `trash` command:

```sh
brew install trash
```

## Setup

Install the project and development tools into a uv managed environment:

```sh
export UV_CACHE_DIR="$PWD/.cache/uv"
uv sync --all-groups
```

Set `UV_CACHE_DIR` from the project root before running `uv` commands. This keeps
the uv cache in the ignored `.cache/` directory, so you do not need to prefix
each command. This creates `.venv` and installs the CLI package, pytest, Ruff,
and pre-commit.
To enable the hooks for future commits:

```sh
uv run pre-commit install
```

## Configuration

Edit `config.toml` in the project root to set the folder containing recordings
and the default output folder. Both values accept `~` for your home directory:

```toml
[paths]
source = "~/Desktop"
destination = "~/Downloads/recordings"

[processing]
trash_originals_on_success = true
```

With the default `true` setting, original MOV files are moved to macOS Trash
only after every recording in the batch has compressed and transcribed
successfully. If any recording fails or you press Ctrl+C before the batch
finishes, the script skips cleanup and retains all originals. Set the option to
`false` to keep originals after successful runs too. Moving files to Trash is
recoverable; emptying Trash permanently deletes them.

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
model, retaining TXT and SRT transcripts. Originals remain in place until all
recordings succeed, then move to Trash by default.

### Bash alias

To run the command from any directory, add an alias to `~/.bash_profile`:

```bash
alias process-recordings='uv --project "$HOME/dev_workspace/processRecordings" run process-recordings'
```

Change the project path if you cloned the repository somewhere else. Reload
your profile to make the alias available in the current terminal:

```bash
source ~/.bash_profile
```

## Development

```sh
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

GitHub Actions runs the Ruff lint and formatting checks on pushes and pull
requests.
