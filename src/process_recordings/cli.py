#!/usr/bin/env python3
"""
Process macOS Screen Recording files from ~/Desktop.

Requirements:
  - Python 3.15+
  - ffmpeg (for compression)
  - whisper (OpenAI Whisper CLI)
  - trash (when original cleanup is enabled)

Original MOVs are moved to Trash only after every recording in the batch is
processed successfully.
"""

from __future__ import annotations

import logging
import re
import shutil
import subprocess
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

CONFIG_FILE = Path(__file__).resolve().parents[2] / "config.toml"


def load_settings(config_file_path: Path = CONFIG_FILE) -> tuple[Path, Path, bool]:
    with config_file_path.open("rb") as config_file:
        config = tomllib.load(config_file)
    paths = config["paths"]
    processing = config.get("processing", {})
    if not isinstance(processing, dict):
        raise ValueError("processing must be a TOML table")
    trash_originals = processing.get("trash_originals_on_success", True)
    if not isinstance(trash_originals, bool):
        raise ValueError("processing.trash_originals_on_success must be a boolean")
    return (
        Path(paths["source"]).expanduser(),
        Path(paths["destination"]).expanduser(),
        trash_originals,
    )


def load_paths(config_file_path: Path = CONFIG_FILE) -> tuple[Path, Path]:
    source, destination, _ = load_settings(config_file_path)
    return source, destination


SOURCE_LOCATION, DEFAULT_DESTINATION, TRASH_ORIGINALS_ON_SUCCESS = load_settings()

# Accepts the standard macOS name, with optional _TRIMMED before .mov.
# \s also accepts the narrow no-break space sometimes found in copied names.
RECORDING_RE = re.compile(
    r"^Screen Recording "
    r"(?P<date>\d{4}-\d{2}-\d{2}) at "
    r"(?P<time>\d{1,2}\.\d{2}\.\d{2})\s+"
    r"(?P<ampm>AM|PM)"
    r"(?P<trimmed>_TRIMMED)?\.mov$",
    re.IGNORECASE,
)

QUALITY_OPTIONS = {
    "1": ("low", "640x360"),
    "2": ("high", "1280x720"),
    "3": ("full", None),
}


@dataclass
class Job:
    source: Path
    date: str
    name: str
    quality: str
    destination: Path

    @property
    def output_stem(self) -> str:
        return output_stem(self.date, self.name)

    @property
    def output_video(self) -> Path:
        return self.destination / f"{self.output_stem}.mp4"


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[logging.StreamHandler(sys.stdout)],
    )


def require_commands() -> None:
    required = ["ffmpeg", "whisper"]
    if TRASH_ORIGINALS_ON_SUCCESS:
        required.append("trash")
    missing = [cmd for cmd in required if shutil.which(cmd) is None]
    if missing:
        raise RuntimeError(
            "Missing required command(s): "
            + ", ".join(missing)
            + ". Install the required tools and ensure they are on PATH."
        )


def discover_recordings() -> list[tuple[Path, str]]:
    matches: list[tuple[Path, str]] = []
    if not SOURCE_LOCATION.is_dir():
        raise RuntimeError(f"Source folder not found: {SOURCE_LOCATION}")

    for path in sorted(SOURCE_LOCATION.iterdir(), key=lambda p: p.name.lower()):
        if not path.is_file():
            continue
        date = parse_recording_filename(path.name)
        if date:
            matches.append((path, date))

    return matches


def ask_quality() -> str | None:
    while True:
        print("Quality:")
        print("  1. Low  (640x360)")
        print("  2. High (1280x720)")
        print("  3. Full (original dimensions)")
        choice = input("Selection [1-3, default 1]: ").strip() or "1"
        if choice in QUALITY_OPTIONS:
            return QUALITY_OPTIONS[choice][0]
        print("Please enter 1, 2, or 3.")


def ask_destination() -> Path | None:
    while True:
        raw = input(f"Destination [{DEFAULT_DESTINATION}]: ").strip()
        destination = Path(raw).expanduser() if raw else DEFAULT_DESTINATION
        try:
            destination = destination.resolve()
        except OSError as exc:
            print(f"Could not resolve destination: {exc}")
            continue
        if destination.exists() and not destination.is_dir():
            print(f"Destination exists but is not a directory: {destination}")
            continue
        return destination


