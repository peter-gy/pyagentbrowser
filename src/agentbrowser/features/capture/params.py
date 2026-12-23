from __future__ import annotations

from pathlib import Path
from typing import Any

from agentbrowser.contracts.protocol import optional, path_value
from agentbrowser.features.capture.models import ScreenshotFormat

_SUFFIX_FORMATS: dict[str, ScreenshotFormat] = {".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg"}


def screenshot_format(path: Path | None, format: ScreenshotFormat | None) -> ScreenshotFormat:
    """Return the image format the engine writes for `path` and `format`."""
    if format not in (None, "png", "jpeg"):
        raise ValueError("format must be 'png', 'jpeg', or None")
    suffix = path.suffix.lower() if path is not None else ""
    if suffix == ".webp":
        raise ValueError("WebP screenshots are not supported. Use a .png or .jpg path")
    named = _SUFFIX_FORMATS.get(suffix)
    if named is not None and format is not None and named != format:
        raise ValueError(f"format {format!r} conflicts with the {suffix} path suffix")
    return format or named or "png"


def screenshot_params(
    path: str | Path | None = None,
    *,
    selector: str | None = None,
    full_page: bool = False,
    annotate: bool = False,
    output_dir: str | Path | None = None,
    format: ScreenshotFormat = "png",
    quality: int | None = None,
    if_changed: bool = False,
    threshold: float | None = None,
) -> dict[str, Any]:
    return {
        "path": optional(path_value(path)),
        "selector": optional(selector),
        "fullPage": full_page,
        "annotate": annotate,
        "screenshotDir": optional(path_value(output_dir)),
        "format": format,
        "quality": optional(quality),
        "ifChanged": optional(True if if_changed else None),
        "threshold": optional(threshold),
    }


def pdf_params(
    path: str | Path | None = None,
    *,
    print_background: bool = True,
    landscape: bool = False,
    prefer_css_page_size: bool = False,
) -> dict[str, Any]:
    return {
        "path": optional(path_value(path)),
        "printBackground": print_background,
        "landscape": landscape,
        "preferCSSPageSize": prefer_css_page_size,
    }
