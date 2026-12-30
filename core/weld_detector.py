"""Judge one point by comparing it with the same place on the healthy reference."""
from __future__ import annotations

from dataclasses import asdict, dataclass

import cv2 as cv
import numpy as np

from core.reference_profile import Point


@dataclass
class PointResult:
    id: str
    type: str
    status: str  # PRESENT / MISSING / REVIEW
    score: float | None
    x: int
    y: int
    radius: int
    found_x: int | None = None
    found_y: int | None = None
    note: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def _dark_fraction(patch: np.ndarray, mask: np.ndarray) -> float:
    values = patch[mask].astype(float)
    return float((values < np.median(values) - max(values.std(), 10)).mean())


def inspect_point(reference: np.ndarray, aligned: np.ndarray, valid: np.ndarray,
                  point: Point, shape: str, cfg: dict) -> PointResult:
    """reference and aligned are grayscale images of identical size."""
    def result(status, score=None, found=(None, None), note=""):
        return PointResult(point.id, point.type, status, score, point.x, point.y,
                           point.radius, found[0], found[1], note)

    r = point.radius
    slack = max(3, r // 2)  # tolerate small registration error
    reach = r + slack
    height, width = reference.shape
    x, y = point.x, point.y
    if x - reach < 0 or y - reach < 0 or x + reach >= width or y + reach >= height:
        return result("REVIEW", note="search region leaves the image")
    if not valid[y - reach:y + reach + 1, x - reach:x + reach + 1].all():
        return result("REVIEW", note="search region is not visible in the photo")

    template = reference[y - r:y + r + 1, x - r:x + r + 1]
    window = aligned[y - reach:y + reach + 1, x - reach:x + reach + 1]
    mask = np.ones(template.shape, bool)
    if shape == "circle":
        yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
        mask = xx ** 2 + yy ** 2 <= r ** 2
    if template[mask].std() < 8:
        return result("REVIEW", note="reference region has no texture; check point and radius")

    response = np.nan_to_num(cv.matchTemplate(window, template, cv.TM_CCOEFF_NORMED),
                             nan=0.0, posinf=0.0, neginf=0.0)
    _, _, _, (dx, dy) = cv.minMaxLoc(response)
    patch = window[dy:dy + 2 * r + 1, dx:dx + 2 * r + 1]
    found = (x - slack + dx, y - slack + dy)
    if (patch[mask] >= 250).mean() > 0.3:
        return result("REVIEW", found=found, note="strong reflection")

    a, b = patch[mask].astype(float), template[mask].astype(float)
    similarity = 0.0 if a.std() < 1 else max(0.0, float(np.corrcoef(a, b)[0, 1]))
    # The weld sits at the centre; unchanged surroundings must not hide its absence.
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    core = xx ** 2 + yy ** 2 <= max(3, round(0.75 * r)) ** 2
    a, b = patch[core].astype(float), template[core].astype(float)
    if b.std() >= 8:
        inner = 0.0 if a.std() < 1 else max(0.0, float(np.corrcoef(a, b)[0, 1]))
        similarity = min(similarity, inner)
    dark_ref, dark_new = _dark_fraction(template, mask), _dark_fraction(patch, mask)
    biggest = max(dark_ref, dark_new)
    area = 1.0 if biggest == 0 else min(dark_ref, dark_new) / biggest
    score = round(0.7 * similarity + 0.3 * area * (similarity > 0.2), 3)

    if score >= cfg["present_threshold"]:
        return result("PRESENT", score, found)
    if score <= cfg["missing_threshold"]:
        return result("MISSING", score, found)
    return result("REVIEW", score, found, "uncertain match")
