"""Window for defining RCS / WELD points: automatically from a marked image, or by clicking."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QGraphicsScene, QGraphicsView, QInputDialog,
    QLabel, QMainWindow, QMessageBox, QSpinBox, QToolBar,
)

from core.auto_points import AutoPointError, extract_points
from core.image_io import ImageError, load_image
from core.reference_profile import (
    POINT_TYPES, PROFILE_FILE, Profile, ProfileError, load_profile, profile_folder, save_profile,
)

COLORS = {"RCS": QColor(230, 40, 40), "WELD": QColor(30, 110, 255)}
IMAGE_FILTER = "Images (*.jpg *.jpeg *.png *.bmp)"


class ImageCanvas(QGraphicsView):
    """Wheel: zoom. Drag: pan. Click: add. Right-click: delete."""

    added = Signal(QPointF)
    removed = Signal(QPointF)

    def __init__(self) -> None:
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._press = None

    def wheelEvent(self, event) -> None:
        factor = 1.25 if event.angleDelta().y() > 0 else 0.8
        self.scale(factor, factor)

    def mousePressEvent(self, event) -> None:
        self._press = event.position()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        super().mouseReleaseEvent(event)
        if self._press is None or (event.position() - self._press).manhattanLength() > 4:
            return  # it was a drag, not a click
        where = self.mapToScene(event.position().toPoint())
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

        self.canvas = ImageCanvas()
        self.canvas.added.connect(self.add_point)
        self.canvas.removed.connect(self.remove_point)
        self.setCentralWidget(self.canvas)

        bar = QToolBar()
        bar.setMovable(False)
        self.addToolBar(bar)
        bar.addAction("1. Healthy image", self.open_image)
        bar.addAction("2. Auto from marked image", self.auto_points)
        bar.addAction("3. Save profile", self.save)
        bar.addSeparator()
        bar.addAction("Open profile", self.open_profile)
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
        self.statusBar().showMessage("Start with a clean (unmarked) healthy image.")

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

    def open_image(self) -> None:
        if not self.confirm_discard():
            return
        name, _ = QFileDialog.getOpenFileName(self, "Clean healthy image", "", IMAGE_FILTER)
        if name and self.show_image(Path(name)):
            self.profile = Profile(self.pixmap.width(), self.pixmap.height())
            self.dirty = False
            self.redraw()
            self.fit()

    def open_profile(self) -> None:
        if not self.confirm_discard():
            return
        folder = QFileDialog.getExistingDirectory(self, "Profile folder", str(self.profiles_dir))
        if not folder:
            return
        try:
            profile, image = load_profile(folder)
        except ProfileError as exc:
            QMessageBox.warning(self, "Profile", str(exc))
            return
        if self.show_image(image):
            self.profile = profile
            self.dirty = False
            self.redraw()
            self.fit()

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
        self.profile.points.clear()
        for kind, x, y in found:
            self.profile.add(kind, x, y, self.config["roi"]["search_radius"][kind])
        self.dirty = True
        self.redraw()
        QMessageBox.information(
            self, "Auto", f"{len(found)} points found. Check every point before saving.")

    def add_point(self, where: QPointF) -> None:
        if self.profile is None:
            return
        try:
            self.profile.add(self.kind.currentText(), int(where.x()), int(where.y()),
                             self.radius.value())
        except ProfileError:
            return  # click outside the image
        self.dirty = True
        self.redraw()

    def remove_point(self, where: QPointF) -> None:
        if self.profile and self.profile.remove_near(where.x(), where.y(), self.radius.value() * 2):
            self.dirty = True
            self.redraw()

    def clear_points(self) -> None:
        if self.profile and self.profile.points and QMessageBox.question(
                self, "Clear", "Delete all points?") == QMessageBox.StandardButton.Yes:
            self.profile.points.clear()
            self.dirty = True
            self.redraw()

    def redraw(self) -> None:
        scene = self.canvas.scene()
        scene.clear()
        scene.addPixmap(self.pixmap)
        scene.setSceneRect(self.pixmap.rect())
        for p in self.profile.points:
            pen = QPen(COLORS[p.type], 2)
            pen.setCosmetic(True)  # same line width at every zoom level
            scene.addEllipse(p.x - p.radius, p.y - p.radius, 2 * p.radius, 2 * p.radius, pen)
            label = scene.addSimpleText(p.id)
            label.setBrush(COLORS[p.type])
            label.setPos(p.x + p.radius, p.y - p.radius)
        counts = {k: sum(p.type == k for p in self.profile.points) for k in POINT_TYPES}
        self.statusBar().showMessage(
            f"{self.profile.width}x{self.profile.height}   RCS: {counts['RCS']}   "
            f"WELD: {counts['WELD']}   |  click: add   right-click: delete   wheel: zoom")

    def save(self) -> None:
        if not self.profile or not self.profile.points:
            QMessageBox.information(self, "Save", "Add at least one point first.")
            return
        name, ok = QInputDialog.getText(self, "Save profile", "Part name:")
        if not ok:
            return
        try:
            folder = profile_folder(self.profiles_dir, name)
            if (folder / PROFILE_FILE).exists() and QMessageBox.question(
                    self, "Overwrite", "A profile with this name exists. Replace it?"
            ) != QMessageBox.StandardButton.Yes:
                return
            saved = save_profile(self.profile, folder, self.image_path)
        except (ProfileError, OSError) as exc:
            QMessageBox.warning(self, "Save", str(exc))
            return
        self.dirty = False
        self.statusBar().showMessage(f"Saved: {saved}")

    def confirm_discard(self) -> bool:
        if not self.dirty:
            return True
        return QMessageBox.question(
            self, "Unsaved points", "Discard unsaved points?"
        ) == QMessageBox.StandardButton.Yes

    def closeEvent(self, event) -> None:
        event.accept() if self.confirm_discard() else event.ignore()
