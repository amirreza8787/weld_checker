import copy

import pytest

from utils.config_manager import DEFAULTS, ConfigError, load_config, save_config, validate


def test_missing_file_gives_defaults(tmp_path):
    assert load_config(tmp_path / "nope.json") == DEFAULTS


def test_partial_config_keeps_other_defaults():
    config = validate({"roi": {"search_radius": {"RCS": 15}}})
    assert config["roi"]["search_radius"] == {"RCS": 15, "WELD": 10}
    assert config["registration"] == DEFAULTS["registration"]


@pytest.mark.parametrize("bad", [
    {"registration": {"ratio_threshold": 2}},
    {"registration": {"max_features": "5000"}},
    {"registration": {"max_featurs": 5000}},
    {"roi": {"shape": "triangle"}},
    {"roi": {"search_radius": {"WELD": 0}}},
    {"preprocessing": {"blur_kernel": 4}},
    {"detection": {"missing_threshold": 0.9}},
    {"output": {"save_csv_report": 1}},
])
def test_invalid_values_are_rejected(bad):
    with pytest.raises(ConfigError):
        validate(bad)


def test_broken_json_raises(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(path)


def test_save_then_load_round_trip(tmp_path):
    config = copy.deepcopy(DEFAULTS)
    config["roi"]["shape"] = "circle"
    save_config(config, tmp_path / "config.json")
    assert load_config(tmp_path / "config.json") == config
