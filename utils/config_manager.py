"""Load, validate and save config.json. Defaults live here, in one place."""
from __future__ import annotations

import copy
import json
from pathlib import Path

DEFAULTS: dict = {
    "paths": {
        "stencil": "assets/Stencil.jpg",
        "weld_sample": "assets/WeldSample.jpg",
        "points": "points.json",
        "input_dir": "input",
        "output_dir": "output",
    },
    "preprocessing": {"normalize_contrast": False, "denoise": False, "blur_kernel": 3},
    "registration": {
        "method": "ORB",
        "max_features": 5000,
        "ratio_threshold": 0.75,
        "ransac_threshold": 5.0,
        "min_matches": 20,
        "min_inliers": 20,
        "max_reprojection_error": 3.0,  # pixels
        "max_scale_change": 2.0,
        "min_quality": 0.5,             # similarity of aligned photo and reference
        "min_sharpness_ratio": 0.15,    # photo detail / reference detail
    },
    "roi": {"shape": "square", "search_radius": {"RCS": 10, "WELD": 10}},
    "detection": {
        "method": "classical_cv",
        "blur_enabled": True,
        "present_threshold": 0.75,   # score >= this -> PRESENT
        "missing_threshold": 0.35,   # score <= this -> MISSING, in between -> REVIEW
    },
    "output": {
        "save_annotated_image": True,
        "save_json_report": True,
        "save_csv_report": True,
    },
}

# (section, key) -> (min, max) for numeric values
RANGES = {
    ("preprocessing", "blur_kernel"): (1, 31),
    ("registration", "max_features"): (100, 50000),
    ("registration", "ratio_threshold"): (0.1, 1.0),
    ("registration", "ransac_threshold"): (0.1, 50.0),
    ("registration", "min_matches"): (4, 10000),
    ("registration", "min_inliers"): (4, 10000),
    ("registration", "max_reprojection_error"): (0.1, 50.0),
    ("registration", "max_scale_change"): (1.0, 10.0),
    ("registration", "min_quality"): (0.0, 1.0),
    ("registration", "min_sharpness_ratio"): (0.0, 1.0),
    ("detection", "present_threshold"): (0.0, 1.0),
    ("detection", "missing_threshold"): (0.0, 1.0),
}
CHOICES = {
    ("registration", "method"): {"ORB"},
    ("roi", "shape"): {"square", "circle"},
    ("detection", "method"): {"classical_cv"},
}
MAX_RADIUS = 200


class ConfigError(ValueError):
    """Raised when config.json is unreadable or holds an invalid value."""


def _merge(default: dict, user: dict, prefix: str = "") -> dict:
    """Overlay user values on defaults; reject unknown keys and wrong types."""
    result = copy.deepcopy(default)
    for key, value in user.items():
        name = f"{prefix}{key}"
        if key not in default:
            raise ConfigError(f"unknown setting: {name}")
        expected = default[key]
        if isinstance(expected, dict):
            if not isinstance(value, dict):
                raise ConfigError(f"{name} must be an object")
            result[key] = _merge(expected, value, f"{name}.")
            continue
        if isinstance(expected, bool):
            ok = isinstance(value, bool)
        elif isinstance(expected, int):
            ok = isinstance(value, int) and not isinstance(value, bool)
        elif isinstance(expected, float):
            ok = isinstance(value, (int, float)) and not isinstance(value, bool)
        else:
            ok = isinstance(value, str)
        if not ok:
            raise ConfigError(f"{name} has the wrong type: {value!r}")
        result[key] = value
    return result


def validate(config: dict) -> dict:
    """Return a complete, validated copy of config (missing keys use defaults)."""
    if not isinstance(config, dict):
        raise ConfigError("config must be a JSON object")
    full = _merge(DEFAULTS, config)
    for (section, key), (low, high) in RANGES.items():
        if not low <= full[section][key] <= high:
            raise ConfigError(f"{section}.{key} must be between {low} and {high}")
    for (section, key), allowed in CHOICES.items():
        if full[section][key] not in allowed:
            raise ConfigError(f"{section}.{key} must be one of {sorted(allowed)}")
    for kind, radius in full["roi"]["search_radius"].items():
        if not 1 <= radius <= MAX_RADIUS:
            raise ConfigError(f"roi.search_radius.{kind} must be between 1 and {MAX_RADIUS}")
    if full["preprocessing"]["blur_kernel"] % 2 == 0:
        raise ConfigError("preprocessing.blur_kernel must be odd")
    if full["detection"]["missing_threshold"] >= full["detection"]["present_threshold"]:
        raise ConfigError("detection.missing_threshold must be below present_threshold")
    return full


def load_config(path: str | Path) -> dict:
    """Read config.json. A missing file gives the defaults; a broken one raises."""
    path = Path(path)
    if not path.exists():
        return copy.deepcopy(DEFAULTS)
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ConfigError(f"cannot read {path}: {exc}") from exc
    return validate(data)


def save_config(config: dict, path: str | Path) -> None:
    """Validate, then write atomically so a crash cannot leave half a file."""
    full = validate(config)
    path = Path(path)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(full, indent=2), encoding="utf-8")
    temp.replace(path)
