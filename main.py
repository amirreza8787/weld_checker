"""Entry point. Stage 1: loads configuration and reports which files are present."""
import sys
from pathlib import Path

from utils.config_manager import ConfigError, load_config
from utils.logger import get_logger

ROOT = Path(__file__).resolve().parent


def main() -> int:
    try:
        config = load_config(ROOT / "config.json")
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2
    log = get_logger(ROOT / config["paths"]["output_dir"] / "logs")
    missing = 0
    for key in ("stencil", "weld_sample", "points"):
        path = ROOT / config["paths"][key]
        found = path.is_file()
        missing += not found
        log.info("%-12s %s  %s", key, "OK     " if found else "MISSING", path)
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
