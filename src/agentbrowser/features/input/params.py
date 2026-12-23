from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, get_args

from agentbrowser.contracts.protocol import optional
from agentbrowser.features.input.models import (
    KeyModifier,
    MouseButton,
    MouseEventType,
    SelectBy,
)

# Chrome DevTools Protocol modifier bits.
_MODIFIER_BITS: Mapping[KeyModifier, int] = {"Alt": 1, "Control": 2, "Meta": 4, "Shift": 8}
_BUTTONS = frozenset(get_args(MouseButton))


def pointer_params(
    *,
    button: MouseButton = "left",
    modifiers: Sequence[KeyModifier] = (),
    click_count: int = 1,
) -> dict[str, Any]:
    """Return the click fields that differ from a plain left click."""
    if button not in _BUTTONS:
        raise ValueError(f"button must be one of {', '.join(get_args(MouseButton))}")
    if isinstance(click_count, bool) or not isinstance(click_count, int):
        raise TypeError("click_count must be an integer")
    if not 1 <= click_count <= 255:
        raise ValueError("click_count must be between 1 and 255")
    params: dict[str, Any] = {}
    if button != "left":
        params["button"] = button
    if modifiers:
        params["modifiers"] = _modifier_mask(modifiers)
    if click_count != 1:
        params["clickCount"] = click_count
    return params


def click_params(
    selector: str,
    *,
    button: MouseButton = "left",
    modifiers: Sequence[KeyModifier] = (),
    click_count: int = 1,
    new_tab: bool = False,
) -> dict[str, Any]:
    pointer = pointer_params(button=button, modifiers=modifiers, click_count=click_count)
    if not new_tab:
        return {"selector": selector, **pointer}
    if pointer:
        raise ValueError(
            "new_tab opens the link URL and takes no button, modifiers, or click_count"
        )
    return {"selector": selector, "newTab": True}


def _modifier_mask(modifiers: Sequence[KeyModifier]) -> int:
    if isinstance(modifiers, str):
        raise TypeError("modifiers must be a sequence of modifier names")
    mask = 0
    for modifier in modifiers:
        bit = _MODIFIER_BITS.get(modifier)
        if bit is None:
            raise ValueError(f"modifiers must be from {', '.join(_MODIFIER_BITS)}")
        mask |= bit
    return mask


def select_params(selector: str, values: Sequence[str], *, by: SelectBy | None) -> dict[str, Any]:
    if not values:
        raise ValueError("select requires at least one option value or label")
    if by not in (None, "value", "label"):
        raise ValueError("by must be 'value', 'label', or None")
    return {"selector": selector, "values": list(values), "by": optional(by)}


def upload_params(selector: str, files: Sequence[str | Path]) -> dict[str, Any]:
    """Return upload fields with paths the browser process can open."""
    if not files:
        raise ValueError("upload requires at least one file")
    return {
        "selector": selector,
        "files": [str(Path(file).expanduser().absolute()) for file in files],
    }


def keyboard_params(
    event_type: str,
    *,
    key: str | None = None,
    code: str | None = None,
    text: str | None = None,
) -> dict[str, Any]:
    return {
        "eventType": event_type,
        "key": optional(key),
        "code": optional(code),
        "text": optional(text),
    }


def wheel_params(
    delta_y: float = 100,
    *,
    delta_x: float = 0,
    x: float = 0,
    y: float = 0,
) -> dict[str, Any]:
    return {"x": x, "y": y, "deltaX": delta_x, "deltaY": delta_y}


def mouse_params(
    event_type: MouseEventType,
    *,
    x: float = 0,
    y: float = 0,
    button: str = "none",
    click_count: int = 0,
) -> dict[str, Any]:
    return {
        "eventType": event_type,
        "x": x,
        "y": y,
        "button": button,
        "clickCount": click_count,
    }
