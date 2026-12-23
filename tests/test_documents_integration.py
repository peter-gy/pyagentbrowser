from __future__ import annotations

import math
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, cast

import pytest

from agentbrowser import (
    ActionResult,
    BrowserError,
    ConfirmationRequired,
    EngineWarning,
    FormRefusedError,
    HistoryResult,
    SelectOption,
    SessionOptions,
    SnapshotDiff,
    SnapshotSpec,
    StaleRefError,
    Wait,
)
from tests.support.browser import (
    _browser,
    _data_url,
    _form_html,
)
from tests.support.browser_site import LocalSite
from tests.support.browser_site import local_site as local_site

pytestmark = pytest.mark.integration


def _write_frame_site(site: LocalSite) -> None:
    (site.root / "index.html").write_text(
        "<title>Host</title>"
        '<iframe title="Preview" hidden src="about:blank"></iframe>'
        '<iframe id="target" name="preview" title="Preview" src="/frame.html"></iframe>'
    )
    (site.root / "frame.html").write_text(
        "<title>Nested</title><h1>Nested frame</h1>"
        "<script>window.appState = 'preview-ready'</script>"
        '<iframe id="story" name="story" sandbox="allow-scripts" src="/story.html"></iframe>'
    )
    (site.root / "story.html").write_text(
        "<title>Story</title><button onclick=\"this.textContent='Changed'\">Change</button>"
        "<script>window.appState = 'story-ready'</script>"
        '<iframe id="deep" name="deep" '
        'srcdoc="<title>Deep</title><h2>Deep content</h2>'
        "<script>window.appState = &quot;deep-ready&quot;</script>"
        "<button onclick=&quot;this.textContent='Deep changed'&quot;>Deep action</button>"
        '"></iframe>'
        '<div style="height:2000px"></div>'
    )


def test_ref_action_returns_transition_evidence_across_the_native_boundary(
    chrome_path: Path,
) -> None:
    with _browser(chrome_path) as browser:
        browser.page.open(_data_url(_form_html()))
        browser.page.find.css("#name").fill("Ada")
        page = browser.page.observe()

        result = page.one(role="button", name="Greet").click()

        assert isinstance(result, ActionResult)
        assert result.action == "click"
        assert result.before is page
        assert result.target.name == "Greet"
        assert result.after.spec == page.spec
        assert isinstance(result.diff, SnapshotDiff)


def test_same_document_snapshots_preserve_refs_across_the_native_boundary(
    chrome_path: Path,
) -> None:
    with _browser(chrome_path) as browser:
        browser.page.set_content("<button onclick=\"this.dataset.clicked='true'\">Keep me</button>")
        first = browser.page.observe()
        retained = first.one(role="button", name="Keep me")
        second = browser.page.observe()

        assert second.one(role="button", name="Keep me").id == retained.id
        assert second.generation == first.generation
        result = retained.click()
        assert result.target is retained
        assert browser.page.evaluate("document.querySelector('button').dataset.clicked") == "true"


def test_click_that_opens_a_dialog_emits_the_engine_warning(chrome_path: Path) -> None:
    with _browser(chrome_path) as browser:
        browser.page.set_content(
            "<button onclick=\"this.textContent = confirm('Publish?') ? 'yes' : 'no'\">"
            "Publish</button>"
        )

        with pytest.warns(EngineWarning, match=r'confirm dialog is blocking the page: "Publish\?"'):
            browser.page.find.role("button").click()
        browser.dialogs.accept()

        assert browser.page.find.role("button").text() == "yes"


def test_snapshot_hints_select_one_of_several_same_named_controls(chrome_path: Path) -> None:
    rows = "".join(
        f"<li>Invoice {number} <button onclick=\"this.dataset.deleted='true'\">Delete</button></li>"
        for number in (41, 42)
    )
    with _browser(chrome_path) as browser:
        browser.page.set_content(f"<ul>{rows}</ul>")

        target = browser.page.observe().one(name="Delete", hint="Invoice 42")
        target.click()

        assert target.hint == "in:Invoice 42"
        assert browser.page.evaluate(
            "[...document.querySelectorAll('button')].map(b => b.dataset.deleted ?? null)"
        ) == [None, "true"]


def test_snapshot_hints_survive_bracketed_link_urls(chrome_path: Path) -> None:
    rows = "".join(
        f'<li>Invoice {name} <a href="/edit?ids[]={name}">Edit</a></li>' for name in ("A", "B")
    )
    with _browser(chrome_path) as browser:
        browser.page.set_content(f"<ul>{rows}</ul>")

        snapshot = browser.page.observe(SnapshotSpec(urls=True))
        edit = snapshot.one(role="link", name="Edit", hint="Invoice B")

        assert edit.hint == "in:Invoice B"
        assert f"ref={edit.id}, url=/edit?ids[]=B]" in snapshot.text


