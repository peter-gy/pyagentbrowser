from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from agentbrowser.contracts.decode import (
    optional_int_field,
    optional_string,
    required_bool,
    required_int,
    required_objects,
    required_string,
    string_tuple,
)
from agentbrowser.contracts.errors import NativeParseError

_ACTION = "observation"


@dataclass(frozen=True, slots=True)
class ObservedRequest:
    """One request an action started, reported while open or after it failed.

    `url` is a path for a request to the page's own origin and leaves out the
    query string. A failure carries `status` for an HTTP response of 400 or
    above, or `error` for a transport failure.
    """

    method: str
    url: str
    status: int | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class ObservedNetwork:
    """Requests an action started and whether they finished in the wait window.

    `pending` and `failed` hold the first five entries each. `pending_more` and
    `failed_more` count the rest.
    """

    settled: bool
    waited_ms: int
    requests: int
    pending: tuple[ObservedRequest, ...]
    failed: tuple[ObservedRequest, ...]
    pending_more: int = 0
    failed_more: int = 0


@dataclass(frozen=True, slots=True)
class Observation:
    """What the engine saw between a ref action and the page settling.

    `network` is `None` when the policy denies request data or the engine does
    not report it. `page_errors` holds up to three uncaught exceptions.
    `skipped` names why the engine took no snapshot, such as `dialog` or
    `policy`. `error` holds the engine's reason when its snapshot failed. `raw`
    includes the engine's own snapshot delta.
    """

    network: ObservedNetwork | None = None
    page_errors: tuple[str, ...] = ()
    skipped: str | None = None
    error: str | None = None
    warning: str | None = None
    raw: Mapping[str, Any] = field(default_factory=dict, compare=False, repr=False)


def observation_from_data(data: Mapping[str, Any]) -> Observation:
    """Decode the observation attached to one action result."""
    raw = data.get("observation")
    if not isinstance(raw, Mapping):
        raise NativeParseError("action result field 'observation' must be an object")
    network = raw.get("network")
    if network is not None and not isinstance(network, Mapping):
        raise NativeParseError("observation field 'network' must be an object")
    return Observation(
        network=_network(network) if network is not None and "settled" in network else None,
        page_errors=(
            string_tuple(network, "pageErrors", action=_ACTION) if network is not None else ()
        ),
        skipped=optional_string(raw, "skipped", action=_ACTION),
        error=optional_string(raw, "error", action=_ACTION),
        warning=optional_string(raw, "warning", action=_ACTION),
        raw=raw,
    )


def _network(data: Mapping[str, Any]) -> ObservedNetwork:
    return ObservedNetwork(
        settled=required_bool(data, "settled", action=_ACTION),
        waited_ms=required_int(data, "waitedMs", action=_ACTION),
        requests=required_int(data, "requests", action=_ACTION),
        pending=_requests(data, "pending"),
        failed=_requests(data, "failed"),
        pending_more=optional_int_field(data, "pendingMore", action=_ACTION) or 0,
        failed_more=optional_int_field(data, "failedMore", action=_ACTION) or 0,
    )


def _requests(data: Mapping[str, Any], field: str) -> tuple[ObservedRequest, ...]:
    return tuple(
        ObservedRequest(
            method=required_string(item, "method", action=_ACTION),
            url=required_string(item, "url", action=_ACTION),
            status=optional_int_field(item, "status", action=_ACTION),
            error=optional_string(item, "error", action=_ACTION),
        )
        for item in required_objects(data, field, action=_ACTION)
    )