def artifact_paths(video_path: Path) -> list[Path]:
    return [
        video_path,
        video_path.with_suffix(".txt"),
        video_path.with_suffix(".srt"),
    ]


def parse_recording_filename(filename: str) -> str | None:
    """Return the recording date for a standard macOS MOV filename."""
    match = RECORDING_RE.fullmatch(filename)
    return match.group("date") if match else None


def output_stem(date: str, name: str | None) -> str:
    clean_name = (name or "").strip()
    return f"{date} {clean_name}" if clean_name else date


def output_path(destination: Path, date: str, name: str | None) -> Path:
    return destination / f"{output_stem(date, name)}.mp4"


def valid_name(name: str) -> bool:
    return not (
        name in {".", ".."}
        or "/" in name
        or ":" in name
        or any(ord(ch) < 32 for ch in name)
    )


def output_is_available(video_path: Path, reserved: set[str]) -> bool:
    paths = artifact_paths(video_path)
    keys = {str(path).casefold() for path in paths}
    return not (keys & reserved) and not any(path.exists() for path in paths)


def collect_jobs(found: list[tuple[Path, str]]) -> list[Job]:
    jobs: list[Job] = []
    reserved: set[str] = set()

    print(f"\nFound {len(found)} screen recording(s) on {SOURCE_LOCATION}.\n")
    for index, (source, date) in enumerate(found, start=1):
        print("=" * 72)
        print(f"[{index}/{len(found)}] {source.name}")

        while True:
            name = input("Name (optional): ").strip()
            if not valid_name(name):
                print("Please use a name without '/', ':' or a path component.")
                continue
            break

        quality = ask_quality()
        destination = ask_destination()
        output_video = output_path(destination, date, name)

        # Reserve all three expected outputs, not just the MP4. Case-folding
        # also catches collisions on the usual case-insensitive macOS volume.
        if not output_is_available(output_video, reserved):
            print(
                "\nThat name conflicts with another selected recording or an "
                "existing output file."
            )
            print("Please choose a different name.")
            # Keep quality and destination; only ask for the name again.
            while True:
                name = input("Different name (optional): ").strip()
                if not valid_name(name):
                    print("Please use a name without '/', ':' or a path component.")
                    continue
                output_video = output_path(destination, date, name)
                if not output_is_available(output_video, reserved):
                    print("That output name is also taken. Try another.")
                    continue
                break

        reserved.update(str(path).casefold() for path in artifact_paths(output_video))
        jobs.append(Job(source, date, name, quality, destination))
        print(f"Queued: {source.name}")
        print(f"  Quality: {quality}")
        print(f"  Destination: {destination}")
        print(f"  Output: {jobs[-1].output_video}\n")

    return jobs


def compress(job: Job) -> None:
    output = job.output_video
    job.destination.mkdir(parents=True, exist_ok=True)

    if output.exists():
        raise FileExistsError(f"Refusing to overwrite existing file: {output}")

    command = ["ffmpeg", "-nostdin", "-n", "-i", str(job.source)]
    if job.quality == "low":
        command += ["-vf", "scale=640:360"]
    elif job.quality == "high":
        command += ["-vf", "scale=1280:720"]
    elif job.quality != "full":
        raise ValueError(f"Unknown quality: {job.quality}")

    # Match the existing CRF 28 / libx265 behavior, while explicitly encoding
    # audio as AAC for predictable MP4 compatibility.
    command += ["-c:v", "libx265", "-crf", "28", "-c:a", "aac", str(output)]

    logging.info("COMPRESSION: %s", job.source.name)
    logging.info("  Quality: %s", job.quality)
    logging.info("  Command: %s", " ".join(command))
    result = subprocess.run(command, check=False)
    if result.returncode != 0:
        # Remove an incomplete output, but never touch the original MOV.
        if output.exists():
            output.unlink()
        raise RuntimeError(f"FFmpeg failed with exit code {result.returncode}")


def transcribe(job: Job) -> None:
    video = job.output_video
    logging.info("TRANSCRIPTION: %s", video.name)
    command = [
        "whisper",
        str(video),
        "--language",
        "English",
        "--model",
        "turbo",
        "--output_dir",
        str(job.destination),
        "--output_format",
        "all",
    ]
    logging.info("  Command: %s", " ".join(command))
    result = subprocess.run(command, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"Whisper failed with exit code {result.returncode}")

    logging.info("CLEANUP: retaining only TXT and SRT transcription files")
    kept = {video.with_suffix(".txt").resolve(), video.with_suffix(".srt").resolve()}
    for extension in (".vtt", ".tsv", ".json"):
        unwanted = job.destination / f"{video.stem}{extension}"
        if unwanted.exists():
            unwanted.unlink()
            logging.info("  Removed %s", unwanted.name)

    missing = [p for p in kept if not p.is_file()]
    if missing:
        raise RuntimeError(
            "Whisper completed but expected transcription file(s) were not found: "
            + ", ".join(str(p) for p in missing)
        )