def test_native_snapshot_delta_reports_full_unchanged_and_changed_revisions(
    chrome_path: Path,
) -> None:
    buttons = "".join(f"<button>Item {index}</button>" for index in range(50))
    with _browser(chrome_path) as browser:
        browser.page.set_content(buttons)
        baseline = cast(
            dict[str, Any],
            browser.native.data("snapshot", interactive=True, delta=True, full=True),
        )
        unchanged = cast(
            dict[str, Any], browser.native.data("snapshot", interactive=True, delta=True)
        )
        browser.page.evaluate("document.querySelector('button').textContent = 'Updated item'")
        changed = cast(
            dict[str, Any], browser.native.data("snapshot", interactive=True, delta=True)
        )

    assert baseline["snapshot"]["kind"] == "full"
    assert unchanged["snapshot"] == {
        "kind": "unchanged",
        "baseRevision": 1,
        "revision": 2,
    }
    assert changed["snapshot"]["kind"] == "delta"
    assert changed["snapshot"]["baseRevision"] == 2
    assert changed["snapshot"]["revision"] == 3
    assert changed["snapshot"]["treeChange"]["lines"]


def test_scoped_snapshot_renders_controls_under_ignored_wrappers_once(chrome_path: Path) -> None:
    with _browser(chrome_path) as browser:
        browser.page.set_content(
            '<main id="scope"><div><div><button>Nested action</button></div></div></main>'
            "<button>Outside action</button>"
        )
        snapshot = browser.page.observe(SnapshotSpec(selector="#scope", interactive=False))

        assert snapshot.text.count('button "Nested action"') == 1
        assert "Outside action" not in snapshot.text
        assert snapshot.one(role="button", name="Nested action").name == "Nested action"


def test_scoped_snapshot_includes_shadow_root_controls(chrome_path: Path) -> None:
    with _browser(chrome_path) as browser:
        browser.page.set_content(
            '<scope-panel id="scope"><span>Slotted content</span></scope-panel>'
            "<button>Outside action</button>"
        )
        browser.page.evaluate(
            "document.querySelector('scope-panel').attachShadow({mode:'open'}).innerHTML = "
            "'<button>Shadow action</button><slot></slot>'"
        )
        snapshot = browser.page.observe(SnapshotSpec(selector="#scope", interactive=False))

        assert snapshot.one(role="button", name="Shadow action").name == "Shadow action"
        assert "Slotted content" in snapshot.text
        assert "Outside action" not in snapshot.text


def test_cdp_frame_resolution_uses_the_active_native_target(
    chrome_path: Path,
    local_site: LocalSite,
) -> None:
    _write_frame_site(local_site)
    with _browser(chrome_path) as browser:
        browser.page.open(f"{local_site.base_url}/index.html")
        frame = browser.cdp.frames.get(selector="#target")

        assert frame.url == f"{local_site.base_url}/frame.html"
        assert frame.evaluate("document.title") == "Nested"


