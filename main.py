"""Entry point.

python main.py         -> application window
python main.py check   -> check configuration and reference files
python main.py inspect "<profile name>" photo.jpg
"""
import sys

if sys.version_info < (3, 10):
    sys.exit(f"Python 3.10 or newer is required (this is {sys.version.split()[0]}).")

from pathlib import Path

from utils.config_manager import ConfigError, load_config
from utils.logger import get_logger

ROOT = Path(__file__).resolve().parent


def check(config: dict) -> int:
    log = get_logger(ROOT / config["paths"]["output_dir"] / "logs")
    missing = 0
    for key in ("stencil", "weld_sample", "points"):
        path = ROOT / config["paths"][key]
        found = path.is_file()
        missing += not found
        log.info("%-12s %s  %s", key, "OK     " if found else "MISSING", path)
    return 1 if missing else 0


def run_gui(config: dict) -> int:
    from PySide6.QtWidgets import QApplication

    from gui.main_window import MainWindow

    app = QApplication(sys.argv[:1])
    window = MainWindow(config, ROOT / "profiles", ROOT / config["paths"]["output_dir"])
    window.show()
    return app.exec()


def inspect_cli(config: dict, name: str, photo: str) -> int:
    from core.inspection_pipeline import inspect

    try:
        report, folder = inspect(ROOT / "profiles" / name, photo, config,
                                 ROOT / config["paths"]["output_dir"])
    except (ValueError, OSError) as exc:
        print(f"Inspection failed: {exc}", file=sys.stderr)
        return 2
    print(report["overall"], report["registration"]["reason"])
    for point in report["points"]:
        print(f'  {point["id"]:10} {point["status"]:8} {point["score"]}')
    print(f"Results: {folder}")
    return 0 if report["overall"] == "PASS" else 1


def main() -> int:
    try:
        config = load_config(ROOT / "config.json")
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2
    if len(sys.argv) == 4 and sys.argv[1] == "inspect":
        return inspect_cli(config, sys.argv[2], sys.argv[3])
    return check(config) if sys.argv[1:] == ["check"] else run_gui(config)


if __name__ == "__main__":
    raise SystemExit(main())
