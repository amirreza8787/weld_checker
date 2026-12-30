"""Daily-use screen: pick a part, pick a photo, read the verdict."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QImage, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFileDialog, QGraphicsScene, QGraphicsView, QHBoxLayout,
    QHeaderView, QLabel, QMessageBox, QPushButton, QSplitter, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from core.image_io import ImageError, load_image
from core.inspection_pipeline import inspect
from core.profile_store import ProfileStore

VERDICT_COLORS = {"PASS": "#2e7d32", "FAIL": "#c62828", "REVIEW": "#f9a825"}
IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".bmp")


class Worker(QThread):
    done = Signal(dict, str)
    failed = Signal(str)

    def __init__(self, *args) -> None:
        super().__init__()
        self.args = args

    def run(self) -> None:
        try:
            report, folder = inspect(*self.args)
        except Exception as exc:  # shown to the operator; never counts as a result
            self.failed.emit(str(exc))
        else:
            self.done.emit(report, str(folder))


class Viewer(QGraphicsView):
    def __init__(self) -> None:
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setAcceptDrops(False)  # let the panel receive dropped photos

    def show_file(self, path: Path) -> None:
        self.scene().clear()
        try:
            image = load_image(path)
        except ImageError:
            return
        h, w = image.shape[:2]
        qimage = QImage(image.data, w, h, image.strides[0], QImage.Format.Format_BGR888)
        self.scene().addPixmap(QPixmap.fromImage(qimage))
        self.scene().setSceneRect(0, 0, w, h)
        self.fit()

    def fit(self) -> None:
        self.resetTransform()
        self.fitInView(self.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def wheelEvent(self, event) -> None:
        factor = 1.25 if event.angleDelta().y() > 0 else 0.8
        self.scale(factor, factor)


class InspectionPanel(QWidget):
    VIEWS = {"Result": "annotated.jpg", "Aligned": "aligned_input.jpg", "Overlay": "overlay.jpg"}

    def __init__(self, config: dict, profiles_dir: Path, output_dir: Path) -> None:
        super().__init__()
        self.config, self.profiles_dir, self.output_dir = config, profiles_dir, output_dir
        self.store = ProfileStore(profiles_dir)
        self.folder: Path | None = None
        self.worker: Worker | None = None
        self.setAcceptDrops(True)

        self.profile = QComboBox()
        self.profile.setMinimumWidth(260)
        self.start = QPushButton("Inspect photo (Ctrl+O)")
        self.start.setMinimumHeight(40)
        self.start.clicked.connect(self.choose)
        QShortcut(QKeySequence.StandardKey.Open, self, activated=self.choose)
        self.view_kind = QComboBox()
        self.view_kind.addItems(self.VIEWS)
        self.view_kind.currentTextChanged.connect(self.show_view)
        self.open_button = QPushButton("Open report folder")
        self.open_button.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.folder))))
        self.open_button.setEnabled(False)

        top = QHBoxLayout()
        for widget in (QLabel("Part:"), self.profile, self.start):
            top.addWidget(widget)
        top.addStretch()
        for widget in (QLabel("View:"), self.view_kind, self.open_button):
            top.addWidget(widget)

        self.banner = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.banner.setMinimumHeight(70)
        self.viewer = Viewer()
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Point", "Status", "Score"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        split = QSplitter()
        split.addWidget(self.viewer)
        split.addWidget(self.table)
        split.setSizes([900, 320])

        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.banner)
        layout.addWidget(split, 1)
        self.set_banner("Choose a part, then a photo (or drop a photo here)", "#546e7a")
        self.refresh()

    def set_banner(self, text: str, color: str) -> None:
        self.banner.setText(text)
        self.banner.setStyleSheet(
            f"background:{color}; color:white; font-size:24px; font-weight:bold;")

    def refresh(self) -> None:
        """Reload the profile list; keep the choice, else the most recently used."""
        current = self.profile.currentText()
        names = [info.name for info in self.store.list()]
        self.profile.clear()
        self.profile.addItems(names)
        if current in names:
            self.profile.setCurrentText(current)

    def choose(self) -> None:
        if not self.start.isEnabled():
            return
        name, _ = QFileDialog.getOpenFileName(
            self, "Photo to inspect", "", "Images (*.jpg *.jpeg *.png *.bmp)")
        if name:
            self.run(Path(name))

    def run(self, photo: Path) -> None:
        name = self.profile.currentText()
        if not name:
            QMessageBox.information(self, "Inspect", "Create and save a profile first.")
            return
        if not self.start.isEnabled():
            return
        # Clear the old result so it can never be mistaken for this photo.
        self.folder = None
        self.viewer.scene().clear()
        self.table.setRowCount(0)
        self.open_button.setEnabled(False)
        self.start.setEnabled(False)
        self.profile.setEnabled(False)
        self.set_banner(f"Inspecting {photo.name} ...", "#546e7a")
        self.store.mark_used(name)
        self.worker = Worker(self.profiles_dir / name, photo, self.config, self.output_dir)
        self.worker.done.connect(self.show_result)
        self.worker.failed.connect(self.show_error)
        self.worker.finished.connect(self.unlock)
        self.worker.start()

    def unlock(self) -> None:
        self.start.setEnabled(True)
        self.profile.setEnabled(True)

    def show_error(self, message: str) -> None:
        self.set_banner("ERROR - not inspected", VERDICT_COLORS["REVIEW"])
        QMessageBox.warning(self, "Inspect", message)

    def show_result(self, report: dict, folder: str) -> None:
        self.folder = Path(folder)
        verdict = report["overall"]
        stats = report["statistics"]["all"]
        detail = (report["registration"]["reason"] or
                  f"present {stats['present']}/{stats['total']}, missing {stats['missing']}, "
                  f"review {stats['review']}")
        self.set_banner(f"{verdict}  -  {report['input_file']}  ({detail})",
                        VERDICT_COLORS[verdict])
        # problems first
        order = {"MISSING": 0, "REVIEW": 1, "PRESENT": 2}
        points = sorted(report["points"], key=lambda p: order[p["status"]])
        self.table.setRowCount(len(points))
        for row, p in enumerate(points):
            score = "-" if p["score"] is None else f"{p['score']:.2f}"
            for column, text in enumerate((p["id"], p["status"], score)):
                item = QTableWidgetItem(text)
                item.setToolTip(p["note"])
                self.table.setItem(row, column, item)
        self.open_button.setEnabled(True)
        self.show_view()

    def show_view(self) -> None:
        if self.folder:
            self.viewer.show_file(self.folder / self.VIEWS[self.view_kind.currentText()])

    def dragEnterEvent(self, event) -> None:
        urls = event.mimeData().urls()
        if len(urls) == 1 and urls[0].toLocalFile().lower().endswith(IMAGE_SUFFIXES):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        self.run(Path(event.mimeData().urls()[0].toLocalFile()))
