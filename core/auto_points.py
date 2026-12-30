"""Automatic mode: read red (RCS) / blue (WELD) marks and map them onto the clean image."""
from __future__ import annotations

import cv2 as cv
import numpy as np


class AutoPointError(ValueError):
    """Points could not be extracted reliably."""


def _color_masks(image: np.ndarray) -> dict[str, np.ndarray]:
    hsv = cv.cvtColor(image, cv.COLOR_BGR2HSV)
    red = cv.inRange(hsv, (0, 150, 80), (10, 255, 255)) | cv.inRange(hsv, (170, 150, 80), (179, 255, 255))
    blue = cv.inRange(hsv, (100, 150, 80), (135, 255, 255))
    return {"RCS": red, "WELD": blue}


def _marked_to_clean(marked: np.ndarray, clean: np.ndarray, reg: dict, ignore: np.ndarray) -> np.ndarray:
    """Homography from marked-image coordinates to clean-image coordinates."""
    orb = cv.ORB_create(nfeatures=reg["max_features"])
    gray_m = cv.cvtColor(marked, cv.COLOR_BGR2GRAY)
    gray_c = cv.cvtColor(clean, cv.COLOR_BGR2GRAY)
    keys_m, desc_m = orb.detectAndCompute(gray_m, cv.bitwise_not(ignore))
    keys_c, desc_c = orb.detectAndCompute(gray_c, None)
    if desc_m is None or desc_c is None:
        raise AutoPointError("no visual features found; are these photos of the same part?")
    pairs = cv.BFMatcher(cv.NORM_HAMMING).knnMatch(desc_m, desc_c, k=2)
    good = [p[0] for p in pairs
            if len(p) == 2 and p[0].distance < reg["ratio_threshold"] * p[1].distance]
    if len(good) < reg["min_matches"]:
        raise AutoPointError(f"only {len(good)} matches between the two images")
    src = np.float32([keys_m[m.queryIdx].pt for m in good])
    dst = np.float32([keys_c[m.trainIdx].pt for m in good])
    matrix, inliers = cv.findHomography(src, dst, cv.RANSAC, reg["ransac_threshold"])
    if matrix is None or int(inliers.sum()) < reg["min_inliers"]:
        raise AutoPointError("could not align the marked image with the clean image")
    return matrix


def extract_points(marked: np.ndarray, clean: np.ndarray, reg: dict) -> list[tuple[str, int, int]]:
    """Return [(type, x, y)] in clean-image pixel coordinates, top-to-bottom."""
    masks = _color_masks(marked)
    ignore = cv.dilate(masks["RCS"] | masks["WELD"], np.ones((7, 7), np.uint8))
    matrix = _marked_to_clean(marked, clean, reg, ignore)

    # Colour that also exists on the clean part is not a mark: require a visible difference.
    size = (marked.shape[1], marked.shape[0])
    warped = cv.warpPerspective(clean, np.linalg.inv(matrix), size)
    changed = (cv.absdiff(marked, warped).max(axis=2) > 60).astype(np.uint8) * 255

    height, width = clean.shape[:2]
    max_area = 0.02 * marked.shape[0] * marked.shape[1]
    points = []
    for kind, mask in masks.items():
        mask = cv.morphologyEx(mask & changed, cv.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        contours, _ = cv.findContours(mask, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            x, y, w, h = cv.boundingRect(contour)
            if w < 3 or h < 3 or w * h > max_area:
                continue  # noise, or something far bigger than a mark
            centre = np.float32([[[x + (w - 1) / 2, y + (h - 1) / 2]]])
            cx, cy = cv.perspectiveTransform(centre, matrix)[0, 0]
            if 0 <= round(float(cx)) < width and 0 <= round(float(cy)) < height:
                points.append((kind, round(float(cx)), round(float(cy))))
    if not points:
        raise AutoPointError("no red or blue marks were found")
    return sorted(points, key=lambda p: (p[0], p[2], p[1]))
