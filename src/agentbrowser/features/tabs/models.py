from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

TabKeep = Literal["live", "throttled", "frozen"]


@dataclass(frozen=True, slots=True)
class TabInfo:
    """Metadata for one browser tab or target.

    WebDriver engines read `url` and `title` only for the active tab and leave
    them empty for the others.

    `keep` is how the tab runs in the background. It is `None` on an engine
    without background tab control.
    """

    id: str
    url: str
    title: str
    label: str | None
    active: bool
    target_id: str
    keep: TabKeep | None = None
    raw: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class TabSwitchResult:
    """Metadata and renderer state observed while switching tabs."""

    id: str
    url: str
    title: str
    label: str | None
    revived: bool
    dialog_blocked: bool
    target_id: str
    raw: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class TabCloseResult:
    """Result of closing one browser tab."""

    id: str
    label: str | None
    closed: bool
    active_tab_revived: bool
    target_id: str
    raw: Mapping[str, Any] = field(default_factory=dict)
