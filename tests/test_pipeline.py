"""Synthetic parts only: proves behaviour, NOT accuracy on real welds."""
import cv2 as cv
import numpy as np
import pytest

from core.inspection_pipeline import inspect
from core.reference_profile import Profile, save_profile
from core.result_engine import decide
from utils.config_manager import DEFAULTS

WELDS = [(200, 180), (420, 300), (600, 420)]


def make_part(welds=WELDS):
    rng = np.random.default_rng(1)
    image = np.full((600, 800, 3), 150, np.uint8)
    for _ in range(250):
        x, y = int(rng.integers(20, 760)), int(rng.integers(20, 560))
        if any(abs(x - wx) < 60 and abs(y - wy) < 60 for wx, wy in WELDS):
            continue
        cv.rectangle(image, (x, y), (x + int(rng.integers(8, 35)), y + int(rng.integers(8, 35))),
                     (int(rng.integers(40, 230)),) * 3, -1)
    for x, y in welds:
        cv.circle(image, (x, y), 7, (40, 40, 40), -1)
        cv.circle(image, (x + 3, y - 2), 3, (100, 100, 100), -1)
    return image


def moved(image):
    matrix = cv.getRotationMatrix2D((400, 300), 2.0, 1.0)
    matrix[:, 2] += (9, -6)
    return cv.warpAffine(image, matrix, (800, 600), borderValue=(150, 150, 150))


@pytest.fixture
def run(tmp_path):
    reference = tmp_path / "ref.png"
    cv.imwrite(str(reference), make_part())
    profile = Profile(800, 600)
    for x, y in WELDS:
        profile.add("WELD", x, y, 14)
    save_profile(profile, tmp_path / "part", reference)

    def _run(image):
        photo = tmp_path / "photo.png"
        cv.imwrite(str(photo), image)
        return inspect(tmp_path / "part", photo, DEFAULTS, tmp_path / "out")
    return _run


def test_healthy_moved_part_passes(run):
    report, folder = run(moved(make_part()))
    assert report["overall"] == "PASS", report
    for name in ("aligned_input.jpg", "overlay.jpg", "annotated.jpg", "report.json", "report.csv"):
        assert (folder / name).is_file()


def test_missing_weld_fails(run):
    report, _ = run(moved(make_part(WELDS[:1] + WELDS[2:])))
    assert report["overall"] == "FAIL", report
    assert [p["status"] for p in report["points"]] == ["PRESENT", "MISSING", "PRESENT"]


def test_unrelated_photo_is_review_and_never_pass(run):
    report, folder = run(np.full((600, 800, 3), 150, np.uint8))
    assert report["overall"] == "REVIEW" and not report["registration"]["ok"]
    assert not (folder / "aligned_input.jpg").exists()


def test_blurry_photo_is_review(run):
    report, _ = run(cv.GaussianBlur(make_part(), (31, 31), 0))
    assert report["overall"] == "REVIEW"
    assert {p["status"] for p in report["points"]} == {"REVIEW"}


def test_results_are_not_overwritten(run):
    assert run(make_part())[1] != run(make_part())[1]


def test_no_points_is_never_pass():
    assert decide(True, []) == "REVIEW"
