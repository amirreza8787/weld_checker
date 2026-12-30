"""Two tabs: daily inspection, and profile / point setup."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QMainWindow, QTabWidget

from gui.inspection_panel import InspectionPanel
from gui.point_editor import PointEditor


class MainWindow(QMainWindow):
    def __init__(self, config: dict, profiles_dir: Path, output_dir: Path) -> None:
        super().__init__()
        self.setWindowTitle("Weld Checker")
        self.resize(1280, 800)
        self.editor = PointEditor(config, profiles_dir)
        self.inspection = InspectionPanel(config, profiles_dir, output_dir)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.inspection, "Inspect")
        self.tabs.addTab(self.editor, "Profiles && points")
        self.tabs.currentChanged.connect(lambda _: self.inspection.refresh())
        self.setCentralWidget(self.tabs)
        if not self.inspection.profile.count():
            self.tabs.setCurrentWidget(self.editor)

    def closeEvent(self, event) -> None:
        worker = self.inspection.worker
        if worker and worker.isRunning():
            worker.wait()
        if self.editor.confirm_discard():
            event.accept()
        else:
            event.ignore()