def test_page_and_nested_frame_handles_keep_one_explicit_scope(
    chrome_path: Path,
    local_site: LocalSite,
) -> None:
    _write_frame_site(local_site)
    with _browser(chrome_path) as browser:
        browser.page.open(f"{local_site.base_url}/index.html")

        preview = browser.page.frames.get(selector="#target")
        preview.wait_for_text("Nested frame")
        assert {frame.frame_name for frame in preview.frames.tree()} == {"story", "deep"}
        story = preview.frames.get(selector="#story")
        deep = story.frames.get(selector="#deep")
        before = story.observe()
        result = before.one(role="button", name="Change").click(wait=Wait.text("Changed"))
        screenshot = story.capture.screenshot(
            local_site.root / "captures" / "story.png",
            wait_ms=0,
        )
        deep_screenshot = deep.capture.screenshot(
            local_site.root / "captures" / "deep.png",
            wait_ms=0,
        )
        movement = story.scroll.by(y=200)

        assert preview.title() == "Nested"
        assert preview.evaluate("window.appState") == "preview-ready"
        assert story.evaluate("window.appState") == "story-ready"
        assert deep.evaluate("Promise.resolve(window.appState)") == "deep-ready"
        assert story.title() == "Story"
        assert deep.title() == "Deep"
        assert deep.observe().one(role="heading", name="Deep content")
        deep_result = (
            deep.observe()
            .one(role="button", name="Deep action")
            .click(wait=Wait.text("Deep changed"))
        )
        assert deep_result.after.one(role="button", name="Deep changed")
        deep.find.css("button").click()
        deep.find.role("button", name="Deep changed").click()
        assert deep.find.css("button").text() == "Deep changed"
        with pytest.raises(BrowserError, match="Evaluation error"):
            deep.evaluate("throw new Error('deep failure')")
        assert result.after.one(role="button", name="Changed")
        assert movement.moved and movement.after.y > movement.before.y
        assert screenshot.scope is not None
        assert screenshot.scope.target_id
        assert screenshot.scope.frame_id == story.frame_id
        assert screenshot.scope.url == f"{local_site.base_url}/story.html"
        assert movement.scope.target_id == screenshot.scope.target_id
        assert movement.scope.frame_id == story.frame_id
        image = screenshot.pil(mode="RGB")
        assert 0 < image.width <= 300 and 0 < image.height <= 150
        pixels = cast(
            Iterable[tuple[int, int, int]],
            image.crop((0, 0, 140, 70)).get_flattened_data(),
        )
        assert any(sum(pixel) < 300 for pixel in pixels)
        deep_image = deep_screenshot.pil(mode="RGB")
        assert deep_image.width > 0 and deep_image.height > 0
        deep_pixels = cast(
            Iterable[tuple[int, int, int]],
            deep_image.get_flattened_data(),
        )
        assert any(sum(pixel) < 300 for pixel in deep_pixels)
        assert browser.page.title() == "Host"


def test_page_and_frame_evaluation_return_values_json_cannot_carry(
    chrome_path: Path,
    local_site: LocalSite,
) -> None:
    _write_frame_site(local_site)
    with _browser(chrome_path) as browser:
        browser.page.open(f"{local_site.base_url}/index.html")
        preview = browser.page.frames.get(selector="#target")

        for document in (browser.page, preview):
            assert math.isnan(document.evaluate("NaN"))
            assert document.evaluate("-Infinity") == -math.inf
            assert math.copysign(1.0, document.evaluate("-0")) == -1.0
            assert document.evaluate("2n ** 70n") == 2**70
            assert document.evaluate("undefined") is None
            assert document.evaluate("Promise.resolve(Infinity)") == math.inf


def test_completed_page_load_wait_returns_after_navigation(
    chrome_path: Path,
    local_site: LocalSite,
) -> None:
    with _browser(chrome_path) as browser:
        browser.page.open(local_site.base_url)
        browser.page.wait_for_load_state("load")


def test_implicit_accessible_roles_resolve_through_live_queries(
    chrome_path: Path,
) -> None:
    with _browser(chrome_path) as browser:
        browser.page.open(_data_url("<h2>Skills</h2>"))

        assert browser.page.find.role("heading", name="skills").text() == "Skills"


def test_confirmation_completes_ref_transition_evidence(chrome_path: Path) -> None:
    html = "<title>Confirmation</title><button id='delete'>Delete</button>"
    session = SessionOptions(
        session_id=f"confirm-{time.monotonic_ns()}",
        timeout=5.0,
        confirm_actions=("click",),
    )
    with _browser(chrome_path, session=session) as browser:
        browser.page.open(_data_url(html))
        ref = browser.page.observe().one(name="Delete")

        with pytest.raises(ConfirmationRequired) as required:
            ref.click()

        result = required.value.pending.confirm()
        assert isinstance(result, ActionResult)
        assert result.action == "click"
        assert result.target is ref
        assert result.after.spec == ref.snapshot.spec
        assert isinstance(result.diff, SnapshotDiff)


def test_click_confirmation_covers_a_semantic_query(chrome_path: Path) -> None:
    html = "<button onclick=\"document.title = 'Deleted'\">Delete</button>"
    session = SessionOptions(
        session_id=f"confirm-query-{time.monotonic_ns()}",
        timeout=5.0,
        confirm_actions=("click",),
    )
    with _browser(chrome_path, session=session) as browser:
        browser.page.open(_data_url(html))
        button = browser.page.find.role("button", name="Delete")

        assert button.text() == "Delete"
        with pytest.raises(ConfirmationRequired) as required:
            button.click()

        assert required.value.action == "getbyrole"
        assert required.value.policy_action == "click"
        assert browser.page.title() != "Deleted"
        required.value.pending.confirm()
        assert browser.page.title() == "Deleted"


