"""profile + photo -> verdict and report files. No GUI code."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import cv2 as cv

from core.image_io import load_image
from core.reference_profile import load_profile
from core.registration import register
from core.result_engine import decide, summarize
from core.weld_detector import PointResult, inspect_point
from utils.report_generator import annotate, new_folder, write_image, write_reports


def inspect(profile_dir: str | Path, photo_path: str | Path, config: dict,
            output_root: str | Path) -> tuple[dict, Path]:
    """Return (report, folder that holds the result files)."""
    profile, reference_path = load_profile(profile_dir)
    reference, photo = load_image(reference_path), load_image(photo_path)
    active = [p for p in profile.points if p.enabled]
    reg = register(reference, photo, config["registration"])

    if reg.ok:
        gray_ref = cv.cvtColor(reference, cv.COLOR_BGR2GRAY)
        gray_new = cv.cvtColor(reg.aligned, cv.COLOR_BGR2GRAY)
        if config["detection"]["blur_enabled"]:
            kernel = (config["preprocessing"]["blur_kernel"],) * 2
            gray_ref = cv.GaussianBlur(gray_ref, kernel, 0)
            gray_new = cv.GaussianBlur(gray_new, kernel, 0)
        results = [inspect_point(gray_ref, gray_new, reg.valid, p, config["roi"]["shape"],
                                 config["detection"]) for p in active]
    else:
        results = [PointResult(p.id, p.type, "REVIEW", None, p.x, p.y, p.radius,
                               note="not inspected: alignment failed") for p in active]
    verdict = decide(reg.ok, results)

    folder = new_folder(output_root)
    if reg.ok:
        write_image(folder / "aligned_input.jpg", reg.aligned)
        write_image(folder / "overlay.jpg", cv.addWeighted(reference, 0.5, reg.aligned, 0.5, 0))
    if config["output"]["save_annotated_image"]:
        # Without alignment the point positions mean nothing on the photo, so draw none.
        picture = annotate(reg.aligned, results, verdict) if reg.ok else annotate(photo, [], verdict)
        write_image(folder / "annotated.jpg", picture)

    report = {
        "inspection_id": folder.name,
        "datetime": datetime.now().astimezone().isoformat(timespec="seconds"),
        "profile": Path(profile_dir).name,
        "input_file": Path(photo_path).name,
        "resolution": [photo.shape[1], photo.shape[0]],
        "registration": {"ok": reg.ok, "reason": reg.reason, "matches": reg.matches,
                         "inliers": reg.inliers, "reprojection_error": reg.error,
                         "quality": reg.quality},
        "statistics": summarize(results),
        "overall": verdict,
        "points": [p.to_dict() for p in results],
    }
    write_reports(folder, report, config["output"])
    return report, folder
