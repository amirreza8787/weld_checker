"""Window for defining RCS / WELD points: automatically from a marked image, or by clicking."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QDockWidget, QFileDialog, QGraphicsScene,
    QGraphicsView, QHeaderView, QInputDialog, QLabel, QMainWindow, QMessageBox, QSpinBox,
    QTableWidget, QTableWidgetItem, QToolBar,
)

from core.auto_points import AutoPointError, extract_points
from core.image_io import ImageError, load_image
from core.profile_store import ProfileStore
from core.reference_profile import (
    POINT_TYPES, PROFILE_FILE, Profile, ProfileError, load_profile, profile_folder, save_profile,
)
from gui.profile_panel import ProfilePanel

COLORS = {"RCS": QColor(230, 40, 40), "WELD": QColor(30, 110, 255)}
IMAGE_FILTER = "Images (*.jpg *.jpeg *.png *.bmp)"


class ImageCanvas(QGraphicsView):
    """Wheel: zoom. Drag: pan. Click: add. Right-click: delete."""

    added = Signal(QPointF)
    removed = Signal(QPointF)
    moved = Signal(str, QPointF)  # point id, new position

    def __init__(self) -> None:
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._press = None
        self._drag = None
        self.point_at = lambda where: None  # set by the editor

    def wheelEvent(self, event) -> None:
        factor = 1.25 if event.angleDelta().y() > 0 else 0.8
        self.scale(factor, factor)

    def mousePressEvent(self, event) -> None:
        self._press = event.position()
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag = self.point_at(self.mapToScene(event.position().toPoint()))
            if self._drag:
                return  # dragging a point, not panning
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        where = self.mapToScene(event.position().toPoint())
        clicked = (self._press is not None
                   and (event.position() - self._press).manhattanLength() <= 4)
        drag, self._drag = self._drag, None
        if drag:
            self.moved.emit(drag, where if not clicked else QPointF(-1, -1))
            return
        super().mouseReleaseEvent(event)
        if not clicked:
            return  # it was a pan, not a click
        if event.button() == Qt.MouseButton.LeftButton:
            self.added.emit(where)
        elif event.button() == Qt.MouseButton.RightButton:
            self.removed.emit(where)


class PointEditor(QMainWindow):
    def __init__(self, config: dict, profiles_dir: Path) -> None:
        super().__init__()
        self.setWindowTitle("Weld Checker - Point Editor")
        self.resize(1100, 750)
        self.config = config
        self.profiles_dir = Path(profiles_dir)
        self.profile: Profile | None = None
        self.image = None  # clean reference, BGR
        self.image_path: Path | None = None
        self.pixmap = QPixmap()
        self.dirty = False
        self.name: str | None = None  # profile currently open
        self.history: list = []
        self.future: list = []
        self.store = ProfileStore(self.profiles_dir)

        self.canvas = ImageCanvas()
        self.canvas.point_at = self.point_at
        self.canvas.moved.connect(self.move_point)
        self.canvas.added.connect(self.add_point)
        self.canvas.removed.connect(self.remove_point)
        self.setCentralWidget(self.canvas)

        bar = QToolBar()
        bar.setMovable(False)
        self.addToolBar(bar)
        bar.addAction("1. Healthy image", self.open_image)
        bar.addAction("2. Auto from marked image", self.auto_points)
        bar.addAction("3. Save", self.save)
        bar.addAction("Save as", self.save_as)
        bar.addSeparator()
        bar.addAction("Undo", self.undo)
        bar.addAction("Redo", self.redo)
        bar.addAction("Fit", self.fit)
        bar.addAction("Clear points", self.clear_points)
        bar.addSeparator()
        self.kind = QComboBox()
        self.kind.addItems(POINT_TYPES)
        bar.addWidget(QLabel(" Manual type: "))
        bar.addWidget(self.kind)
        self.radius = QSpinBox()
        self.radius.setRange(1, 200)
        self.radius.setValue(config["roi"]["search_radius"]["RCS"])
        self.kind.currentTextChanged.connect(
            lambda k: self.radius.setValue(config["roi"]["search_radius"][k]))
        bar.addWidget(QLabel(" Radius (px): "))
        bar.addWidget(self.radius)
        self.panel = ProfilePanel(self.store)
        self.panel.open_requested.connect(self.open_named)
        self.panel.renamed.connect(self.on_renamed)
        self.panel.deleted.connect(self.on_deleted)
        self.add_dock("Profiles", self.panel, Qt.DockWidgetArea.LeftDockWidgetArea)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["ID", "Radius", "Active"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked)
        self.table.itemChanged.connect(self.table_changed)
        self.table.itemSelectionChanged.connect(self.draw)
        self.add_dock("Points", self.table, Qt.DockWidgetArea.RightDockWidgetArea)

        for keys, slot in (
                (QKeySequence.StandardKey.Save, self.save),
                (QKeySequence.StandardKey.Undo, self.undo),
                (QKeySequence.StandardKey.Redo, self.redo),
                (QKeySequence.StandardKey.Delete, self.delete_selected),
                (QKeySequence.StandardKey.Find, self.panel.search.setFocus),
                ("F", self.fit),
                ("1", lambda: self.kind.setCurrentText("RCS")),
                ("2", lambda: self.kind.setCurrentText("WELD"))):
            QShortcut(QKeySequence(keys), self, activated=slot)

        self.statusBar().showMessage("Choose a profile, or start with a clean healthy image.")
        last = self.store.last_used()
        if last:
            self.open_named(last.name)

    def show_image(self, path: Path) -> bool:
        try:
            image = load_image(path)
        except ImageError as exc:
            QMessageBox.warning(self, "Image", str(exc))
            return False
        height, width = image.shape[:2]
        qimage = QImage(image.data, width, height, image.strides[0], QImage.Format.Format_BGR888)
        self.pixmap = QPixmap.fromImage(qimage)
        self.image, self.image_path = image, Path(path)
        return True

    def fit(self) -> None:
        self.canvas.resetTransform()
        self.canvas.fitInView(self.canvas.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def add_dock(self, title: str, widget, area) -> None:
        dock = QDockWidget(title)
        dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable)
        dock.setWidget(widget)
        self.addDockWidget(area, dock)

    def reset(self, profile: Profile, name: str | None) -> None:
        self.profile, self.name = profile, name
        self.history.clear()
        self.future.clear()
        self.dirty = False
        self.redraw()
        self.fit()
        self.setWindowTitle(f"Weld Checker - {name or 'new profile'}")

    def open_image(self) -> None:
        if not self.confirm_discard():
            return
        name, _ = QFileDialog.getOpenFileName(self, "Clean healthy image", "", IMAGE_FILTER)
        if name and self.show_image(Path(name)):
            self.reset(Profile(self.pixmap.width(), self.pixmap.height()), None)

    def open_named(self, name: str) -> None:
        if not self.confirm_discard():
            return
        try:
            profile, image = load_profile(profile_folder(self.profiles_dir, name))
        except ProfileError as exc:
            QMessageBox.warning(self, "Profile", str(exc))
            return
        if self.show_image(image):
            self.store.mark_used(name)
            self.reset(profile, name)
            self.panel.refresh()

    def on_renamed(self, old: str, new: str) -> None:
        if self.name == old:
            self.name = new
            self.image_path = self.profiles_dir / new / self.image_path.name
            self.setWindowTitle(f"Weld Checker - {new}")

    def on_deleted(self, name: str) -> None:
        if self.name == name:
            self.profile, self.name, self.image_path, self.dirty = None, None, None, False
            self.history.clear()
            self.future.clear()
            self.canvas.scene().clear()
            self.table.setRowCount(0)

    def auto_points(self) -> None:
        if self.profile is None:
            QMessageBox.information(self, "Auto", "First choose the clean healthy image.")
            return
        name, _ = QFileDialog.getOpenFileName(self, "Marked image", "", IMAGE_FILTER)
        if not name:
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            found = extract_points(load_image(name), self.image, self.config["registration"])
        except (ImageError, AutoPointError) as exc:
            found, error = None, str(exc)
        finally:
            QApplication.restoreOverrideCursor()
        if found is None:
            QMessageBox.warning(self, "Auto", error)
            return
        if self.profile.points and QMessageBox.question(
                self, "Auto", "Replace the existing points?"
        ) != QMessageBox.StandardButton.Yes:
            return
        self.remember()
        self.profile.points.clear()
        for kind, x, y in found:
            self.profile.add(kind, x, y, self.config["roi"]["search_radius"][kind])
        self.dirty = True
        self.redraw()
        QMessageBox.information(
            self, "Auto", f"{len(found)} points found. Check every point before saving.")

    def snapshot(self) -> list:
        return [replace(p) for p in self.profile.points]

    def remember(self) -> None:
        """Call before every change, so it can be undone."""
        self.history.append(self.snapshot())
        del self.history[:-100]
        self.future.clear()
        self.dirty = True

    def step(self, source: list, target: list) -> None:
        if self.profile and source:
            target.append(self.snapshot())
            self.profile.points = source.pop()
            self.dirty = True
            self.redraw()

    def undo(self) -> None:
        self.step(self.history, self.future)

    def redo(self) -> None:
        self.step(self.future, self.history)

    def point_at(self, where: QPointF) -> str | None:
        for p in reversed(self.profile.points if self.profile else []):
            if (p.x - where.x()) ** 2 + (p.y - where.y()) ** 2 <= p.radius ** 2:
                return p.id
        return None

    def select_point(self, point_id: str) -> None:
        for row, p in enumerate(self.profile.points):
            if p.id == point_id:
                self.table.selectRow(row)

    def move_point(self, point_id: str, where: QPointF) -> None:
        inside = 0 <= where.x() < self.profile.width and 0 <= where.y() < self.profile.height
        if not inside:  # a plain click (or dropped outside): just select it
            self.select_point(point_id)
            return
        self.remember()
        for p in self.profile.points:
            if p.id == point_id:
                p.x, p.y = int(where.x()), int(where.y())
        self.redraw()
        self.select_point(point_id)

    def add_point(self, where: QPointF) -> None:
        if self.profile is None:
            return
        if not (0 <= where.x() < self.profile.width and 0 <= where.y() < self.profile.height):
            return
        self.remember()
        self.profile.add(self.kind.currentText(), int(where.x()), int(where.y()),
                         self.radius.value())
        self.redraw()

    def remove_point(self, where: QPointF) -> None:
        point_id = self.point_at(where)
        if point_id:
            self.delete({point_id})

    def delete(self, ids: set) -> None:
        self.remember()
        self.profile.points = [p for p in self.profile.points if p.id not in ids]
        self.redraw()

    def selected_ids(self) -> set:
        points = self.profile.points if self.profile else []
        return {points[i.row()].id for i in self.table.selectedIndexes() if i.row() < len(points)}

    def delete_selected(self) -> None:
        ids = self.selected_ids()
        if ids:
            self.delete(ids)

    def clear_points(self) -> None:
        if self.profile and self.profile.points and QMessageBox.question(
                self, "Clear", "Delete all points?") == QMessageBox.StandardButton.Yes:
            self.delete({p.id for p in self.profile.points})

    def table_changed(self, item: QTableWidgetItem) -> None:
        point = self.profile.points[item.row()]
        if item.column() == 1:
            text = item.text().strip()
            if text.isdecimal() and 1 <= int(text) <= 200 and int(text) != point.radius:
                self.remember()
                self.profile.points[item.row()].radius = int(text)
        elif item.column() == 2:
            active = item.checkState() == Qt.CheckState.Checked
            if active != point.enabled:
                self.remember()
                self.profile.points[item.row()].enabled = active
        self.redraw()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self.profile:  # auto-opened before the window had its real size
            QTimer.singleShot(0, self.fit)

    def redraw(self) -> None:
        self.table.blockSignals(True)
        self.table.clearSelection()  # rows may now refer to other points
        self.table.setRowCount(len(self.profile.points))
        for row, p in enumerate(self.profile.points):
            name = QTableWidgetItem(p.id)
            name.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            name.setForeground(COLORS[p.type])
            active = QTableWidgetItem()
            active.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
                            | Qt.ItemFlag.ItemIsUserCheckable)
            active.setCheckState(Qt.CheckState.Checked if p.enabled else Qt.CheckState.Unchecked)
            for column, item in enumerate((name, QTableWidgetItem(str(p.radius)), active)):
                self.table.setItem(row, column, item)
        self.table.blockSignals(False)
        self.draw()
        counts = {k: sum(p.type == k for p in self.profile.points) for k in POINT_TYPES}
        self.statusBar().showMessage(
            f"RCS: {counts['RCS']}  WELD: {counts['WELD']}  |  click: add  drag point: move  "
            "right-click: delete  Ctrl+Z: undo  Ctrl+S: save  1/2: type")

    def draw(self) -> None:
        """Repaint the image and point markers only."""
        if self.profile is None:
            return
        selected = self.selected_ids()
        scene = self.canvas.scene()
        scene.clear()
        scene.addPixmap(self.pixmap)
        scene.setSceneRect(self.pixmap.rect())
        for p in self.profile.points:
            color = QColor(255, 210, 0) if p.id in selected else COLORS[p.type]
            pen = QPen(color, 4 if p.id in selected else 2)
            pen.setCosmetic(True)  # same line width at every zoom level
            if not p.enabled:
                pen.setStyle(Qt.PenStyle.DashLine)
            scene.addEllipse(p.x - p.radius, p.y - p.radius, 2 * p.radius, 2 * p.radius, pen)
            label = scene.addSimpleText(p.id)
            label.setBrush(color)
            label.setPos(p.x + p.radius, p.y - p.radius)

    def save(self) -> None:
        if self.name:
            self.write(self.name)
        else:
            self.save_as()

    def save_as(self) -> None:
        if not self.profile or not self.profile.points:
            QMessageBox.information(self, "Save", "Add at least one point first.")
            return
        name, ok = QInputDialog.getText(self, "Save profile", "Part name:", text=self.name or "")
        if not ok:
            return
        try:
            folder = profile_folder(self.profiles_dir, name)
        except ProfileError as exc:
            QMessageBox.warning(self, "Save", str(exc))
            return
        if folder.name != self.name and (folder / PROFILE_FILE).exists() and QMessageBox.question(
                self, "Overwrite", "A profile with this name exists. Replace it?"
        ) != QMessageBox.StandardButton.Yes:
            return
        self.write(folder.name)

    def write(self, name: str) -> None:
        if not self.profile or not self.profile.points:
            QMessageBox.information(self, "Save", "Add at least one point first.")
            return
        try:
            folder = profile_folder(self.profiles_dir, name)
            saved = save_profile(self.profile, folder, self.image_path)
        except (ProfileError, OSError) as exc:
            QMessageBox.warning(self, "Save", str(exc))
            return
        self.name, self.dirty = name, False
        self.image_path = folder / f"reference{self.image_path.suffix.lower()}"
        self.setWindowTitle(f"Weld Checker - {name}")
        self.store.mark_used(name)
        self.panel.refresh()
        self.statusBar().showMessage(f"Saved: {saved}")

    def confirm_discard(self) -> bool:
        if not self.dirty:
            return True
        return QMessageBox.question(
            self, "Unsaved points", "Discard unsaved points?"
        ) == QMessageBox.StandardButton.Yes

    def closeEvent(self, event) -> None:
        event.accept() if self.confirm_discard() else event.ignore()
