"""Write one folder per inspection; earlier results are never overwritten."""
from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path

import cv2 as cv
import numpy as np

COLORS = {"PRESENT": (60, 180, 60), "MISSING": (40, 40, 230), "REVIEW": (0, 200, 255)}


def new_folder(root: str | Path) -> Path:
    folder = Path(root) / "inspections" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True, exist_ok=False)
    return folder


def write_image(path: Path, image: np.ndarray) -> None:
    ok, data = cv.imencode(path.suffix, image)
    if not ok:
        raise OSError(f"cannot encode {path.name}")
    path.write_bytes(data.tobytes())


def annotate(image: np.ndarray, points: list, verdict: str) -> np.ndarray:
    canvas = image.copy()
    scale = max(0.4, image.shape[1] / 2000)
    thick = max(1, round(scale * 2))
    for p in points:
        color = COLORS[p.status]
        cv.rectangle(canvas, (p.x - p.radius, p.y - p.radius),
                     (p.x + p.radius, p.y + p.radius), color, thick)
        if p.found_x is not None:
            cv.drawMarker(canvas, (p.found_x, p.found_y), color, cv.MARKER_CROSS,
                          max(5, p.radius), thick)
        text = p.id if p.score is None else f"{p.id} {p.score:.2f}"
        cv.putText(canvas, text, (p.x + p.radius + 2, p.y - 2),
                   cv.FONT_HERSHEY_SIMPLEX, scale * 0.8, color, thick, cv.LINE_AA)
    cv.putText(canvas, verdict, (10, int(45 * scale) + 10), cv.FONT_HERSHEY_SIMPLEX,
               scale * 1.8, COLORS.get({"PASS": "PRESENT", "FAIL": "MISSING"}.get(verdict, "REVIEW")),
               thick * 2, cv.LINE_AA)
    return canvas


def write_reports(folder: Path, report: dict, cfg: dict) -> None:
    if cfg["save_json_report"]:
        (folder / "report.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    if cfg["save_csv_report"]:
        fields = ["inspection_id", "profile", "input_file", "overall", "id", "type",
                  "status", "score", "x", "y", "radius", "found_x", "found_y", "note"]
        with open(folder / "report.csv", "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            head = {k: report[k] for k in fields[:4]}
            for point in report["points"]:
                writer.writerow({**head, **point})
