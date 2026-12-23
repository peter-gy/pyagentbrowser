from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from agentbrowser import (
    BrowserError,
    ConfirmationRequired,
    RestoreOptions,
    StateClearResult,
    StateLoadResult,
)
from tests.support.browser import _browser, _session
from tests.support.browser_site import LocalSite
from tests.support.browser_site import local_site as local_site

pytestmark = pytest.mark.integration


def test_cookie_attributes_round_trip_through_the_native_engine(
    chrome_path: Path, local_site: LocalSite
) -> None:
    (local_site.root / "index.html").write_text("<title>App</title>")
    with _browser(chrome_path) as browser:
        browser.page.open(f"{local_site.base_url}/index.html")
        browser.cookies.set("session", "abc", http_only=True, same_site="Strict")

        (cookie,) = browser.cookies.get()

        assert (cookie.name, cookie.value, cookie.domain, cookie.path) == (
            "session",
            "abc",
            "127.0.0.1",
            "/",
        )
        assert cookie.http_only is True
        assert cookie.same_site == "Strict"
        assert cookie.session is True
        assert cookie.expires == -1


def test_state_load_restores_storage_for_the_active_origin(
    chrome_path: Path, local_site: LocalSite, tmp_path: Path
) -> None:
    (local_site.root / "index.html").write_text("<title>App</title>")
    page_url = f"{local_site.base_url}/index.html"
    with _browser(chrome_path) as browser:
        browser.page.open(page_url)
        browser.storage.set("theme", "dark")
        state_path = browser.state.save(tmp_path / "state.json")

    with _browser(chrome_path) as browser:
        browser.page.open(page_url)

        result = browser.state.load(state_path)

        assert result == StateLoadResult(path=state_path, skipped_origins=())
        assert browser.storage.get("theme") == "dark"


def test_state_files_are_listed_described_and_cleared_by_restore_key(
    chrome_path: Path, local_site: LocalSite
) -> None:
    (local_site.root / "index.html").write_text("<title>App</title>")
    session = _session("state-files")
    key = session.session_id or ""
    session = replace(session, restore=RestoreOptions(key, save="never"))
    with _browser(chrome_path, session=session) as browser:
        browser.page.open(f"{local_site.base_url}/index.html")
        browser.cookies.set("session", "abc")
        browser.storage.set("theme", "dark")
        path = browser.state.save()

        saved = next(file for file in browser.state.list() if file.path == path)
        details = browser.state.show(path)

        assert (saved.filename, saved.size) == (path.name, path.stat().st_size)
        assert abs(saved.modified.timestamp() - path.stat().st_mtime) < 1
        assert (details.cookie_count, details.origin_count) == (1, 1)
        assert details.state["cookies"][0]["value"] == "abc"
        assert browser.state.clear(restore_key=key[:-1]).deleted == 0
        assert browser.state.clear(restore_key=key) == StateClearResult(deleted=1)
        assert not path.exists()


def test_storage_get_reads_every_entry_of_an_area(chrome_path: Path, local_site: LocalSite) -> None:
    (local_site.root / "index.html").write_text("<title>App</title>")
    with _browser(chrome_path) as browser:
        browser.page.open(f"{local_site.base_url}/index.html")
        browser.storage.set("theme", "dark")
        browser.storage.set("__proto__", "kept")

        assert browser.storage.get() == {"theme": "dark", "__proto__": "kept"}
        assert browser.storage.get(area="session") == {}
        assert browser.storage.get("missing") is None


@pytest.mark.parametrize("entry", ["state", "cookies_get"])
def test_confirmation_entry_names_an_action_or_its_category(chrome_path: Path, entry: str) -> None:
    session = replace(_session("state-confirm"), confirm_actions=(entry,))
    with _browser(chrome_path, session=session) as browser:
        with pytest.raises(ConfirmationRequired) as required:
            browser.cookies.get()

        assert required.value.policy_action == "cookies_get"
        assert required.value.pending.confirm() == ()
        with pytest.raises(ConfirmationRequired):
            browser.native.data("cookies_get")


def test_policy_category_denies_typed_and_raw_calls(chrome_path: Path, tmp_path: Path) -> None:
    policy = tmp_path / "policy.json"
    policy.write_text(json.dumps({"default": "allow", "deny": ["state", "eval"]}))
    session = replace(_session("state-policy"), action_policy=policy)
    with _browser(chrome_path, session=session) as browser:
        for call in (
            browser.cookies.get,
            browser.state.list,
            lambda: browser.page.evaluate("1"),
            lambda: browser.page.wait_for_function("true"),
            lambda: browser.native.data("cookies_get"),
            lambda: browser.native.data("waitforfunction", expression="true"),
        ):
            with pytest.raises(BrowserError, match="denied by policy"):
                call()
        assert browser.page.title() == ""
