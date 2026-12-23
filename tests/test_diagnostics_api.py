from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from fakes import ScriptedNative
from support.sdk import _accessibility_audit_data, _browser, _command_without_id

from agentbrowser import (
    AccessibilityAudit,
    AsyncBrowser,
    NativeParseError,
)
from agentbrowser.transport.async_ import AsyncNativeSession

pytestmark = pytest.mark.sdk_dx


def test_console_messages_preserve_a_present_empty_collection() -> None:
    browser = _browser(ScriptedNative({"console": {"messages": []}}))

    assert browser.diagnostics.console() == ()


def test_accessibility_audit_returns_typed_results_and_serializes_scope() -> None:
    native = ScriptedNative({"a11y": _accessibility_audit_data()})
    browser = _browser(native)

    audit = browser.diagnostics.accessibility(
        "example.com",
        tags=("wcag2a", "wcag2aa"),
        selector="#main",
    )

    assert isinstance(audit, AccessibilityAudit)
    assert audit.axe_version == "4.12.1"
    assert audit.counts.violations == 1
    assert audit.violations[0].id == "image-alt"
    assert audit.violations[0].nodes[0].target == (
        "#logo",
        ("#shadow-root", "img"),
    )
    assert _command_without_id(native.commands[0]) == {
        "action": "a11y",
        "url": "https://example.com",
        "tags": "wcag2a,wcag2aa",
        "selector": "#main",
    }


@pytest.mark.parametrize("tags", ["wcag2a", ("",), ("wcag2a,wcag2aa",), (1,)])
def test_accessibility_audit_rejects_invalid_tags(tags: Any) -> None:
    native = ScriptedNative(default={})
    browser = _browser(native)

    with pytest.raises((TypeError, ValueError), match="tags"):
        browser.diagnostics.accessibility(tags=tags)

    assert native.commands == []


def test_accessibility_audit_rejects_invalid_native_targets() -> None:
    data = _accessibility_audit_data()
    data["violations"][0]["nodes"][0]["target"] = [42]
    browser = _browser(ScriptedNative({"a11y": data}))

    with pytest.raises(NativeParseError, match="target entries"):
        browser.diagnostics.accessibility()


SNAPSHOT_DIFF = {
    "diff": "+ ready",
    "additions": 1,
    "removals": 0,
    "unchanged": 2,
    "changed": True,
}
SCREENSHOT_DIFF = {
    "match": False,
    "mismatchPercentage": 2.5,
    "totalPixels": 1000,
    "differentPixels": 25,
    "diffPath": "/tmp/diff.png",
    "dimensionMismatch": None,
}


def test_snapshot_diff_reuses_the_last_capture_without_options() -> None:
    native = ScriptedNative({"diff_snapshot": SNAPSHOT_DIFF})

    diff = _browser(native).diff.snapshot()

    assert diff.changed is True
    assert diff.additions == 1
    assert _command_without_id(native.commands[0]) == {"action": "diff_snapshot"}


def test_snapshot_diff_captures_a_file_baseline_with_the_default_spec() -> None:
    native = ScriptedNative({"diff_snapshot": SNAPSHOT_DIFF})

    _browser(native).diff.snapshot("baseline.txt")

    assert _command_without_id(native.commands[0]) == {
        "action": "diff_snapshot",
        "baseline": "baseline.txt",
        "interactive": True,
        "compact": False,
        "urls": False,
    }


def test_screenshot_diff_reports_pixels_and_the_written_image() -> None:
    native = ScriptedNative({"diff_screenshot": SCREENSHOT_DIFF})

    diff = _browser(native).diff.screenshot("before.png", threshold=0.2)

    assert (diff.matched, diff.mismatch_percentage) == (False, 2.5)
    assert (diff.different_pixels, diff.total_pixels) == (25, 1000)
    assert diff.same_size is True
    assert diff.path == Path("/tmp/diff.png")
    assert native.commands[0]["threshold"] == 0.2


@pytest.mark.parametrize(
    ("changes", "same_size"),
    [
        ({"match": True, "differentPixels": 0}, True),
        ({"dimensionMismatch": {"expected": {}, "actual": {}}}, False),
    ],
    ids=["identical", "resized"],
)
def test_screenshot_diff_has_no_path_when_no_image_was_written(
    changes: dict[str, Any], same_size: bool
) -> None:
    native = ScriptedNative({"diff_screenshot": {**SCREENSHOT_DIFF, **changes}})

    diff = _browser(native).diff.screenshot("before.png")

    assert diff.path is None
    assert diff.same_size is same_size


def test_url_diff_compares_trees_and_optional_pixels() -> None:
    native = ScriptedNative(
        {
            "diff_url": {
                "url1": "https://one.example",
                "url2": "https://two.example",
                "snapshot": SNAPSHOT_DIFF,
                "screenshot": {**SCREENSHOT_DIFF, "diffPath": None},
            }
        }
    )
    browser = _browser(native)

    diff = browser.diff.url("one.example", "two.example", screenshot=True, full_page=True)

    assert (diff.before_url, diff.after_url) == ("https://one.example", "https://two.example")
    assert diff.snapshot.additions == 1
    assert diff.screenshot is not None
    assert diff.screenshot.different_pixels == 25
    assert native.commands[0]["url1"] == "https://one.example"
    with pytest.raises(ValueError, match="screenshot"):
        browser.diff.url("one.example", "two.example", full_page=True)


def test_failed_request_reports_its_transport_error() -> None:
    request = {
        "requestId": "7",
        "url": "https://down.example/api",
        "method": "GET",
        "resourceType": "Fetch",
        "timestamp": 1,
        "headers": {},
        "error": "net::ERR_CONNECTION_REFUSED",
    }
    browser = _browser(ScriptedNative({"requests": {"requests": [request]}}))

    (failed,) = browser.network.requests()

    assert failed.status is None
    assert failed.error == "net::ERR_CONNECTION_REFUSED"


def test_async_accessibility_audit_matches_the_sync_contract() -> None:
    async def run() -> None:
        native = ScriptedNative({"a11y": _accessibility_audit_data()})
        browser = AsyncBrowser(_native_session=AsyncNativeSession(native=native))

        audit = await browser.diagnostics.accessibility(tags=("wcag2aa",))

        assert audit.violations[0].nodes[0].failure_summary
        assert _command_without_id(native.commands[0]) == {
            "action": "a11y",
            "tags": "wcag2aa",
        }

    asyncio.run(run())
