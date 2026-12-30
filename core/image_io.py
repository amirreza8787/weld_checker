"""Safe image loading (also works with non-English file paths on Windows)."""
from pathlib import Path

import cv2 as cv
import numpy as np


class ImageError(ValueError):
    """The file is missing, unreadable or unusable."""


def load_image(path: str | Path) -> np.ndarray:
    """Return a BGR image. EXIF rotation is applied by OpenCV."""
    try:
        data = np.fromfile(str(path), dtype=np.uint8)
    except OSError as exc:
        raise ImageError(f"cannot read {path}: {exc}") from exc
    image = cv.imdecode(data, cv.IMREAD_COLOR) if data.size else None
    if image is None:
        raise ImageError(f"not a readable image: {path}")
    if min(image.shape[:2]) < 32:
        raise ImageError(f"image is too small: {path}")
    return image