def process_job(job: Job) -> bool:
    logging.info("=" * 72)
    logging.info("STARTING: %s", job.source.name)
    logging.info("Output: %s", job.output_video)

    try:
        logging.info("STEP 1/2: Compressing")
        compress(job)
        logging.info("STEP 2/2: Transcribing")
        transcribe(job)
        logging.info("SUCCESS: %s", job.output_video)
        logging.info("Original MOV retained pending batch completion: %s", job.source)
        return True
    except Exception as exc:
        logging.exception("FAILED: %s — %s", job.source.name, exc)
        logging.info("Original MOV preserved: %s", job.source)
        return False


def move_originals_to_trash(jobs: list[Job]) -> bool:
    sources = [job.source for job in jobs]
    missing = [source for source in sources if not source.is_file()]
    if missing:
        logging.error(
            "TRASH ABORTED: original MOV file(s) missing: %s",
            ", ".join(str(source) for source in missing),
        )
        return False

    logging.info("TRASH ATTEMPT: moving %d original MOV file(s) to Trash", len(sources))
    try:
        result = subprocess.run(
            ["trash", *(str(source) for source in sources)], check=False
        )
    except OSError as exc:
        logging.exception("TRASH ABORTED: could not run trash: %s", exc)
        return False

    if result.returncode != 0:
        logging.error(
            "TRASH ABORTED: trash exited with code %d; check the source folder "
            "and Trash for any files moved before failure.",
            result.returncode,
        )
        return False

    logging.info(
        "TRASH COMPLETE: moved all %d original MOV file(s) to Trash", len(sources)
    )
    return True


def finalize_originals(jobs: list[Job], failed: int) -> bool:
    if not TRASH_ORIGINALS_ON_SUCCESS:
        logging.info("TRASH SKIPPED: disabled by config; original MOV files retained")
        return True
    if failed:
        logging.warning(
            "TRASH ABORTED: %d recording(s) failed; all original MOV files retained",
            failed,
        )
        return False
    return move_originals_to_trash(jobs)


def main() -> int:
    configure_logging()
    cleanup_started = False
    try:
        require_commands()
        found = discover_recordings()
        if not found:
            print(f"No matching screen recordings found in {SOURCE_LOCATION}.")
            return 0

        jobs = collect_jobs(found)
        if not jobs:
            print("Nothing to process.")
            return 0

        print("\nAll inputs collected. Processing will now begin.")
        confirmation = (
            input(f"Process {len(jobs)} recording(s)? [Y/n]: ").strip().lower()
        )
        if confirmation not in ("", "y", "yes"):
            print("Cancelled. No files were processed.")
            return 0

        succeeded = 0
        failed = 0
        for job in jobs:
            if process_job(job):
                succeeded += 1
            else:
                failed += 1

        print("\n" + "=" * 72)
        print("Processing complete.")
        print(f"Successful: {succeeded}")
        print(f"Failed:     {failed}")
        cleanup_started = TRASH_ORIGINALS_ON_SUCCESS and failed == 0
        cleanup_succeeded = finalize_originals(jobs, failed)
        return 1 if failed or not cleanup_succeeded else 0

    except KeyboardInterrupt:
        if TRASH_ORIGINALS_ON_SUCCESS and not cleanup_started:
            logging.warning(
                "TRASH ABORTED: interrupted before the full batch succeeded; "
                "no original MOV files were submitted to Trash"
            )
        elif cleanup_started:
            logging.error(
                "TRASH ABORTED: interrupted during cleanup. Check the source "
                "folder and Trash for any files moved before interruption."
            )
        if cleanup_started:
            print(
                "\nInterrupted during cleanup. Check the source folder and Trash "
                "for any files moved before interruption."
            )
        else:
            print("\nInterrupted. Original MOV files remain untouched.")
        return 130
    except Exception as exc:
        logging.error("%s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
