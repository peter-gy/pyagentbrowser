from __future__ import annotations

import subprocess
import time
from dataclasses import replace
from pathlib import Path

import pytest

from agentbrowser import (
    Browser,
    BrowserError,
    ConfirmationRequired,
    LaunchOptions,
    SessionOptions,
    SnapshotSpec,
    StaleRefError,
)
from tests.support.browser import (
    _browser,
    _free_port,
    _session,
    _stop_process,
    _wait_for_cdp,
)
from tests.support.browser_site import LocalSite
from tests.support.browser_site import local_site as local_site

pytestmark = pytest.mark.integration

BUTTON = "<!doctype html><title>{0}</title><button onclick=\"this.textContent='Done'\">{0}</button>"


def _tabs(browser: Browser, site: LocalSite) -> None:
    for name in ("first", "second"):
        (site.root / f"{name}.html").write_text(BUTTON.format(name))
        browser.tabs.open(f"{site.base_url}/{name}.html", label=name)
        browser.tabs.get(label=name).wait_for_text(name)


def _frame_page(site: LocalSite) -> str:
    (site.root / "frame.html").write_text("<!doctype html><title>Frame</title><p>Inside</p>")
    (site.root / "index.html").write_text(
        "<!doctype html><title>Host</title><iframe name='inner' src='/frame.html'></iframe>"
    )
    return f"{site.base_url}/index.html"


def test_refs_of_two_bound_tabs_stay_usable(chrome_path: Path, local_site: LocalSite) -> None:
    with _browser(chrome_path) as browser:
        _tabs(browser, local_site)
        first, second = (browser.tabs.get(label=label) for label in ("first", "second"))
        first_ref = first.observe().one(role="button")
        second_ref = second.observe().one(role="button")

        clicked = first_ref.click()

        assert clicked.after.one(role="button").name == "Done"
        assert second_ref.text() == "second"
        assert first_ref.text() == "Done"


def test_refs_of_a_frozen_tab_work_after_returning_to_it(
    chrome_path: Path, local_site: LocalSite
) -> None:
    with _browser(chrome_path) as browser:
        _tabs(browser, local_site)
        first, second = (browser.tabs.get(label=label) for label in ("first", "second"))
        reference = first.observe().one(role="button")
        assert second.title() == "second"
        browser.tabs.keep("frozen", label="first")
        started = time.monotonic()

        clicked = reference.click()

        assert clicked.after.one(role="button").name == "Done"
        assert time.monotonic() - started < 5


def test_a_tab_that_navigated_in_the_background_expires_its_refs(
    chrome_path: Path, local_site: LocalSite
) -> None:
    with _browser(chrome_path) as browser:
        _tabs(browser, local_site)
        first, second = (browser.tabs.get(label=label) for label in ("first", "second"))
        first.evaluate("setTimeout(() => location.replace('/first.html?reloaded'), 200)")
        reference = first.observe().one(role="button")
        second.observe()
        first.wait_for_url("**/first.html?reloaded")

        with pytest.raises(StaleRefError, match="Observe the page again"):
            reference.click()


def test_frame_waits_and_evidence_follow_the_frame(
    chrome_path: Path, local_site: LocalSite
) -> None:
    with _browser(chrome_path) as browser:
        browser.page.open(_frame_page(local_site))
        frame = browser.page.frames.get(name="inner")

        frame.evaluate("history.replaceState(null, '', '#/details')")
        frame.wait_for_url("**/frame.html#/details", timeout_ms=2_000)
        frame.wait_for_load_state("load")
        snapshot = frame.observe(SnapshotSpec(interactive=False))

        assert snapshot.url == f"{local_site.base_url}/frame.html#/details"
        assert browser.page.observe().url == f"{local_site.base_url}/index.html"
        with pytest.raises(BrowserError, match="Network idle covers the whole page"):
            browser.native.data("waitforloadstate", state="networkidle", _frameId=frame.frame_id)


def test_url_diff_captures_pages_after_a_frame_command(
    chrome_path: Path, local_site: LocalSite
) -> None:
    with _browser(chrome_path) as browser:
        browser.page.open(_frame_page(local_site))
        assert browser.page.frames.get(name="inner").title() == "Frame"

        result = browser.diff.url(
            f"{local_site.base_url}/index.html",
            f"{local_site.base_url}/frame.html",
            screenshot=True,
        )

        assert result.snapshot.changed


