from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from fakes import ScriptedNative
from support.sdk import _browser, _command_without_id

from agentbrowser import (
    AsyncBrowser,
    AsyncFrame,
    Browser,
    DocumentScope,
    ElementGeometry,
    Frame,
    FrameLookupError,
    HistoryResult,
    NativeParseError,
    Page,
    ScrollResult,
)
from agentbrowser.transport.async_ import AsyncNativeSession

pytestmark = pytest.mark.sdk_dx


PREVIEW = {
    "frameId": "preview",
    "parentFrameId": "main",
    "name": "preview",
    "url": "https://example.com/preview",
}
STORY = {
    "frameId": "story",
    "parentFrameId": "preview",
    "name": "story",
    "url": "https://example.com/story",
}


@pytest.mark.parametrize("browser_type,frame_type", [(Browser, Frame), (AsyncBrowser, AsyncFrame)])
def test_frame_handles_require_explicit_identity(browser_type: Any, frame_type: Any) -> None:
    browser = browser_type()
    with pytest.raises(TypeError, match="frame_id"):
        frame_type(browser._executor)
    for frame_id in (None, "", " ", 0):
        with pytest.raises(ValueError, match="non-empty string"):
            frame_type(browser._executor, frame_id=frame_id)


def test_page_and_frame_handles_apply_explicit_native_scope() -> None:
    def frame_reply(command: dict[str, Any]) -> dict[str, Any]:
        if command.get("list"):
            return {"frames": [PREVIEW, STORY]}
        return {"frame": "preview", "frameId": "preview"}

    def evaluate_reply(command: dict[str, Any]) -> dict[str, Any]:
        if "querySelector" in command["script"]:
            return {"result": 1}
        return {"result": "Preview", "origin": "https://example.com/preview"}

    native = ScriptedNative(
        {
            "frame": frame_reply,
            "snapshot": {
                "snapshot": "button Save [ref=e1]",
                "origin": "https://example.com/preview",
                "refs": {"e1": {"role": "button", "name": "Save"}},
            },
            "evaluate": evaluate_reply,
        }
    )
    browser = _browser(native)

    assert isinstance(browser.page, Page)
    frame = browser.page.frames.get(selector="#preview")
    snapshot = frame.observe()
    title = frame.evaluate("document.title")

    assert isinstance(frame, Frame)
    assert frame.frame_id == "preview"
    assert snapshot.document == frame
    assert snapshot.one(role="button", name="Save").content_frame
    assert title == "Preview"
    assert native.commands[0]["_frameId"] == ""
    assert native.commands[1]["_frameId"] == ""
    assert native.commands[2]["_frameId"] == ""
    assert native.commands[3]["_frameId"] == "preview"
    assert native.commands[4]["_frameId"] == "preview"


def test_frame_tree_binds_each_descendant_to_its_parent() -> None:
    native = ScriptedNative(
        {
            "frame": lambda command: {
                "frames": [STORY] if command["_frameId"] == "preview" else [PREVIEW, STORY]
            }
        }
    )
    browser = _browser(native)

    preview, story = browser.page.frames.tree()

    assert (preview.frame_id, preview.parent_frame_id) == ("preview", "main")
    assert (story.frame_id, story.parent_frame_id) == ("story", "preview")
    assert [frame.frame_id for frame in preview.frames.tree()] == ["story"]


@pytest.mark.parametrize("field", ["frameId", "parentFrameId", "name", "url"])
def test_frame_tree_rejects_a_frame_without_a_required_field(field: str) -> None:
    frame = {key: value for key, value in PREVIEW.items() if key != field}
    browser = _browser(ScriptedNative({"frame": {"frames": [frame]}}))

    with pytest.raises(NativeParseError, match=field):
        browser.page.frames.tree()


def test_frame_lookup_error_exposes_reason_and_bounded_candidates() -> None:
    native = ScriptedNative({"frame": {"frames": [PREVIEW, STORY]}})
    browser = _browser(native)

    with pytest.raises(FrameLookupError) as missing:
        browser.page.frames.get(name="missing")

    assert missing.value.reason == "not_found"
    assert missing.value.candidates == (
        "preview name='preview' url='https://example.com/preview'",
        "story name='story' url='https://example.com/story'",
    )


