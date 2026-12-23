from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeAlias

from agentbrowser.features.evidence.changes import SnapshotDiff

AccessibilityTargetPart: TypeAlias = str | tuple["AccessibilityTargetPart", ...]


@dataclass(frozen=True, slots=True)
class AccessibilityCounts:
    """Rule counts returned by an accessibility audit."""

    violations: int
    incomplete: int
    passes: int
    inapplicable: int


@dataclass(frozen=True, slots=True)
class AccessibilityNode:
    """One DOM target reported by an accessibility rule."""

    target: tuple[AccessibilityTargetPart, ...]
    html: str
    failure_summary: str
    raw: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class AccessibilityIssue:
    """One failed or incomplete accessibility rule."""

    id: str
    impact: str
    help: str
    help_url: str
    tags: tuple[str, ...]
    node_count: int
    nodes: tuple[AccessibilityNode, ...]
    raw: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class AccessibilityAudit:
    """Structured axe-core accessibility audit for one page."""

    url: str
    axe_version: str | None
    counts: AccessibilityCounts
    violations: tuple[AccessibilityIssue, ...]
    incomplete: tuple[AccessibilityIssue, ...]
    raw: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ScreenshotDiff:
    """Pixel comparison of a baseline image and a page.

    `mismatch_percentage` ranges from 0 through 100. `path` is the written diff
    image, or `None` when none was requested or no pixel differs.
    `same_size` is false when the images have different dimensions, which
    counts as a full mismatch and writes no diff image.
    """

    matched: bool
    mismatch_percentage: float
    different_pixels: int
    total_pixels: int
    same_size: bool
    path: Path | None = None
    raw: Mapping[str, Any] = field(default_factory=dict, compare=False, repr=False)


@dataclass(frozen=True, slots=True)
class UrlDiff:
    """Accessibility tree and optional pixel comparison of two URLs."""

    before_url: str
    after_url: str
    snapshot: SnapshotDiff
    screenshot: ScreenshotDiff | None = None
    raw: Mapping[str, Any] = field(default_factory=dict, compare=False, repr=False)


@dataclass(frozen=True, slots=True)
class ConsoleMessage:
    """One captured console call.

    `type` is the console method, such as `log`, `warning`, or `error`. `args`
    holds the call arguments that serialize to JSON.
    """

    type: str
    text: str
    args: tuple[Any, ...] = ()


@dataclass(frozen=True, slots=True)
class PageError:
    """One uncaught page exception with its source location when known."""

    text: str
    url: str | None = None
    line: int | None = None
    column: int | None = None
