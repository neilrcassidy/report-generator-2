import copy
import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

import report_generator.__main__ as entry
from report_generator.config import AppConfig, ConfigError, load_config
from report_generator.settings import PROJECT_ROOT

CONFIG_PATH = PROJECT_ROOT / "config" / "config.json"


@pytest.fixture
def raw_config() -> dict[str, Any]:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def test_shipped_config_is_valid() -> None:
    config = load_config(CONFIG_PATH)
    assert [t.label for t in config.terms] == ["1.º trimestre", "2.º trimestre", "3.º trimestre"]
    assert config.heading(2) == "Evaluación del segundo trimestre"
    assert [a.label for a in config.aspects] == [
        "Comportamiento",
        "Participación",
        "Esfuerzo",
        "Uso de inglés en clase",
    ]
    assert [lvl.label for lvl in config.levels] == [
        "Excelente",
        "Muy bien",
        "Bien",
        "Necesita mejorar",
    ]
    assert config.band_range("needs_improvement") == (0, 45)
    assert config.band_range("good") == (46, 59)
    assert config.band_range("very_good") == (60, 79)
    assert config.band_range("excellent") == (80, 100)
    assert all("{nombre}" in b.default_comment for b in config.comment_bands)


def test_default_comments_must_respect_the_length_limit(raw_config: dict[str, Any]) -> None:
    raw = copy.deepcopy(raw_config)
    raw["comment_max_length"] = 100
    with pytest.raises(ValidationError, match="comment_max_length"):
        AppConfig.model_validate(raw)


def test_bands_must_ascend(raw_config: dict[str, Any]) -> None:
    raw = copy.deepcopy(raw_config)
    raw["comment_bands"][2]["min_grade"] = 40  # Muy bien starting below Bien (46)
    with pytest.raises(ValidationError, match="ascending"):
        AppConfig.model_validate(raw)


def test_first_band_must_start_at_zero(raw_config: dict[str, Any]) -> None:
    raw = copy.deepcopy(raw_config)
    raw["comment_bands"][0]["min_grade"] = 10
    with pytest.raises(ValidationError, match="first band must start at 0"):
        AppConfig.model_validate(raw)


def test_band_with_unknown_level_is_rejected(raw_config: dict[str, Any]) -> None:
    raw = copy.deepcopy(raw_config)
    raw["comment_bands"][1]["level"] = "superb"
    with pytest.raises(ValidationError, match="unknown levels: superb"):
        AppConfig.model_validate(raw)


def test_level_with_unknown_colour_is_rejected(raw_config: dict[str, Any]) -> None:
    raw = copy.deepcopy(raw_config)
    raw["levels"][0]["color"] = "purple"
    with pytest.raises(ValidationError, match="unknown colour"):
        AppConfig.model_validate(raw)


def test_duplicate_aspects_are_rejected(raw_config: dict[str, Any]) -> None:
    raw = copy.deepcopy(raw_config)
    raw["aspects"].append(raw["aspects"][0])
    with pytest.raises(ValidationError, match="duplicate aspect keys"):
        AppConfig.model_validate(raw)


def test_exactly_three_terms(raw_config: dict[str, Any]) -> None:
    raw = copy.deepcopy(raw_config)
    raw["terms"] = raw["terms"][:2]
    with pytest.raises(ValidationError):
        AppConfig.model_validate(raw)


def test_improvement_areas() -> None:
    config = load_config(CONFIG_PATH)
    assert [a.label for a in config.improvement_areas] == [
        "Speaking",
        "Reading",
        "Writing",
        "Vocabulary",
        "Grammar",
        "Repaso en casa",
    ]
    assert config.texts.labels.improvement_areas == "ASPECTOS A SEGUIR MEJORANDO"


