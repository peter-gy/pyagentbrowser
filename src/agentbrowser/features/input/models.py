from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

MouseButton = Literal["left", "right", "middle", "back", "forward"]


MouseEventType = Literal["mouseMoved", "mousePressed", "mouseReleased", "mouseWheel"]


KeyModifier = Literal["Alt", "Control", "Meta", "Shift"]


SelectBy = Literal["value", "label"]


FormRefusal = Literal[
    "not_editable",
    "read_only",
    "disabled",
    "not_checkable",
    "option_not_found",
    "ambiguous",
    "not_multiple",
    "malformed_value",
]


@dataclass(frozen=True, slots=True)
class SelectOption:
    """One option a `select` target offers."""

    value: str
    label: str
