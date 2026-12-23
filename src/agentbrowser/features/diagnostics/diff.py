from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agentbrowser.contracts.connection import normalize_url
from agentbrowser.contracts.protocol import optional
from agentbrowser.execution.commands import AsyncExecutor, Command, Executor
from agentbrowser.features.diagnostics.codec import (
    screenshot_diff_from_data,
    url_diff_from_data,
)
from agentbrowser.features.diagnostics.models import ScreenshotDiff, UrlDiff
from agentbrowser.features.documents.models import LoadState
from agentbrowser.features.evidence.changes import SnapshotDiff
from agentbrowser.features.evidence.codec import snapshot_diff_from_data
from agentbrowser.features.evidence.models import SnapshotSpec

DEFAULT_COLOR_THRESHOLD = 0.1


@dataclass(frozen=True, slots=True)
class Diff:
    """Page diff helpers for snapshots, screenshots, and URLs."""

    executor: Executor

    def snapshot(
        self,
        baseline: str | Path | None = None,
        *,
        spec: SnapshotSpec | None = None,
    ) -> SnapshotDiff:
        """Compare the active page with an earlier snapshot.

        `baseline` is a file that holds `Snapshot.text`. Without it the engine
        compares with the last snapshot of this tab and repeats its options. A
        `spec` option the last snapshot did not use raises `BrowserError` with
        `code="baseline_mismatch"`.
        """
        return self.executor.execute(
            Command(
                "diff_snapshot",
                _snapshot_params(baseline, spec),
                decode=snapshot_diff_from_data,
            )
        )

    def screenshot(
        self,
        baseline: str | Path,
        *,
        output: str | Path | None = None,
        threshold: float = DEFAULT_COLOR_THRESHOLD,
        selector: str | None = None,
        full_page: bool = False,
    ) -> ScreenshotDiff:
        """Compare the active page's pixels with an image file.

        `threshold` is the color distance from 0 through 1 that a pixel may
        differ by. `output` receives an image that marks different pixels.
        """
        return self.executor.execute(
            Command(
                "diff_screenshot",
                _screenshot_params(
                    baseline,
                    output=output,
                    threshold=threshold,
                    selector=selector,
                    full_page=full_page,
                ),
                decode=screenshot_diff_from_data,
            )
        )

    def url(
        self,
        before: str,
        after: str,
        *,
        wait_until: LoadState = "load",
        selector: str | None = None,
        compact: bool = False,
        max_depth: int | None = None,
        screenshot: bool = False,
        full_page: bool = False,
    ) -> UrlDiff:
        """Open two URLs in the active tab and compare their accessibility trees.

        The tab stays on `after`. `screenshot` also compares pixels, and
        `full_page` applies to that comparison.
        """
        return self.executor.execute(
            Command(
                "diff_url",
                _url_params(
                    before,
                    after,
                    wait_until=wait_until,
                    selector=selector,
                    compact=compact,
                    max_depth=max_depth,
                    screenshot=screenshot,
                    full_page=full_page,
                ),
                decode=url_diff_from_data,
            )
        )


@dataclass(frozen=True, slots=True)
class AsyncDiff:
    """Async page diff helpers for snapshots, screenshots, and URLs."""

    executor: AsyncExecutor

    async def snapshot(
        self,
        baseline: str | Path | None = None,
        *,
        spec: SnapshotSpec | None = None,
    ) -> SnapshotDiff:
        """Compare the active page with an earlier snapshot.

        `baseline` is a file that holds `Snapshot.text`. Without it the engine
        compares with the last snapshot of this tab and repeats its options. A
        `spec` option the last snapshot did not use raises `BrowserError` with
        `code="baseline_mismatch"`.
        """
        return await self.executor.execute(
            Command(
                "diff_snapshot",
                _snapshot_params(baseline, spec),
                decode=snapshot_diff_from_data,
            )
        )

    async def screenshot(
        self,
        baseline: str | Path,
        *,
        output: str | Path | None = None,
        threshold: float = DEFAULT_COLOR_THRESHOLD,
        selector: str | None = None,
        full_page: bool = False,
    ) -> ScreenshotDiff:
        """Compare the active page's pixels with an image file.

        `threshold` is the color distance from 0 through 1 that a pixel may
        differ by. `output` receives an image that marks different pixels.
        """
        return await self.executor.execute(
            Command(
                "diff_screenshot",
                _screenshot_params(
                    baseline,
                    output=output,
                    threshold=threshold,
                    selector=selector,
                    full_page=full_page,
                ),
                decode=screenshot_diff_from_data,
            )
        )

    async def url(
        self,
        before: str,
        after: str,
        *,
        wait_until: LoadState = "load",
        selector: str | None = None,
        compact: bool = False,
        max_depth: int | None = None,
        screenshot: bool = False,
        full_page: bool = False,
    ) -> UrlDiff:
        """Open two URLs in the active tab and compare their accessibility trees.

        The tab stays on `after`. `screenshot` also compares pixels, and
        `full_page` applies to that comparison.
        """
        return await self.executor.execute(
            Command(
                "diff_url",
                _url_params(
                    before,
                    after,
                    wait_until=wait_until,
                    selector=selector,
                    compact=compact,
                    max_depth=max_depth,
                    screenshot=screenshot,
                    full_page=full_page,
                ),
                decode=url_diff_from_data,
            )
        )


def _snapshot_params(baseline: str | Path | None, spec: SnapshotSpec | None) -> dict[str, Any]:
    if baseline is None and spec is None:
        return {}
    spec = spec or SnapshotSpec()
    return {
        "baseline": optional(str(Path(baseline).expanduser()) if baseline is not None else None),
        "selector": optional(spec.selector),
        "interactive": spec.interactive,
        "compact": spec.compact,
        "maxDepth": optional(spec.max_depth),
        "urls": spec.urls,
    }


def _screenshot_params(
    baseline: str | Path,
    *,
    output: str | Path | None,
    threshold: float,
    selector: str | None,
    full_page: bool,
) -> dict[str, Any]:
    if isinstance(threshold, bool) or not isinstance(threshold, int | float):
        raise TypeError("threshold must be a number")
    if not 0 <= threshold <= 1:
        raise ValueError("threshold must be between 0 and 1")
    if output is not None:
        output = Path(output).expanduser()
        output.parent.mkdir(parents=True, exist_ok=True)
    return {
        "baseline": str(Path(baseline).expanduser()),
        "output": optional(str(output) if output is not None else None),
        "threshold": threshold,
        "selector": optional(selector),
        "fullPage": full_page,
    }


def _url_params(
    before: str,
    after: str,
    *,
    wait_until: LoadState,
    selector: str | None,
    compact: bool,
    max_depth: int | None,
    screenshot: bool,
    full_page: bool,
) -> dict[str, Any]:
    if full_page and not screenshot:
        raise ValueError("full_page requires screenshot=True")
    return {
        "url1": normalize_url(before),
        "url2": normalize_url(after),
        "waitUntil": wait_until,
        "selector": optional(selector),
        "compact": compact,
        "maxDepth": optional(max_depth),
        "screenshot": screenshot,
        "fullPage": full_page,
    }
