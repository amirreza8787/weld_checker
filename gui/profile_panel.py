"""Left panel: searchable list of profiles with thumbnails."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon, QImageReader, QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout, QInputDialog, QLineEdit, QListWidget, QListWidgetItem,
    QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from core.profile_store import ProfileStore
from core.reference_profile import ProfileError


def thumbnail(path) -> QIcon:
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    size = reader.size()
    if size.isValid():  # decode small: fast even with large photos
        reader.setScaledSize(size.scaled(96, 96, Qt.AspectRatioMode.KeepAspectRatio))
    return QIcon(QPixmap.fromImage(reader.read()))


class ProfilePanel(QWidget):
    open_requested = Signal(str)          # profile name
    renamed = Signal(str, str)            # old, new
    deleted = Signal(str)

    def __init__(self, store: ProfileStore) -> None:
        super().__init__()
        self.store = store
        self.search = QLineEdit(placeholderText="Search profiles (Ctrl+F), Enter opens")
        self.search.textChanged.connect(self.filter)
        self.search.returnPressed.connect(self.open_first)
        self.list = QListWidget()
        self.list.setIconSize(QSize(64, 64))
        self.list.itemActivated.connect(lambda item: self.open_requested.emit(self.name_of(item)))

        layout = QVBoxLayout(self)
        layout.addWidget(self.search)
        layout.addWidget(self.list)
        row = QHBoxLayout()
        for text, slot in (("Rename", self.rename), ("Duplicate", self.duplicate),
                           ("Delete", self.delete)):
            button = QPushButton(text)
            button.clicked.connect(slot)
            row.addWidget(button)
        layout.addLayout(row)
        self.refresh()

    @staticmethod
    def name_of(item: QListWidgetItem) -> str:
        return item.data(Qt.ItemDataRole.UserRole)

    def refresh(self) -> None:
        self.list.clear()
        for info in self.store.list():
            item = QListWidgetItem(thumbnail(info.image), f"{info.name}\n{info.points} points")
            item.setData(Qt.ItemDataRole.UserRole, info.name)
            self.list.addItem(item)
        self.filter(self.search.text())

    def filter(self, text: str) -> None:
        for row in range(self.list.count()):
            item = self.list.item(row)
            item.setHidden(text.strip().lower() not in self.name_of(item).lower())

    def open_first(self) -> None:
        for row in range(self.list.count()):
            item = self.list.item(row)
            if not item.isHidden():
                self.open_requested.emit(self.name_of(item))
                return

    def selected(self) -> str | None:
        item = self.list.currentItem()
        return self.name_of(item) if item and not item.isHidden() else None

    def _run(self, action) -> None:
        try:
            action()
        except (ProfileError, OSError) as exc:
            QMessageBox.warning(self, "Profiles", str(exc))
        self.refresh()

    def rename(self) -> None:
        old = self.selected()
        if not old:
            return
        new, ok = QInputDialog.getText(self, "Rename", "New name:", text=old)
        if ok and new.strip() != old:
            def action() -> None:
                self.renamed.emit(old, self.store.rename(old, new).name)
            self._run(action)

    def duplicate(self) -> None:
        name = self.selected()
        if not name:
            return
        new, ok = QInputDialog.getText(self, "Duplicate", "Name of the copy:", text=f"{name} copy")
        if ok:
            self._run(lambda: self.store.duplicate(name, new))

    def delete(self) -> None:
        name = self.selected()
        if name and QMessageBox.question(
                self, "Delete", f"Move '{name}' to profiles/_trash?"
        ) == QMessageBox.StandardButton.Yes:
            def action() -> None:
                self.store.delete(name)
                self.deleted.emit(name)
            self._run(action)