def test_snapshot_diff_rejects_options_the_last_snapshot_did_not_use(chrome_path: Path) -> None:
    with _browser(chrome_path) as browser:
        browser.page.set_content("<p>Before</p><button>Run</button>")
        browser.page.observe()
        browser.page.evaluate("document.querySelector('p').textContent = 'After'")

        with pytest.raises(BrowserError) as mismatch:
            browser.diff.snapshot(spec=SnapshotSpec(interactive=False))

        assert mismatch.value.code == "baseline_mismatch"


def test_confirmed_action_switches_to_another_allowed_tab(
    chrome_path: Path, local_site: LocalSite
) -> None:
    session = replace(
        _session("allowed-switch"),
        allowed_domains=("127.0.0.1",),
        confirm_actions=("tab_switch",),
    )
    with _browser(chrome_path, session=session) as browser:
        for name in ("first", "second"):
            (local_site.root / f"{name}.html").write_text(BUTTON.format(name))
        browser.page.open(f"{local_site.base_url}/first.html")
        first = browser.page
        browser.tabs.new(f"{local_site.base_url}/second.html")

        with pytest.raises(ConfirmationRequired) as required:
            first.title()

        assert required.value.policy_action == "tab_switch"
        assert required.value.pending.confirm() == "first"


def test_interrupted_switch_reports_the_tab_it_reached(
    chrome_path: Path, local_site: LocalSite
) -> None:
    with _browser(chrome_path) as browser:
        _tabs(browser, local_site)
        first = browser.tabs.get(label="first")

        response = browser.native.execute(
            "evaluate",
            script="new Promise(() => {})",
            _targetId=first.target_id,
            _timeoutMs=1_000,
        )

        assert response.raw["code"] == "execution_timeout"
        assert response.raw["targetId"] == first.target_id
        assert response.raw["scopeSwitched"] is True


@pytest.mark.filterwarnings("ignore:New tab .* opened in the background")
def test_pinned_tab_refuses_another_session(chrome_path: Path, tmp_path: Path) -> None:
    port = _free_port()
    process = subprocess.Popen(
        [
            str(chrome_path),
            "--headless=new",
            "--no-sandbox",
            "--no-first-run",
            f"--remote-debugging-port={port}",
            f"--user-data-dir={tmp_path / 'profile'}",
            "about:blank",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        assert _wait_for_cdp(port)
        stamp = time.monotonic_ns()
        with Browser.attach(port, session=SessionOptions(session_id=f"peer-{stamp}")) as peer:
            # The peer can discover a tab right before its owner records the pin.
            for attempt in range(6):
                owner_name = f"owner-{stamp}-{attempt}"
                with Browser.attach(
                    port, session=SessionOptions(session_id=owner_name, pin_tab=True)
                ) as owner:
                    pinned = owner.tabs.open(f"data:text/html,<title>Owned {attempt}</title>")
                    for take in (peer.tabs.switch, peer.tabs.close):
                        with pytest.raises(BrowserError, match=owner_name) as locked:
                            take(id=_peer_tab(peer, pinned.target_id))
                        assert locked.value.code == "tab_locked"
                switched = peer.tabs.switch(id=_peer_tab(peer, pinned.target_id))
                assert switched.title == f"Owned {attempt}"
    finally:
        _stop_process(process)


def _peer_tab(peer: Browser, target_id: str) -> str:
    return next(tab.id for tab in peer.tabs.list() if tab.target_id == target_id)


def test_local_browser_launches_under_a_name_that_was_attached(
    chrome_path: Path, local_site: LocalSite
) -> None:
    session = _session("reattached")
    with _browser(chrome_path) as running:
        endpoint = running.native.data("cdp_url")["cdpUrl"]
        attached = Browser.attach(str(endpoint), session=session)
        assert attached.page.evaluate("1 + 1") == 2
        del attached

    with Browser.launch(LaunchOptions(executable_path=chrome_path), session=session) as local:
        local.page.open(local_site.base_url)
        assert local.page.url().startswith(local_site.base_url)
