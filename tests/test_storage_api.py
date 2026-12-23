from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import pytest
from fakes import ScriptedNative
from support.sdk import _browser, _command_without_id

from agentbrowser import (
    AsyncBrowser,
    NativeParseError,
    StateClearResult,
    StateFile,
    StateFileDetails,
)
from agentbrowser.transport.async_ import AsyncNativeSession

pytestmark = pytest.mark.sdk_dx

_SAVED_FILE = {
    "filename": "v2@.app.default.json",
    "path": "/state/v2@.app.default.json",
    "size": 36,
    "modified": 1_798_025_447,
    "encrypted": False,
}
_SAVED_CONTENT = {
    "cookies": [{"name": "session", "value": "abc"}],
    "origins": [{"origin": "https://example.com"}, {"origin": "https://api.example.com"}],
}
_MODIFIED = datetime(2026, 12, 23, 11, 30, 47, tzinfo=UTC)


def test_state_list_and_show_decode_saved_files() -> None:
    replies = {
        "state_list": {"files": [_SAVED_FILE], "directory": "/state"},
        "state_show": {
            **_SAVED_FILE,
            "summary": "1 cookies, 2 origins",
            "cookieCount": 1,
            "originCount": 2,
            "state": _SAVED_CONTENT,
        },
    }
    path = Path("/state/v2@.app.default.json")
    files = (
        StateFile(
            filename="v2@.app.default.json",
            path=path,
            size=36,
            modified=_MODIFIED,
            encrypted=False,
        ),
    )
    details = StateFileDetails(
        filename="v2@.app.default.json",
        path=path,
        size=36,
        modified=_MODIFIED,
        encrypted=False,
        cookie_count=1,
        origin_count=2,
        state=_SAVED_CONTENT,
    )
    browser = _browser(ScriptedNative(replies))

    assert browser.state.list() == files
    assert browser.state.show(path) == details

    async def run() -> None:
        async_browser = AsyncBrowser(
            _native_session=AsyncNativeSession(native=ScriptedNative(replies))
        )
        assert await async_browser.state.list() == files
        assert await async_browser.state.show(path) == details

    asyncio.run(run())


def test_state_details_keep_saved_values_out_of_their_repr() -> None:
    reply = {**_SAVED_FILE, "cookieCount": 1, "originCount": 2, "state": _SAVED_CONTENT}
    browser = _browser(ScriptedNative({"state_show": reply}))

    assert "abc" not in repr(browser.state.show("/state/v2@.app.default.json"))


@pytest.mark.parametrize("field", ["cookieCount", "originCount", "state", "modified"])
def test_state_show_requires_every_native_field(field: str) -> None:
    reply = {**_SAVED_FILE, "cookieCount": 1, "originCount": 2, "state": _SAVED_CONTENT}
    del reply[field]
    browser = _browser(ScriptedNative({"state_show": reply}))

    with pytest.raises(NativeParseError, match=f"state_show field '{field}'"):
        browser.state.show("/state/v2@.app.default.json")


@pytest.mark.parametrize(
    ("target", "sent", "reply", "expected"),
    [
        (
            {"path": Path("/state/app.json")},
            {"path": str(Path("/state/app.json"))},
            {"deleted": "/state/app.json"},
            StateClearResult(deleted=1),
        ),
        (
            {"restore_key": "app"},
            {"sessionName": "app"},
            {"deleted": 2, "skipped": ["/state/app-2-x.json"]},
            StateClearResult(deleted=2, skipped=(Path("/state/app-2-x.json"),)),
        ),
        ({"all": True}, {"all": True}, {"deleted": 0}, StateClearResult(deleted=0)),
    ],
)
def test_state_clear_sends_one_target_and_reports_what_it_deleted(
    target: dict[str, Any],
    sent: dict[str, Any],
    reply: dict[str, Any],
    expected: StateClearResult,
) -> None:
    native = ScriptedNative({"state_clear": reply})

    assert _browser(native).state.clear(**target) == expected
    assert _command_without_id(native.commands[0]) == {"action": "state_clear", **sent}

    async def run() -> None:
        async_native = ScriptedNative({"state_clear": reply})
        async_browser = AsyncBrowser(_native_session=AsyncNativeSession(native=async_native))
        assert await async_browser.state.clear(**target) == expected
        assert _command_without_id(async_native.commands[0]) == {"action": "state_clear", **sent}

    asyncio.run(run())


@pytest.mark.parametrize("target", [{}, {"path": "app.json", "all": True}])
def test_state_clear_requires_exactly_one_target(target: dict[str, Any]) -> None:
    native = ScriptedNative(default={})

    with pytest.raises(ValueError, match="exactly one"):
        _browser(native).state.clear(**target)

    assert native.commands == []


def test_storage_get_returns_one_value_or_every_entry() -> None:
    entries = {"theme": "dark", "__proto__": "kept"}
    native = ScriptedNative(
        {
            "storage_get": lambda command: (
                {"key": command["key"], "value": entries.get(command["key"])}
                if "key" in command
                else {"data": entries}
            )
        }
    )
    storage = _browser(native).storage

    assert storage.get("theme") == "dark"
    assert storage.get("missing") is None
    assert storage.get() == entries


@pytest.mark.parametrize(("key", "field"), [("theme", "value"), (None, "data")])
def test_storage_get_rejects_a_reply_without_its_field(key: str | None, field: str) -> None:
    storage = _browser(ScriptedNative({"storage_get": {}})).storage

    with pytest.raises(NativeParseError, match=f"storage_get field '{field}'"):
        cast(Any, storage).get(key)
