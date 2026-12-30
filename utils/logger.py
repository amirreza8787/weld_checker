"""One logger for the whole application: console + output/logs/weld_checker.log."""
import logging
from pathlib import Path


def get_logger(log_dir: str | Path) -> logging.Logger:
    logger = logging.getLogger("weld_checker")
    if logger.handlers:
        return logger
    Path(log_dir).mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    handlers = (
        logging.StreamHandler(),
        logging.FileHandler(Path(log_dir) / "weld_checker.log", encoding="utf-8"),
    )
    for handler in handlers:
        handler.setFormatter(fmt)
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    return logger
