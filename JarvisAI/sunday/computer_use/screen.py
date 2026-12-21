"""Screenshot / OCR with guarded optional dependencies.

Backends are injectable callables so the pipeline is testable headlessly;
without a backend or the optional packages, callers get a clear
:class:`OptionalDependencyError` instead of an import crash.
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Callable, Optional, Union

from .documents import OptionalDependencyError


def capture_screenshot(
    backend: Optional[Callable[[], bytes]] = None,
) -> bytes:
    """Return PNG bytes.  Tries ``mss`` then Pillow's ImageGrab."""
    if backend is not None:
        return backend()
    try:
        import mss  # type: ignore[import-not-found]
        import mss.tools  # type: ignore[import-not-found]

        with mss.mss() as grabber:
            shot = grabber.grab(grabber.monitors[1])
            return mss.tools.to_png(shot.rgb, shot.size)
    except ImportError:
        pass
    try:
        from PIL import ImageGrab  # type: ignore[import-not-found]

        buffer = io.BytesIO()
        ImageGrab.grab().save(buffer, format="PNG")
        return buffer.getvalue()
    except ImportError as exc:
        raise OptionalDependencyError(
            "screenshot capture needs an optional dependency: "
            "pip install mss (or Pillow)") from exc


def ocr_image(
    image: Union[bytes, str, Path],
    backend: Optional[Callable[[bytes], str]] = None,
) -> str:
    """OCR PNG bytes / an image path via pytesseract when available."""
    data = Path(image).read_bytes() if isinstance(image, (str, Path)) else image
    if backend is not None:
        return backend(data)
    try:
        import pytesseract  # type: ignore[import-not-found]
        from PIL import Image  # type: ignore[import-not-found]
    except ImportError as exc:
        raise OptionalDependencyError(
            "OCR needs optional dependencies: pip install pytesseract Pillow "
            "(plus the Tesseract binary)") from exc
    return pytesseract.image_to_string(Image.open(io.BytesIO(data)))
