from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

SameSite = Literal["Strict", "Lax", "None"]


StorageArea = Literal["local", "session"]


@dataclass(frozen=True, slots=True)
class Cookie:
    """One browser cookie.

    `expires` is seconds since the Unix epoch, or `-1` for a session cookie.
    """

    name: str
    value: str
    domain: str
    path: str
    expires: float
    http_only: bool
    secure: bool
    session: bool
    same_site: SameSite | None = None
    raw: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class StateFile:
    """One saved storage-state file.

    `modified` is in UTC. `size` is in bytes.
    """

    filename: str
    path: Path
    size: int
    modified: datetime
    encrypted: bool


@dataclass(frozen=True, slots=True)
class StateFileDetails(StateFile):
    """A saved storage-state file with its decrypted content.

    `state` holds the saved `cookies` and `origins`, including their values.
    """

    cookie_count: int
    origin_count: int
    state: Mapping[str, Any] = field(repr=False)


@dataclass(frozen=True, slots=True)
class StateClearResult:
    """Outcome of `browser.state.clear()`.

    `skipped` lists files kept because their name also fits another restore key.
    """

    deleted: int
    skipped: tuple[Path, ...] = ()


@dataclass(frozen=True, slots=True)
class StateLoadResult:
    """Outcome of `browser.state.load()`.

    The engine writes Web Storage only while the page is on the saved origin.
    `skipped_origins` lists saved origins whose storage was not restored.
    """

    path: Path
    skipped_origins: tuple[str, ...]
