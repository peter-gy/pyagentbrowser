from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fakes import ScriptedNative
from support.sdk import _browser, _command_without_id

from agentbrowser import (
    ActionResult,
    ActionTransitionError,
    AsyncBrowser,
    Browser,
    BrowserError,
    ConfirmationRequired,
    FormRefusedError,
    ObservedRequest,
    Ref,
    SelectOption,
    Wait,
)
from agentbrowser.transport.async_ import AsyncNativeSession

pytestmark = pytest.mark.sdk_dx

SNAPSHOT = {
    "snapshot": '- combobox "Plan" [ref=e1]',
    "origin": "https://example.com/form",
    "refs": {"e1": {"role": "combobox", "name": "Plan"}},
}
OPTION_NOT_FOUND = {
    "success": False,
    "code": "option_not_found",
    "error": 'option_not_found: No option matched ["Gold"]. The select has 2 options',
    "data": {
        "options": [{"value": "f", "label": "Free"}, {"value": "p", "label": "Pro"}],
    },
}
OBSERVATION = {
    "snapshot": {"kind": "unchanged", "baseRevision": 1, "revision": 2},
    "network": {
        "waitedMs": 240,
        "settled": False,
        "requests": 8,
        "pending": [{"method": "GET", "url": "/api/feed"}],
        "failed": [
            {"method": "POST", "url": "/api/orders", "status": 500},
            {"method": "GET", "url": "https://cdn.test/x", "error": "net::ERR_FAILED"},
        ],
        "failedMore": 1,
        "pageErrors": ["TypeError: total is undefined"],
    },
}


def _ref(native: ScriptedNative) -> Ref:
    native.replies["snapshot"] = SNAPSHOT
    return _browser(native).page.observe().one()


@pytest.mark.parametrize(
    ("act", "expected"),
    [
        (lambda ref: ref.click(), {"action": "click"}),
        (
            lambda ref: ref.click(button="right", modifiers=("Control", "Shift")),
            {"action": "click", "button": "right", "modifiers": 10},
        ),
        (lambda ref: ref.click(click_count=3), {"action": "click", "clickCount": 3}),
        (lambda ref: ref.click(new_tab=True), {"action": "click", "newTab": True}),
        (lambda ref: ref.dblclick(modifiers=["Alt"]), {"action": "dblclick", "modifiers": 1}),
    ],
)
def test_ref_clicks_send_the_requested_pointer_input(
    act: Callable[[Ref], object], expected: dict[str, Any]
) -> None:
    native = ScriptedNative({"click": {}, "dblclick": {}})

    act(_ref(native))

    assert _command_without_id(native.commands[1]) == {"selector": "@e1", **expected}


def test_new_tab_click_rejects_pointer_options() -> None:
    native = ScriptedNative({"click": {}})
    ref = _ref(native)

    with pytest.raises(ValueError, match="new_tab"):
        ref.click(new_tab=True, modifiers=("Shift",))

    assert [command["action"] for command in native.commands] == ["snapshot"]


def test_queries_send_pointer_input_for_selectors_and_semantic_matches() -> None:
    native = ScriptedNative({"click": {}, "getbyrole": {}})
    find = _browser(native).page.find

    find.css("#row").click(button="right")
    find.role("row").dblclick(modifiers=("Meta",))

    assert _command_without_id(native.commands[0]) == {
        "action": "click",
        "selector": "#row",
        "button": "right",
    }
    assert _command_without_id(native.commands[1]) == {
        "action": "getbyrole",
        "role": "row",
        "exact": False,
        "subaction": "click",
        "modifiers": 4,
        "clickCount": 2,
    }


def test_select_sends_each_value_and_the_match_attribute() -> None:
    native = ScriptedNative({"select": {"selected": ["Free", "Pro"]}})

    _ref(native).select("Free", "Pro", by="label")

    assert _command_without_id(native.commands[1]) == {
        "action": "select",
        "selector": "@e1",
        "values": ["Free", "Pro"],
        "by": "label",
    }


