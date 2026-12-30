"""A reference profile = one clean healthy image + the points marked on it.

Stored as <folder>/reference.<ext> and <folder>/profile.json.
"""
from __future__ import annotations

import json
import shutil
from dataclasses import asdict, dataclass, field
from pathlib import Path

POINT_TYPES = ("RCS", "WELD")
PROFILE_FILE = "profile.json"


class ProfileError(ValueError):
    """Invalid point, name or unreadable profile."""


@dataclass
class Point:
    id: str
    type: str
    x: int
    y: int
    radius: int = 10
    enabled: bool = True


@dataclass
class Profile:
    width: int
    height: int
    points: list[Point] = field(default_factory=list)

    def check(self, p: Point) -> None:
        if p.type not in POINT_TYPES:
            raise ProfileError(f"{p.id}: unknown type {p.type!r}")
        if not (0 <= p.x < self.width and 0 <= p.y < self.height):
            raise ProfileError(f"{p.id}: ({p.x}, {p.y}) is outside the image")
        if p.radius < 1:
            raise ProfileError(f"{p.id}: radius must be at least 1")

    def next_id(self, kind: str) -> str:
        used = {p.id for p in self.points}
        number = 1
        while f"{kind}-{number:02d}" in used:
            number += 1
        return f"{kind}-{number:02d}"

    def add(self, kind: str, x: int, y: int, radius: int = 10) -> Point:
        point = Point(self.next_id(kind), kind, int(x), int(y), int(radius))
        self.check(point)
        self.points.append(point)
        return point

    def remove_near(self, x: float, y: float, max_distance: float) -> Point | None:
        """Remove the closest point within max_distance pixels, if any."""
        def distance(p: Point) -> float:
            return ((p.x - x) ** 2 + (p.y - y) ** 2) ** 0.5

        near = [p for p in self.points if distance(p) <= max_distance]
        if not near:
            return None
        closest = min(near, key=distance)
        self.points.remove(closest)
        return closest


def profile_folder(root: str | Path, name: str) -> Path:
    """Folder for a profile name, rejecting names Windows cannot store."""
    name = name.strip()
    if not name or name.endswith(".") or any(c in '\\/:*?"<>|' for c in name):
        raise ProfileError(f"invalid profile name: {name!r}")
    return Path(root) / name


def save_profile(profile: Profile, folder: str | Path, image_path: str | Path) -> Path:
    """Copy the reference image into folder and write profile.json."""
    folder, image_path = Path(folder), Path(image_path)
    for point in profile.points:
        profile.check(point)
    if not image_path.is_file():
        raise ProfileError(f"reference image not found: {image_path}")
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"reference{image_path.suffix.lower()}"
    if target.resolve() != image_path.resolve():
        shutil.copyfile(image_path, target)
    data = {
        "version": 1,
        "image": target.name,
        "width": profile.width,
        "height": profile.height,
        "points": [asdict(p) for p in profile.points],
    }
    temp = folder / "profile.tmp"
    temp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    temp.replace(folder / PROFILE_FILE)
    return folder / PROFILE_FILE


def load_profile(folder: str | Path) -> tuple[Profile, Path]:
    """Return (profile, reference image path)."""
    folder = Path(folder)
    try:
        data = json.loads((folder / PROFILE_FILE).read_text(encoding="utf-8"))
        profile = Profile(data["width"], data["height"], [Point(**p) for p in data["points"]])
        image = folder / data["image"]
        for point in profile.points:
            profile.check(point)
    except (OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise ProfileError(f"cannot load profile in {folder}: {exc}") from exc
    if len({p.id for p in profile.points}) != len(profile.points):
        raise ProfileError("point IDs are not unique")
    if not image.is_file():
        raise ProfileError(f"reference image not found: {image}")
    return profile, image
