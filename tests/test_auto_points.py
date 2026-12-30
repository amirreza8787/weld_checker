"""Synthetic images only: this proves the code path, not accuracy on real parts."""
import cv2 as cv
import numpy as np
import pytest

from core.auto_points import AutoPointError, extract_points
from core.image_io import ImageError, load_image
from utils.config_manager import DEFAULTS

REG = DEFAULTS["registration"]


def make_part():
    rng = np.random.default_rng(1)
    image = np.full((600, 800, 3), 150, np.uint8)
    for _ in range(250):
        x, y = int(rng.integers(20, 760)), int(rng.integers(20, 560))
        shade = int(rng.integers(40, 230))
        cv.rectangle(image, (x, y), (x + int(rng.integers(8, 35)), y + int(rng.integers(8, 35))),
                     (shade,) * 3, -1)
    return image


def test_marks_are_mapped_onto_a_shifted_clean_image():
    clean = make_part()
    marked = clean.copy()
    cv.circle(marked, (200, 150), 8, (0, 0, 255), -1)
    cv.circle(marked, (500, 400), 8, (255, 0, 0), -1)
    shift = np.float32([[1, 0, 12], [0, 1, -7]])
    moved = cv.warpAffine(clean, shift, (800, 600), borderValue=(150, 150, 150))
    points = extract_points(marked, moved, REG)
    assert [p[0] for p in points] == ["RCS", "WELD"]
    for (_, x, y), (ex, ey) in zip(points, [(212, 143), (512, 393)]):
        assert abs(x - ex) <= 3 and abs(y - ey) <= 3


def test_colour_already_on_the_part_is_not_a_mark():
    clean = make_part()
    cv.circle(clean, (300, 300), 10, (0, 0, 255), -1)
    with pytest.raises(AutoPointError):
        extract_points(clean.copy(), clean, REG)


def test_unrelated_images_are_refused():
    marked = make_part()
    cv.circle(marked, (200, 150), 8, (0, 0, 255), -1)
    with pytest.raises(AutoPointError):
        extract_points(marked, np.full((600, 800, 3), 150, np.uint8), REG)


def test_invalid_file_and_non_english_path(tmp_path):
    bad = tmp_path / "bad.jpg"
    bad.write_bytes(b"not an image")
    with pytest.raises(ImageError):
        load_image(bad)
    path = tmp_path / "عکس.png"
    path.write_bytes(cv.imencode(".png", make_part())[1].tobytes())
    assert load_image(path).shape == (600, 800, 3)
