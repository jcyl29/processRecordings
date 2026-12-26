from pathlib import Path

from process_recordings.cli import (
    ask_quality,
    load_paths,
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
