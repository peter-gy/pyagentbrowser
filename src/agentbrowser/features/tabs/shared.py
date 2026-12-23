from __future__ import annotations

from collections.abc import Sequence
from typing import Any, cast, get_args

from agentbrowser.contracts.protocol import optional
from agentbrowser.features.tabs.models import TabInfo, TabKeep


def _tab_selector(
    *,
    id: str | None = None,
    index: int | None = None,
    required: bool = False,
) -> str | Any:
    selected = [value is not None for value in (id, index)]
    if sum(selected) == 0:
        if required:
            raise ValueError("pass one of id or index")
        return optional(None)
    if sum(selected) > 1:
        raise ValueError("pass exactly one of id or index")
    if index is not None:
        if index < 0:
            raise ValueError("index must be non-negative")
        return f"t{index}"
    return cast(str, id)


def _keep_mode(mode: TabKeep) -> TabKeep:
    if mode not in get_args(TabKeep):
        raise ValueError("mode must be 'live', 'throttled', or 'frozen'")
    return mode


def _tab_with_label(tabs: Sequence[TabInfo], label: str) -> TabInfo | None:
    return next((tab for tab in tabs if tab.label == label), None)


def _no_tab_message(
    tabs: Sequence[TabInfo], *, id: str | None, label: str | None, index: int | None
) -> str:
    """Name the tab that was requested and the tabs that are open."""
    requested = f"label {label!r}" if label is not None else f"id {id or f't{index}'!r}"
    names = ", ".join(tab.id if tab.label is None else f"{tab.id} ({tab.label})" for tab in tabs)
    return f"no open tab has {requested}. Open tabs: {names or 'none'}"