def test_refused_select_reports_the_available_options() -> None:
    ref = _ref(ScriptedNative({"select": OPTION_NOT_FOUND}))

    with pytest.raises(FormRefusedError, match="No option matched") as refused:
        ref.select("Gold")

    assert refused.value.reason == "option_not_found"
    assert refused.value.options == (SelectOption("f", "Free"), SelectOption("p", "Pro"))


@pytest.mark.parametrize(
    "reason", ["not_editable", "read_only", "disabled", "malformed_value", "not_checkable"]
)
def test_query_form_refusals_raise_one_typed_error(reason: str) -> None:
    refusal = {"success": False, "code": reason, "error": f"{reason}: refused"}
    find = _browser(ScriptedNative({"getbylabel": refusal})).page.find

    with pytest.raises(FormRefusedError) as refused:
        find.label("Email").fill("ada@example.com")

    assert refused.value.reason == reason
    assert refused.value.action == "getbylabel"


def test_confirmed_query_keeps_the_typed_form_refusal() -> None:
    native = ScriptedNative(
        {
            "fill": {
                "confirmation_required": True,
                "confirmation_id": "confirm-fill",
                "action": "fill",
            },
            "confirm": {
                "confirmed": True,
                "action": "fill",
                "result": {
                    "success": False,
                    "code": "read_only",
                    "error": "read_only: Element is readonly",
                },
            },
        }
    )
    query = _browser(native).page.find.css("#name")

    with pytest.raises(ConfirmationRequired) as required:
        query.fill("Ada")
    with pytest.raises(FormRefusedError) as refused:
        required.value.pending.confirm()

    assert refused.value.reason == "read_only"


def test_keyboard_holds_and_releases_keys() -> None:
    native = ScriptedNative({"keydown": {}, "keyup": {}})
    keyboard = _browser(native).keyboard

    keyboard.down("Shift")
    keyboard.up("Shift")

    assert [_command_without_id(command) for command in native.commands] == [
        {"action": "keydown", "key": "Shift"},
        {"action": "keyup", "key": "Shift"},
    ]


def test_observed_action_reports_requests_and_page_errors() -> None:
    native = ScriptedNative({"click": {"observation": OBSERVATION}})

    result = _ref(native).click(observe=True)

    assert native.commands[1]["observe"] is True
    observation = result.observation
    assert observation is not None
    assert observation.page_errors == ("TypeError: total is undefined",)
    network = observation.network
    assert network is not None
    assert (network.settled, network.waited_ms, network.requests) == (False, 240, 8)
    assert network.pending == (ObservedRequest("GET", "/api/feed"),)
    assert network.failed == (
        ObservedRequest("POST", "/api/orders", status=500),
        ObservedRequest("GET", "https://cdn.test/x", error="net::ERR_FAILED"),
    )
    assert (network.pending_more, network.failed_more) == (0, 1)


@pytest.mark.parametrize(
    ("raw", "skipped", "page_errors"),
    [
        ({"skipped": "dialog"}, "dialog", ()),
        ({"network": {"pageErrors": ["Error: boom"]}}, None, ("Error: boom",)),
    ],
    ids=["skipped", "network-denied"],
)
def test_observation_without_request_data_has_no_network(
    raw: dict[str, Any], skipped: str | None, page_errors: tuple[str, ...]
) -> None:
    observation = _ref(ScriptedNative({"click": {"observation": raw}})).click(observe=True)

    assert observation.observation is not None
    assert observation.observation.network is None
    assert observation.observation.skipped == skipped
    assert observation.observation.page_errors == page_errors


