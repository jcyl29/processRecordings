import logging
from pathlib import Path
from types import SimpleNamespace

import pytest

import process_recordings.cli as cli
from process_recordings.cli import (
    ask_quality,
    load_paths,
    load_settings,
    move_originals_to_trash,
    output_is_available,
    output_path,
    output_stem,
    parse_recording_filename,
)


def test_quality_defaults_to_low_when_entered(monkeypatch) -> None:
    monkeypatch.setattr("builtins.input", lambda _: "")
    assert ask_quality() == "low"


def test_load_paths_from_toml_config(tmp_path: Path, monkeypatch) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        '[paths]\nsource = "~/Screen Recordings"\ndestination = "~/Videos/processed"\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("HOME", str(tmp_path / "home"))

    source, destination = load_paths(config_file)

    assert source == tmp_path / "home/Screen Recordings"
    assert destination == tmp_path / "home/Videos/processed"


def test_trash_originals_defaults_to_true(tmp_path: Path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        '[paths]\nsource = "~/Desktop"\ndestination = "~/Videos"\n',
        encoding="utf-8",
    )

    _, _, trash_originals = load_settings(config_file)

    assert trash_originals is True


def test_trash_originals_setting_can_be_disabled(tmp_path: Path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        '[paths]\nsource = "~/Desktop"\ndestination = "~/Videos"\n'
        "\n[processing]\ntrash_originals_on_success = false\n",
        encoding="utf-8",
    )

    _, _, trash_originals = load_settings(config_file)

    assert trash_originals is False


def test_failed_job_aborts_trashing_all_originals(monkeypatch, caplog) -> None:
    monkeypatch.setattr(cli, "TRASH_ORIGINALS_ON_SUCCESS", True)

    def unexpected_trash(_jobs):
        pytest.fail("originals should not be moved when any job failed")

    monkeypatch.setattr(cli, "move_originals_to_trash", unexpected_trash)

    assert cli.finalize_originals([], failed=1) is False
    assert "TRASH ABORTED" in caplog.text


def test_move_originals_calls_trash_once_for_the_batch(
    tmp_path: Path, monkeypatch, caplog
) -> None:
    caplog.set_level(logging.INFO)
    source = tmp_path / "Screen Recording 2026-12-25 at 5.58.53 PM.mov"
    source.touch()
    job = cli.Job(source, "2026-12-25", "", "low", tmp_path)
    calls: list[list[str]] = []

    def fake_run(command: list[str], check: bool) -> SimpleNamespace:
        assert check is False
        calls.append(command)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(cli.subprocess, "run", fake_run)

    assert move_originals_to_trash([job]) is True
    assert calls == [["trash", str(source)]]
    assert "TRASH ATTEMPT" in caplog.text
    assert "TRASH COMPLETE" in caplog.text


def test_parse_standard_recording_filename() -> None:
    assert (
        parse_recording_filename("Screen Recording 2025-01-02 at 03.04.05 PM.mov")
        == "2025-01-02"
    )


def test_parse_trimmed_recording_filename_case_insensitively() -> None:
    assert (
        parse_recording_filename(
            "Screen Recording 2025-01-02 at 03.04.05 pm_TRIMMED.MOV"
        )
        == "2025-01-02"
    )


def test_parse_single_digit_hour_and_narrow_no_break_space() -> None:
    assert (
        parse_recording_filename("Screen Recording 2026-12-25 at 5.58.53\u202fPM.mov")
        == "2026-12-25"
    )


def test_reject_non_recording_filename() -> None:
    assert parse_recording_filename("holiday.mov") is None


def test_optional_name_output_naming() -> None:
    destination = Path("/recordings")
    assert output_stem("2025-01-02", "") == "2025-01-02"
    assert output_path(destination, "2025-01-02", "") == Path(
        "/recordings/2025-01-02.mp4"
    )


def test_named_output_naming_is_preserved() -> None:
    assert output_stem("2025-01-02", "Demo") == "2025-01-02 Demo"
    assert output_path(Path("/recordings"), "2025-01-02", "Demo") == Path(
        "/recordings/2025-01-02 Demo.mp4"
    )


def test_duplicate_detection_for_named_and_unnamed_outputs(tmp_path: Path) -> None:
    reserved: set[str] = set()
    unnamed = output_path(tmp_path, "2025-01-02", "")
    named = output_path(tmp_path, "2025-01-02", "Demo")

    assert output_is_available(unnamed, reserved)
    reserved.add(str(unnamed).casefold())
    assert not output_is_available(unnamed, reserved)
    assert output_is_available(named, reserved)
    reserved.add(str(named).casefold())
    assert not output_is_available(named, reserved)


def test_duplicate_detection_checks_sidecar_files(tmp_path: Path) -> None:
    video_path = output_path(tmp_path, "2025-01-02", "")
    video_path.with_suffix(".srt").touch()
    assert not output_is_available(video_path, set())
