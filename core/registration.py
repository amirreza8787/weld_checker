"""Align a new photo to the profile's reference image, and refuse when unsure."""
from __future__ import annotations

from dataclasses import dataclass

import cv2 as cv
import numpy as np


@dataclass
class Registration:
    ok: bool
    reason: str = ""
    matches: int = 0
    inliers: int = 0
    error: float | None = None    # median reprojection error, pixels
    quality: float | None = None  # correlation with the reference, -1..1
    aligned: np.ndarray | None = None
    valid: np.ndarray | None = None  # 255 where the aligned image holds real photo pixels


def register(reference: np.ndarray, photo: np.ndarray, cfg: dict) -> Registration:
    orb = cv.ORB_create(nfeatures=cfg["max_features"])
    gray_ref = cv.cvtColor(reference, cv.COLOR_BGR2GRAY)
    gray_new = cv.cvtColor(photo, cv.COLOR_BGR2GRAY)
    keys_new, desc_new = orb.detectAndCompute(gray_new, None)
    keys_ref, desc_ref = orb.detectAndCompute(gray_ref, None)
    if desc_new is None or desc_ref is None:
        return Registration(False, "no visual features in the photo")

    pairs = cv.BFMatcher(cv.NORM_HAMMING).knnMatch(desc_new, desc_ref, k=2)
    good = [p[0] for p in pairs
            if len(p) == 2 and p[0].distance < cfg["ratio_threshold"] * p[1].distance]
    result = Registration(False, matches=len(good))
    if len(good) < cfg["min_matches"]:
        result.reason = f"too few matches ({len(good)})"
        return result

    src = np.float32([keys_new[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
    dst = np.float32([keys_ref[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
    matrix, mask = cv.findHomography(src, dst, cv.RANSAC, cfg["ransac_threshold"])
    if matrix is None:
        result.reason = "no transformation found"
        return result
    inlier = mask.ravel().astype(bool)
    result.inliers = int(inlier.sum())
    if result.inliers < cfg["min_inliers"]:
        result.reason = f"too few inliers ({result.inliers})"
        return result
    distance = np.linalg.norm(cv.perspectiveTransform(src[inlier], matrix) - dst[inlier], axis=2)
    result.error = round(float(np.median(distance)), 3)
    if result.error > cfg["max_reprojection_error"]:
        result.reason = f"reprojection error {result.error}px"
        return result

    # Distortion: the photo outline must stay convex and keep a plausible size.
    h, w = gray_new.shape
    ref_h, ref_w = gray_ref.shape
    corners = np.float32([[0, 0], [w, 0], [w, h], [0, h]]).reshape(-1, 1, 2)
    outline = cv.perspectiveTransform(corners, matrix)
    scale = (abs(cv.contourArea(outline)) / (w * h)) ** 0.5
    expected = ((ref_w * ref_h) / (w * h)) ** 0.5  # allows a different photo resolution
    limit = cfg["max_scale_change"]
    if not cv.isContourConvex(outline) or not 1 / limit <= scale / expected <= limit:
        result.reason = "geometric distortion is too large"
        return result

    aligned = cv.warpPerspective(photo, matrix, (ref_w, ref_h))
    valid = cv.warpPerspective(np.full((h, w), 255, np.uint8), matrix, (ref_w, ref_h),
                               flags=cv.INTER_NEAREST)
    inside = valid > 0
    if inside.mean() < 0.6:
        result.reason = "less than 60% of the reference is visible"
        return result
    a = cv.GaussianBlur(cv.cvtColor(aligned, cv.COLOR_BGR2GRAY), (5, 5), 0)[inside].astype(float)
    b = cv.GaussianBlur(gray_ref, (5, 5), 0)[inside].astype(float)
    if a.std() < 1 or b.std() < 1:
        result.reason = "image has no contrast"
        return result
    result.quality = round(float(np.corrcoef(a, b)[0, 1]), 3)
    if result.quality < cfg["min_quality"]:
        result.reason = f"poor alignment quality ({result.quality})"
        return result
    # A blurred photo cannot show whether a weld exists. Compare detail with the reference.
    detail = cv.Laplacian(cv.cvtColor(aligned, cv.COLOR_BGR2GRAY), cv.CV_64F)[inside].var()
    expected_detail = cv.Laplacian(gray_ref, cv.CV_64F)[inside].var()
    if expected_detail > 0 and detail / expected_detail < cfg["min_sharpness_ratio"]:
        result.reason = "photo is too blurry"
        return result
    result.ok, result.aligned, result.valid = True, aligned, valid
    return result
