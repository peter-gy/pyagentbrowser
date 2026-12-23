from __future__ import annotations

import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from agentbrowser import (
    Browser,
    BrowserError,
    LaunchOptions,
    RestoreOptions,
    SessionOptions,
    StaleRefError,
    UnsupportedActionError,
    Wait,
)
from tests.support.browser import _free_port, _session, _stop_process
from tests.support.browser_site import LocalSite
from tests.support.browser_site import local_site as local_site

pytestmark = [pytest.mark.integration, pytest.mark.firefox]

PAGE = """
<!doctype html>
<title>Firefox page</title>
<button onclick="this.textContent = 'Done'">Run</button>
<iframe name="preview" src="frame.html"></iframe>
"""
FRAME = "<!doctype html><title>Preview</title><button>Inside</button>"


@pytest.fixture
def page_url(local_site: LocalSite) -> str:
    (local_site.root / "index.html").write_text(PAGE)
    (local_site.root / "frame.html").write_text(FRAME)
    return f"{local_site.base_url}/index.html"


@pytest.fixture
def firefox(firefox_path: Path) -> Iterator[Browser]:
    options = LaunchOptions(engine="firefox", executable_path=firefox_path)
    session = SessionOptions(session_id=_session("firefox").session_id, timeout=15)
    with Browser.launch(options, session=session) as browser:
        yield browser


def test_firefox_launch_navigates_and_evaluates(firefox: Browser, page_url: str) -> None:
    firefox.page.open(page_url)

    assert firefox.page.title() == "Firefox page"
    assert firefox.page.url() == page_url
    assert "Firefox/" in str(firefox.page.evaluate("navigator.userAgent"))
    assert firefox.session.status().engine == "firefox"


def test_firefox_ref_click_returns_its_transition(firefox: Browser, page_url: str) -> None:
    firefox.page.open(page_url)
    before = firefox.page.observe()

    result = before.one(role="button", name="Run").click(wait=Wait.text("Done"))

    assert result.before is before
    assert result.after.one(role="button", name="Done").name == "Done"
    assert result.diff.changed is True


def test_firefox_tab_handles_stay_bound(firefox: Browser, page_url: str) -> None:
    firefox.page.open(page_url)
    first = firefox.page

    firefox.tabs.open(page_url.replace("index", "frame"), label="preview")
    second = firefox.tabs.get(label="preview")
    second.wait_for_load_state()

    assert second.title() == "Preview"
    assert first.title() == "Firefox page"
    assert len(firefox.tabs.list()) == 2


def test_firefox_frame_observes_its_own_document(firefox: Browser, page_url: str) -> None:
    firefox.page.open(page_url)

    frame = firefox.page.frames.get(name="preview")

    assert frame.evaluate("document.title") == "Preview"
    assert frame.observe().one(role="button").name == "Inside"


def test_firefox_captures_a_screenshot(firefox: Browser, page_url: str, tmp_path: Path) -> None:
    firefox.page.open(page_url)
    target = tmp_path / "page.png"

    firefox.page.capture.screenshot(target)

    assert target.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")


def test_firefox_refuses_chrome_only_actions(firefox: Browser, page_url: str) -> None:
    firefox.page.open(page_url)

    with pytest.raises(UnsupportedActionError) as audit:
        firefox.diagnostics.accessibility()
    with pytest.raises(UnsupportedActionError) as direct:
        firefox.cdp.evaluate("document.title")

    assert audit.value.action == "a11y"
    assert direct.value.action == "cdp_url"
    assert firefox.page.title() == "Firefox page"


def test_firefox_ref_rejects_a_replacement_element(firefox: Browser, page_url: str) -> None:
    firefox.page.open(page_url)
    reference = firefox.page.observe().one(role="button", name="Run")
    firefox.page.evaluate(
        "document.querySelector('button').outerHTML = "
        "'<button onclick=\"window.replaced = true\">Run</button>'"
    )

    with pytest.raises(StaleRefError):
        reference.click()

    assert firefox.page.evaluate("Boolean(window.replaced)") is False


def test_firefox_annotated_capture_keeps_held_refs(
    firefox: Browser, page_url: str, tmp_path: Path
) -> None:
    firefox.page.open(page_url)
    reference = firefox.page.observe().one(role="button", name="Run")

    captured = firefox.page.capture.screenshot(tmp_path / "labels.png", annotate=True)

    assert any(label.name == "Run" for label in captured.annotations)
    assert reference.text() == "Run"


def test_firefox_frame_evidence_names_the_frame(firefox: Browser, page_url: str) -> None:
    firefox.page.open(page_url)
    frame = firefox.page.frames.get(name="preview")
    frame.wait_for_url("**/frame.html", timeout_ms=5_000)

    assert frame.observe().url == page_url.replace("index", "frame")
    assert frame.geometry().scope.url == page_url.replace("index", "frame")


def test_firefox_reports_unsupported_options_with_one_error(
    firefox: Browser, page_url: str, tmp_path: Path
) -> None:
    firefox.page.open(page_url)

    with pytest.raises(UnsupportedActionError):
        firefox.page.capture.screenshot_if_changed(tmp_path / "changed.png")
    with pytest.raises(UnsupportedActionError):
        firefox.emulation.media(media="print")


def test_firefox_session_saves_its_state_while_idle(firefox_path: Path, page_url: str) -> None:
    key = f"firefox-autosave-{time.monotonic_ns()}"
    session = SessionOptions(
        session_id=key,
        restore=RestoreOptions(key, save="always", autosave_interval_ms=100),
    )
    options = LaunchOptions(engine="firefox", executable_path=firefox_path)
    with Browser.launch(options, session=session) as browser:
        browser.page.open(page_url)
        browser.page.evaluate("localStorage.setItem('kept', 'yes')")
        deadline = time.monotonic() + 15
        while browser.session.status().save_status != "saved":
            assert time.monotonic() < deadline, browser.session.status()
            time.sleep(0.2)
        browser.state.clear(restore_key=key)


def test_attached_firefox_survives_close(firefox_path: Path, tmp_path: Path) -> None:
    port = _free_port()
    process = subprocess.Popen(
        [
            str(firefox_path),
            "--headless",
            "--no-remote",
            "--profile",
            str(tmp_path),
            "--remote-debugging-port",
            str(port),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(2):
            with _attach(port) as browser:
                assert browser.session.status().engine == "firefox"
                assert browser.page.evaluate("1 + 1") == 2
            assert process.poll() is None
    finally:
        _stop_process(process)


def _attach(port: int, timeout: float = 20.0) -> Browser:
    deadline = time.monotonic() + timeout
    while True:
        try:
            return Browser.attach(port, session=_session("firefox-attach"))
        except BrowserError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.2)
