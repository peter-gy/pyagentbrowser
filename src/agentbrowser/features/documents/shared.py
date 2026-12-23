from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Protocol, TypeVar

from agentbrowser.contracts.errors import FrameLookupError, NativeParseError
from agentbrowser.features.documents.models import ScrollPosition

T = TypeVar("T")


class _FrameLike(Protocol):
    @property
    def frame_id(self) -> str | None: ...

    frame_name: str
    frame_url: str


def one_frame(matches: Sequence[T], criteria: str, candidates: Sequence[_FrameLike]) -> T:
    if not matches:
        raise FrameLookupError("not_found", criteria, frame_candidates(candidates))
    if len(matches) > 1:
        raise FrameLookupError("ambiguous", criteria, frame_candidates(candidates))
    return matches[0]


def frame_candidates(candidates: Sequence[_FrameLike]) -> tuple[str, ...]:
    return tuple(
        f"{frame.frame_id or ''} name={frame.frame_name!r} url={frame.frame_url!r}"
        for frame in candidates[:8]
    )


def scroll_position(value: Any) -> ScrollPosition:
    if not isinstance(value, Mapping):
        raise NativeParseError("scroll position must be an object")
    x = value.get("x")
    y = value.get("y")
    if not isinstance(x, int | float) or not isinstance(y, int | float):
        raise NativeParseError("scroll offsets must be numbers")
    return ScrollPosition(float(x), float(y))