def test_frame_selector_rejects_multiple_iframe_elements() -> None:
    native = ScriptedNative(
        {
            "frame": {"frames": [PREVIEW, STORY]},
            "evaluate": {"result": 2},
        }
    )
    browser = _browser(native)

    with pytest.raises(FrameLookupError) as ambiguous:
        browser.page.frames.get(selector="iframe[title='Preview']")

    assert ambiguous.value.reason == "ambiguous"


def test_frame_command_maps_detached_context_failure() -> None:
    native = ScriptedNative(
        {
            "evaluate": {
                "success": False,
                "code": "frame_detached",
                "error": "frame execution context detached",
            }
        }
    )
    browser = _browser(native)
    frame = Frame(browser._executor, frame_id="detached")

    with pytest.raises(FrameLookupError) as detached:
        frame.evaluate("document.title")

    assert detached.value.reason == "detached"


def test_scroll_returns_measured_scope_and_offsets() -> None:
    native = ScriptedNative(
        {
            "evaluate": {
                "result": {"before": {"x": 0, "y": 100}, "after": {"x": 0, "y": 700}},
                "origin": "https://example.com",
                "targetId": "A" * 16,
            }
        }
    )
    browser = _browser(native)

    result = browser.page.scroll.by(y=600, selector="#results")

    assert isinstance(result, ScrollResult)
    assert result.container == "#results"
    assert result.before.y == 100
    assert result.after.y == 700
    assert result.moved
    assert result.scope.target_id == "A" * 16


def test_geometry_reports_bounds_and_overflow() -> None:
    native = ScriptedNative(
        {
            "evaluate": {
                "result": {
                    "x": 10,
                    "y": 20,
                    "width": 390,
                    "height": 844,
                    "clientWidth": 390,
                    "clientHeight": 844,
                    "scrollWidth": 420,
                    "scrollHeight": 1200,
                },
                "origin": "https://example.com",
                "targetId": "A" * 16,
            }
        }
    )
    browser = _browser(native)

    geometry = browser.page.geometry("main")

    assert isinstance(geometry, ElementGeometry)
    assert geometry.overflows_x and geometry.overflows_y
    assert geometry.scope == DocumentScope("A" * 16, url="https://example.com")


def test_async_frame_handles_apply_the_same_explicit_scope() -> None:
    def frame_reply(command: dict[str, Any]) -> dict[str, Any]:
        if command.get("list"):
            return {"frames": [PREVIEW, STORY]}
        return {"frame": "preview", "frameId": "preview"}

    def evaluate_reply(command: dict[str, Any]) -> dict[str, Any]:
        if "querySelector" in command["script"]:
            return {"result": 1}
        return {"result": "Preview", "origin": "https://example.com/preview"}

    native = ScriptedNative(
        {
            "frame": frame_reply,
            "evaluate": evaluate_reply,
        },
        default={},
    )

    async def run() -> None:
        browser = AsyncBrowser(_native_session=AsyncNativeSession(native=native))
        frame = await browser.page.frames.get(selector="#preview")

        assert isinstance(frame, AsyncFrame)
        assert await frame.evaluate("document.title") == "Preview"
        assert native.commands[-1]["_frameId"] == "preview"
        await browser.close()

    asyncio.run(run())


def test_history_reports_whether_earlier_refs_still_work() -> None:
    native = ScriptedNative(
        {
            "back": {"url": "https://example.com/list", "refsValid": True},
            "forward": {"url": "https://example.com/item", "refsValid": False},
        }
    )
    page = _browser(native).page

    assert page.back() == HistoryResult("https://example.com/list", refs_valid=True)
    assert page.forward() == HistoryResult("https://example.com/item", refs_valid=False)


def test_upload_resolves_relative_paths_against_the_python_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    native = ScriptedNative({"upload": {"uploaded": 2, "selector": "#files"}})

    _browser(native).page.upload("#files", "report.csv", tmp_path / "notes.txt")

    assert _command_without_id(native.commands[0]) == {
        "action": "upload",
        "selector": "#files",
        "files": [str(tmp_path / "report.csv"), str(tmp_path / "notes.txt")],
    }