def test_duplicate_improvement_areas_are_rejected(raw_config: dict[str, Any]) -> None:
    raw = copy.deepcopy(raw_config)
    raw["improvement_areas"].append(raw["improvement_areas"][0])
    with pytest.raises(ValidationError, match="duplicate improvement area keys"):
        AppConfig.model_validate(raw)


def test_level_colours_are_all_different() -> None:
    config = load_config(CONFIG_PATH)
    colours = [config.level_color(lvl.key).lower() for lvl in config.levels]
    assert len(set(colours)) == len(colours)
    assert config.level_color("excellent").lower() == "#00692e"
    assert config.level_color("very_good").lower() == "#9acd32"
    # The brand green (header, buttons) is unchanged.
    assert config.colors.green_dark.lower() == "#008f39"


def test_terms_have_plain_text_file_labels() -> None:
    config = load_config(CONFIG_PATH)
    assert [t.file_label for t in config.terms] == [
        "primer trimestre",
        "segundo trimestre",
        "tercer trimestre",
    ]


# -- Readable errors for a bad config.json -------------------------------------


def write_config(tmp_path: Path, raw: dict[str, Any]) -> Path:
    path = tmp_path / "config.json"
    path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    return path


def test_missing_file_is_a_config_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="file not found"):
        load_config(tmp_path / "nope.json")


def test_invalid_json_names_the_line(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text('{\n  "colors": {,\n}', encoding="utf-8")
    with pytest.raises(ConfigError, match=r"invalid JSON at line 2, column"):
        load_config(path)


def test_missing_field_names_its_location(tmp_path: Path, raw_config: dict[str, Any]) -> None:
    raw = copy.deepcopy(raw_config)
    del raw["texts"]["labels"]["final_grade"]
    raw["comment_bands"][2]["min_grade"] = "lots"
    with pytest.raises(ConfigError) as info:
        load_config(write_config(tmp_path, raw))
    assert info.value.problems == [
        "comment_bands[2].min_grade: Input should be a valid integer, "
        "unable to parse string as an integer",
        "texts.labels.final_grade: Field required",
    ]


def test_whole_file_check_is_one_short_line(tmp_path: Path, raw_config: dict[str, Any]) -> None:
    raw = copy.deepcopy(raw_config)
    raw["comment_max_length"] = 500
    with pytest.raises(ConfigError) as info:
        load_config(write_config(tmp_path, raw))
    assert str(info.value).splitlines() == [
        f"Error in {tmp_path / 'config.json'}:",
        "  - default comments longer than comment_max_length: needs_improvement",
    ]


def test_startup_prints_the_error_and_exits(
    tmp_path: Path,
    raw_config: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    raw = copy.deepcopy(raw_config)
    raw["comment_max_length"] = 500
    monkeypatch.setenv("REPORT_GENERATOR_CONFIG_PATH", str(write_config(tmp_path, raw)))
    monkeypatch.setenv("REPORT_GENERATOR_DATABASE_PATH", str(tmp_path / "app.db"))

    def must_not_run(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("the server/browser must not start with a bad config")

    monkeypatch.setattr(entry.uvicorn, "run", must_not_run)
    monkeypatch.setattr(entry.webbrowser, "open", must_not_run)
    with pytest.raises(SystemExit) as info:
        entry.main()
    assert info.value.code == 1
    err = capsys.readouterr().err
    assert err.startswith("Error in ")
    assert "comment_max_length" in err
    assert "Traceback" not in err


def test_with_band_minimums_moves_only_the_given_bands() -> None:
    config = load_config(PROJECT_ROOT / "config" / "config.json")
    moved = config.with_band_minimums({"good": 50, "excellent": 95})
    assert [b.min_grade for b in moved.comment_bands] == [0, 50, 60, 95]
    assert moved.band_range("good") == (50, 59)
    assert moved.band_range("excellent") == (95, 100)
    assert [b.min_grade for b in config.comment_bands] == [0, 46, 60, 80]  # original untouched
    assert config.with_band_minimums({}) is config