def test_failed_wait_keeps_the_observation() -> None:
    native = ScriptedNative(
        {
            "click": {"observation": OBSERVATION},
            "wait": {"success": False, "error": "timed out"},
        }
    )

    with pytest.raises(ActionTransitionError) as failed:
        _ref(native).click(wait=Wait.text("Saved"), observe=True)

    assert failed.value.stage == "wait"
    assert failed.value.observation is not None
    assert failed.value.observation.network is not None
    assert failed.value.observation.network.failed[0].status == 500


def test_missing_observation_reports_that_the_action_completed() -> None:
    with pytest.raises(ActionTransitionError) as failed:
        _ref(ScriptedNative({"click": {}})).click(observe=True)

    assert failed.value.stage == "observation"


@pytest.mark.parametrize("asynchronous", [False, True], ids=["sync", "async"])
def test_confirmed_action_completes_without_an_observation(asynchronous: bool) -> None:
    native = ScriptedNative(
        {
            "snapshot": SNAPSHOT,
            "click": {
                "confirmation_required": True,
                "confirmation_id": "confirm-click",
                "action": "click",
            },
            "confirm": {
                "confirmed": True,
                "action": "click",
                "result": {"success": True, "data": {"clicked": "@e1"}},
            },
        },
        default={},
    )

    async def run() -> ActionResult[Any, Any]:
        browser = AsyncBrowser(_native_session=AsyncNativeSession(native=native))
        ref = (await browser.page.observe()).one()
        with pytest.raises(ConfirmationRequired) as required:
            await ref.click(observe=True)
        result = await required.value.pending.confirm()
        await browser.close()
        return result

    if asynchronous:
        result = asyncio.run(run())
    else:
        with pytest.raises(ConfirmationRequired) as required:
            _ref(native).click(observe=True)
        result = required.value.pending.confirm()

    assert isinstance(result, ActionResult)
    assert result.observation is None


def test_ref_upload_sends_absolute_paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    native = ScriptedNative({"upload": {}})

    _ref(native).upload("report.csv")

    assert native.commands[1]["files"] == [str(tmp_path / "report.csv")]


def test_unrelated_native_failure_stays_a_browser_error() -> None:
    failure = {"success": False, "code": "file_not_found", "error": "file_not_found: a.csv"}
    ref = _ref(ScriptedNative({"upload": failure}))

    with pytest.raises(BrowserError) as failed:
        ref.upload("a.csv")

    assert type(failed.value) is BrowserError
    assert failed.value.code == "file_not_found"


def test_async_input_matches_the_sync_contract() -> None:
    native = ScriptedNative(
        {
            "snapshot": SNAPSHOT,
            "click": {"observation": OBSERVATION},
            "select": OPTION_NOT_FOUND,
            "getbylabel": {"success": False, "code": "disabled", "error": "disabled: no"},
            "keydown": {},
        },
        default={},
    )

    async def run() -> None:
        browser = AsyncBrowser(_native_session=AsyncNativeSession(native=native))
        ref = (await browser.page.observe()).one()
        result = await ref.click(button="middle", observe=True)
        assert result.observation is not None
        assert result.observation.page_errors == ("TypeError: total is undefined",)
        with pytest.raises(FormRefusedError) as refused:
            await ref.select("Gold")
        assert refused.value.options[1] == SelectOption("p", "Pro")
        with pytest.raises(FormRefusedError):
            await browser.page.find.label("Email").check()
        await browser.keyboard.down("Alt")
        assert native.commands[-1]["action"] == "keydown"
        await browser.close()

    asyncio.run(run())


def test_input_options_reject_unknown_names() -> None:
    page = Browser().page

    with pytest.raises(ValueError, match="button"):
        page.find.css("a").click(button="primary")  # ty: ignore[invalid-argument-type]
    with pytest.raises(ValueError, match="modifiers"):
        page.find.css("a").click(modifiers=("ctrl",))  # ty: ignore[invalid-argument-type]
    with pytest.raises(TypeError, match="modifiers"):
        page.find.css("a").click(modifiers="Shift")  # ty: ignore[invalid-argument-type]