def test_bound_page_gates_only_an_actual_target_switch(chrome_path: Path) -> None:
    session = SessionOptions(
        session_id=f"bound-page-policy-{time.monotonic_ns()}",
        confirm_actions=("tab_switch",),
    )
    with _browser(chrome_path, session=session) as browser:
        browser.page.set_content("<title>First</title>")
        first = browser.tabs.get(index=1)

        assert first.title() == "First"
        browser.tabs.new(_data_url("<title>Second</title>"))
        with pytest.raises(ConfirmationRequired) as required:
            first.title()

        assert required.value.data["action"] == "tab_switch"
        assert required.value.pending.confirm() == "First"


def test_pointer_input_reaches_refs_selectors_and_semantic_queries(chrome_path: Path) -> None:
    with _browser(chrome_path) as browser:
        browser.page.set_content(
            "<button>Target</button><script>"
            "window.seen = [];"
            "for (const type of ['click', 'dblclick', 'contextmenu'])"
            "  document.querySelector('button').addEventListener(type, event => {"
            "    event.preventDefault();"
            "    window.seen.push([type, event.shiftKey, event.altKey]);"
            "  });"
            "</script>"
        )

        def act(run: Callable[[], object]) -> object:
            browser.page.evaluate("window.seen = []")
            run()
            return browser.page.evaluate("window.seen")

        ref = browser.page.observe().one(role="button")
        css = browser.page.find.css("button")
        role = browser.page.find.role("button", name="Target")
        double = [["click", True, False], ["click", True, False], ["dblclick", True, False]]

        assert act(lambda: ref.click(button="right")) == [["contextmenu", False, False]]
        assert act(lambda: css.click(modifiers=("Alt",))) == [["click", False, True]]
        assert act(lambda: role.click(button="right")) == [["contextmenu", False, False]]
        for target in (ref, css, role):
            assert act(lambda target=target: target.dblclick(modifiers=("Shift",))) == double


def test_held_keys_apply_to_later_mouse_and_keyboard_input(chrome_path: Path) -> None:
    with _browser(chrome_path) as browser:
        browser.page.set_content(
            "<button style='position:fixed;left:0;top:0;width:80px;height:40px'>Target</button>"
            "<input style='margin-top:80px'><script>"
            "document.querySelector('button').onclick = event => window.shift = event.shiftKey;"
            "document.querySelector('input').onkeydown = event => window.code = event.code;"
            "</script>"
        )
        browser.page.find.css("input").click()

        browser.keyboard.down("Shift")
        browser.keyboard.press("a")
        browser.mouse.move(20, 20)
        browser.mouse.down()
        browser.mouse.up()
        browser.keyboard.up("Shift")

        assert browser.page.evaluate("window.code") == "KeyA"
        assert browser.page.evaluate("document.querySelector('input').value") == "A"
        assert browser.page.evaluate("window.shift") is True
        browser.mouse.down()
        browser.mouse.up()
        assert browser.page.evaluate("window.shift") is False


def test_select_matches_native_and_aria_controls_and_reports_refusals(chrome_path: Path) -> None:
    with _browser(chrome_path) as browser:
        browser.page.set_content(
            "<select aria-label='Plan'><option value='f'>Free<option value='p'>Pro</select>"
            "<div role='combobox' aria-label='Size' tabindex='0' aria-expanded='false'"
            " aria-controls='sizes' onclick=\"document.getElementById('sizes').hidden = false\">"
            "</div><div id='sizes' role='listbox' hidden>"
            "<div role='option' onclick=\"document.body.dataset.size = 'S'\">Small</div></div>"
            "<input aria-label='Locked' readonly value='kept'>"
        )
        snapshot = browser.page.observe()
        plan = snapshot.one(role="combobox", name="Plan")

        plan.select("Pro", by="label")
        assert plan.input_value() == "p"
        snapshot.one(role="combobox", name="Size").select("Small")
        assert browser.page.evaluate("document.body.dataset.size") == "S"

        with pytest.raises(FormRefusedError) as missing:
            plan.select("Gold")
        assert missing.value.reason == "option_not_found"
        assert missing.value.options == (SelectOption("f", "Free"), SelectOption("p", "Pro"))
        assert plan.input_value() == "p"

        with pytest.raises(FormRefusedError) as locked:
            browser.page.find.label("Locked").fill("changed")
        assert locked.value.reason == "read_only"


