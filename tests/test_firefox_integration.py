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
    SessionOptions,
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
