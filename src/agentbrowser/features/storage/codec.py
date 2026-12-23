from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast, get_args

from agentbrowser.contracts.decode import (
    nullable_string,
    optional_string,
    required_bool,
    required_int,
    required_mapping,
    required_objects,
    required_path,
    required_string,
    string_mapping,
    string_tuple,
)
from agentbrowser.contracts.errors import NativeParseError
from agentbrowser.features.storage.models import (
    Cookie,
    SameSite,
    StateClearResult,
    StateFile,
    StateFileDetails,
    StateLoadResult,
)

_SAME_SITE = frozenset(get_args(SameSite))


def cookies_from_data(data: Mapping[str, Any]) -> tuple[Cookie, ...]:
    raw_cookies = data.get("cookies")
    if not isinstance(raw_cookies, list):
        raise NativeParseError("Cookie collection field 'cookies' must be an array")
    if any(not isinstance(item, Mapping) for item in raw_cookies):
        raise NativeParseError("Cookie collection entries must be objects")
    return tuple(_cookie(cast(Mapping[str, Any], item)) for item in raw_cookies)


def _cookie(raw: Mapping[str, Any]) -> Cookie:
    action = "cookies_get"
    if "session" in raw:
        # Chrome DevTools `Network.Cookie`.
        expires = _number(raw.get("expires"), "expires", action=action)
        session = required_bool(raw, "session", action=action)
    else:
        # W3C WebDriver cookie from the Safari and iOS providers.
        expiry = raw.get("expiry")
        expires = -1.0 if expiry is None else _number(expiry, "expiry", action=action)
        session = expiry is None
    same_site = optional_string(raw, "sameSite", action=action)
    if same_site is not None and same_site not in _SAME_SITE:
        raise NativeParseError(f"{action} field 'sameSite' has unknown value '{same_site}'")
    return Cookie(
        name=required_string(raw, "name", action=action),
        value=required_string(raw, "value", action=action),
        domain=required_string(raw, "domain", action=action),
        path=required_string(raw, "path", action=action),
        expires=expires,
        http_only=required_bool(raw, "httpOnly", action=action),
        secure=required_bool(raw, "secure", action=action),
        session=session,
        same_site=cast(SameSite | None, same_site),
        raw=raw,
    )


def _number(value: Any, field: str, *, action: str) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise NativeParseError(f"{action} field '{field}' must be a number")
    return float(value)


def storage_value_from_data(data: Mapping[str, Any]) -> str | None:
    return nullable_string(data, "value", action="storage_get")


def storage_entries_from_data(data: Mapping[str, Any]) -> Mapping[str, str]:
    return string_mapping(data, "data", action="storage_get")


def _modified(data: Mapping[str, Any], *, action: str) -> datetime:
    return datetime.fromtimestamp(required_int(data, "modified", action=action), UTC)


def state_files_from_data(data: Mapping[str, Any]) -> tuple[StateFile, ...]:
    action = "state_list"
    return tuple(
        StateFile(
            filename=required_string(item, "filename", action=action),
            path=required_path(item, action=action),
            size=required_int(item, "size", action=action),
            modified=_modified(item, action=action),
            encrypted=required_bool(item, "encrypted", action=action),
        )
        for item in required_objects(data, "files", action=action)
    )


def state_file_details_from_data(data: Mapping[str, Any]) -> StateFileDetails:
    action = "state_show"
    return StateFileDetails(
        filename=required_string(data, "filename", action=action),
        path=required_path(data, action=action),
        size=required_int(data, "size", action=action),
        modified=_modified(data, action=action),
        encrypted=required_bool(data, "encrypted", action=action),
        cookie_count=required_int(data, "cookieCount", action=action),
        origin_count=required_int(data, "originCount", action=action),
        state=required_mapping(data, "state", action=action),
    )


def state_clear_result_from_data(data: Mapping[str, Any]) -> StateClearResult:
    action = "state_clear"
    # Clearing one path answers with that path in place of a count.
    if isinstance(data.get("deleted"), str):
        return StateClearResult(deleted=1)
    return StateClearResult(
        deleted=required_int(data, "deleted", action=action),
        skipped=(
            tuple(Path(path) for path in string_tuple(data, "skipped", action=action))
            if "skipped" in data
            else ()
        ),
    )


def state_load_result_from_data(data: Mapping[str, Any]) -> StateLoadResult:
    action = "state_load"
    return StateLoadResult(
        path=Path(required_string(data, "path", action=action)),
        skipped_origins=string_tuple(data, "skippedOrigins", action=action),
    )
