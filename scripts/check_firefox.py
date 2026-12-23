from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Callable, Mapping
from pathlib import Path

MACOS_APP = Path("/Applications/Firefox.app/Contents/MacOS/firefox")
WINDOWS_INSTALL_SUFFIX = Path("Mozilla Firefox") / "firefox.exe"
WINDOWS_INSTALL_ROOTS = ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")


def firefox_executable(
    *,
    environ: Mapping[str, str] | None = None,
    which: Callable[[str], str | None] = shutil.which,
    exists: Callable[[Path], bool] = Path.exists,
) -> Path | None:
    """Return the Firefox that browser tests launch."""
    environ = os.environ if environ is None else environ
    if raw_path := environ.get("PYAGENTBROWSER_FIREFOX"):
        path = Path(raw_path).expanduser()
        return path if exists(path) else None
    candidates = [MACOS_APP]
    for variable in WINDOWS_INSTALL_ROOTS:
        if root := environ.get(variable):
            candidates.append(Path(root) / WINDOWS_INSTALL_SUFFIX)
    if resolved := which("firefox"):
        candidates.append(Path(resolved))
    return next((path for path in candidates if exists(path)), None)


def main() -> int:
    path = firefox_executable()
    if path is None:
        print(
            "Firefox executable not found. Set PYAGENTBROWSER_FIREFOX or install Firefox 150 "
            "or newer from Mozilla.",
            file=sys.stderr,
        )
        return 1
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