def test_observed_action_waits_for_the_request_it_starts(
    chrome_path: Path, local_site: LocalSite
) -> None:
    (local_site.root / "index.html").write_text(
        "<button>Save</button><output></output><script>"
        "document.querySelector('button').onclick = async () => {"
        "  const response = await fetch('/missing.json?token=secret');"
        "  document.querySelector('output').textContent = 'Status ' + response.status;"
        "  setTimeout(() => { throw new Error('render failed') });"
        "}</script>"
    )
    with _browser(chrome_path) as browser:
        browser.page.open(f"{local_site.base_url}/index.html")
        before = browser.page.observe(SnapshotSpec(interactive=False))
        save = before.one(role="button", name="Save")

        result = save.click(observe=True)

        assert result.observation is not None
        network = result.observation.network
        assert network is not None and network.settled
        assert [(item.method, item.url, item.status) for item in network.failed] == [
            ("GET", "/missing.json", 404)
        ]
        assert any("render failed" in error for error in result.observation.page_errors)
        assert "Status 404" in result.after.text
        assert result.after.generation == before.generation
        assert save.text() == "Save"


def test_history_restores_refs_from_the_back_forward_cache(
    chrome_path: Path, local_site: LocalSite
) -> None:
    (local_site.root / "list.html").write_text(
        "<title>List</title><button onclick=\"document.title = 'Clicked'\">Open</button>"
    )
    (local_site.root / "item.html").write_text("<title>Item</title><button>Buy</button>")
    with _browser(chrome_path) as browser:
        page = browser.page
        page.open(f"{local_site.base_url}/list.html")
        button = page.observe().one(role="button", name="Open")
        page.open(f"{local_site.base_url}/item.html")
        with pytest.raises(StaleRefError):
            button.click()

        returned = page.back()

        assert returned == HistoryResult(f"{local_site.base_url}/list.html", refs_valid=True)
        button.click()
        assert page.title() == "Clicked"


def test_snapshot_scopes_to_the_open_modal_and_to_every_selector_match(
    chrome_path: Path,
) -> None:
    with _browser(chrome_path) as browser:
        browser.page.set_content(
            "<ul><li class='row'><button>First</button></li>"
            "<li class='row'><button>Second</button></li></ul><button>Outside</button>"
        )
        rows = browser.page.observe(SnapshotSpec(selector=".row"))
        assert [ref.name for ref in rows.all(role="button")] == ["First", "Second"]

        browser.page.evaluate(
            "document.body.insertAdjacentHTML('beforeend',"
            " `<div role='dialog' aria-modal='true' aria-label='Confirm'"
            " style='position:fixed;inset:0;background:white'><button>Accept</button></div>`)"
        )

        assert [ref.name for ref in browser.page.observe().all(role="button")] == ["Accept"]


def test_upload_reads_relative_paths_from_the_python_directory(
    chrome_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "report.csv").write_text("name\nAda\n")
    monkeypatch.chdir(tmp_path)
    with _browser(chrome_path) as browser:
        browser.page.set_content("<input type='file' aria-label='Report'><input id='text'>")

        browser.page.upload("input[type=file]", "report.csv")

        names = "[...document.querySelector('input').files].map(file => file.name)"
        assert browser.page.evaluate(names) == ["report.csv"]
        for selector, file, code in (
            ("input[type=file]", "missing.csv", "file_not_found"),
            ("#text", "report.csv", "not_file_input"),
        ):
            with pytest.raises(BrowserError) as refused:
                browser.page.upload(selector, file)
            assert refused.value.code == code


def test_measured_scroll_jumps_on_a_smooth_scrolling_page(chrome_path: Path) -> None:
    with _browser(chrome_path) as browser:
        browser.page.set_content(
            "<style>html { scroll-behavior: smooth }</style><div style='height:4000px'></div>"
        )

        movement = browser.page.scroll.by(y=600)

        assert (movement.before.y, movement.after.y) == (0, 600)


def test_background_tab_modes_are_listed_and_released(
    chrome_path: Path, local_site: LocalSite
) -> None:
    (local_site.root / "index.html").write_text("<title>Feed</title>")
    with _browser(chrome_path) as browser:
        browser.page.open(f"{local_site.base_url}/index.html")
        feed = browser.page
        browser.tabs.new(f"{local_site.base_url}/index.html", label="second")

        browser.tabs.keep("frozen", id=feed.target_id)
        assert {tab.label: tab.keep for tab in browser.tabs.list()} == {
            None: "frozen",
            "second": "throttled",
        }

        assert feed.title() == "Feed"
        with pytest.raises(BrowserError, match="active tab"):
            browser.tabs.keep("frozen")
