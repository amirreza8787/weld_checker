"""Manage the profiles/ folder: list, rename, duplicate, delete, remember the last one."""
from __future__ import annotations

import json
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

from core.reference_profile import PROFILE_FILE, ProfileError, profile_folder

TRASH = "_trash"
STATE = "_state.json"


@dataclass
class ProfileInfo:
    name: str
    folder: Path
    image: Path
    points: int
    last_used: float


class ProfileStore:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)

    def _state(self) -> dict:
        try:
            data = json.loads((self.root / STATE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _write_state(self, state: dict) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / STATE).write_text(json.dumps(state), encoding="utf-8")

    def list(self) -> list[ProfileInfo]:
        """Most recently used first. Broken folders are skipped."""
        used = self._state()
        found = []
        for file in self.root.glob(f"*/{PROFILE_FILE}"):
            folder = file.parent
            if folder.name == TRASH:
                continue
            try:
                data = json.loads(file.read_text(encoding="utf-8"))
                info = ProfileInfo(folder.name, folder, folder / data["image"],
                                   len(data["points"]), float(used.get(folder.name, 0)))
            except (OSError, ValueError, KeyError, TypeError):
                continue
            found.append(info)
        return sorted(found, key=lambda i: (-i.last_used, i.name.lower()))

    def mark_used(self, name: str) -> None:
        state = self._state()
        state[name] = time.time()
        self._write_state(state)

    def last_used(self) -> ProfileInfo | None:
        items = self.list()
        return items[0] if items and items[0].last_used else None

    def _existing(self, name: str) -> Path:
        folder = profile_folder(self.root, name)
        if not (folder / PROFILE_FILE).is_file():
            raise ProfileError(f"profile not found: {name}")
        return folder

    def _free(self, name: str) -> Path:
        folder = profile_folder(self.root, name)
        if folder.name in (TRASH, STATE) or folder.exists():
            raise ProfileError(f"the name {name!r} is already taken")
        return folder

    def rename(self, old: str, new: str) -> Path:
        source, target = self._existing(old), self._free(new)
        source.rename(target)
        state = self._state()
        if old in state:
            state[target.name] = state.pop(old)
            self._write_state(state)
        return target

    def duplicate(self, name: str, new: str) -> Path:
        source, target = self._existing(name), self._free(new)
        shutil.copytree(source, target)
        return target

    def delete(self, name: str) -> Path:
        """Move to profiles/_trash so a mistake can be undone by hand."""
        source = self._existing(name)
        trash = self.root / TRASH
        trash.mkdir(exist_ok=True)
        target = trash / f"{source.name}-{time.time_ns()}"
        source.rename(target)
        state = self._state()
        state.pop(name, None)
        self._write_state(state)
        return target
