from __future__ import annotations

import asyncio
from typing import Any, cast

import pytest

from agentbrowser import (
    AsyncBrowser,
    Browser,
    LaunchOptions,
    ProxyConfig,
    RestoreOptions,
    SessionOptions,
)

pytestmark = pytest.mark.sdk_dx


@pytest.mark.parametrize(
    "factory,error,match",
    [
        (lambda: Browser.attach(0), ValueError, "port"),
        (lambda: Browser.attach(cast(Any, None)), TypeError, "endpoint"),
        (lambda: Browser.attach("9222"), ValueError, "endpoint URL"),
        (lambda: Browser.attach("ftp://127.0.0.1:9222"), ValueError, "endpoint URL"),
        (lambda: Browser.attach("ws://127.0.0.1:9222/#page"), ValueError, "fragment"),
        (
            lambda: Browser.attach(9222, headers=cast(Any, {"Authorization": 1})),
            TypeError,
            "headers",
        ),
        (
            lambda: Browser.attach(9222, capabilities=cast(Any, ["firefox"])),
            TypeError,
            "capabilities",
        ),
        (lambda: SessionOptions(timeout=-1), ValueError, "timeout"),
        (lambda: SessionOptions(session_id="../other"), ValueError, "Invalid session_id"),
        (lambda: SessionOptions(session_id=""), ValueError, "Invalid session_id"),
        (lambda: SessionOptions(allowed_domains=("",)), ValueError, "allowed_domains"),
        (lambda: SessionOptions(allowed_domains=(",",)), ValueError, "allowed_domains"),
        (lambda: SessionOptions(allowed_domains=()), ValueError, "at least one domain"),
        (
            lambda: SessionOptions(allowed_domains=cast(Any, "example.com")),
            TypeError,
            "allowed_domains",
        ),
        (lambda: SessionOptions(confirm_actions=cast(Any, "click")), TypeError, "confirm_actions"),
        (lambda: SessionOptions(pin_tab=cast(Any, 1)), TypeError, "pin_tab"),
        (lambda: LaunchOptions(extensions=cast(Any, "extension")), TypeError, "extensions"),
        (lambda: LaunchOptions(args=cast(Any, "--headless")), TypeError, "args"),
        (lambda: LaunchOptions(ca_cert=""), ValueError, "ca_cert"),
        (lambda: LaunchOptions(engine=cast(Any, "netscape")), ValueError, "unknown engine"),
        (lambda: LaunchOptions(provider=" "), ValueError, "provider"),
        (lambda: LaunchOptions(device=""), ValueError, "device"),
        (
            lambda: SessionOptions(
                restore=RestoreOptions("saved"),
                allowed_domains=("example.com",),
            ),
            ValueError,
            "allowed_domains",
        ),
        (
            lambda: Browser.launch(
                LaunchOptions(storage_state="state.json"),
                session=SessionOptions(allowed_domains=("example.com",)),
            ),
            ValueError,
            "storage_state",
        ),
        (
            lambda: Browser.launch(
                LaunchOptions(profile="profile"),
                session=SessionOptions(allowed_domains=("example.com",)),
            ),
            ValueError,
            "profile",
        ),
        (
            lambda: Browser.launch(
                LaunchOptions(args=("--user-data-dir=profile",)),
                session=SessionOptions(allowed_domains=("example.com",)),
            ),
            ValueError,
            "user-data-dir",
        ),
        (
            lambda: Browser.launch(
                LaunchOptions(provider="Ladybird"),
                session=SessionOptions(allowed_domains=("example.com",)),
            ),
            ValueError,
            "ladybird",
        ),
        (
            lambda: Browser.attach(
                9222,
                session=SessionOptions(allowed_domains=("example.com",)),
            ),
            ValueError,
            "attachment",
        ),
    ],
)
def test_public_configuration_rejects_invalid_values(
    factory: Any,
    error: type[Exception],
    match: str,
) -> None:
    with pytest.raises(error, match=match):
        factory()


@pytest.mark.parametrize(
    "options,match",
    [
        (LaunchOptions(engine="firefox", profile="work"), "profile .* firefox"),
        (LaunchOptions(engine="firefox", args=("--kiosk",)), "args .* firefox"),
        (LaunchOptions(engine="firefox", extensions=("extension",)), "extensions .* firefox"),
        (LaunchOptions(engine="firefox", allow_file_access=True), "allow_file_access .* firefox"),
        (LaunchOptions(engine="firefox", webgpu=True), "webgpu .* firefox"),
        (LaunchOptions(engine="firefox", ca_cert="ca.pem"), "ca_cert .* firefox"),
        (LaunchOptions(engine="firefox", capture=("flow",)), "capture .* firefox"),
        (LaunchOptions(engine="firefox", provider="kernel"), "provider .* firefox"),
        (LaunchOptions(engine="lightpanda", headless=False), "headless .* lightpanda"),
        (LaunchOptions(engine="lightpanda", ca_cert="ca.pem"), "ca_cert .* lightpanda"),
        (LaunchOptions(engine="obscura", storage_state="state.json"), "storage_state .* obscura"),
        (
            LaunchOptions(
                engine="obscura", proxy=ProxyConfig("http://proxy:3128", bypass="localhost")
            ),
            "bypass .* obscura",
        ),
        (LaunchOptions(storage_state="state.json", profile="work"), "profile .* storage_state"),
        (LaunchOptions(capabilities={"browserName": "x"}), "capabilities requires a provider"),
        (LaunchOptions(device="iPhone 16"), "device requires a provider"),
        (LaunchOptions(provider="safari", device="iPhone 16"), "device requires the ios"),
        (LaunchOptions(provider="ladybird", capture=("flow",)), "capture .* ladybird"),
        (LaunchOptions(provider="remote", webgpu=True), "webgpu requires a local"),
        (LaunchOptions(provider="remote", no_xvfb=True), "no_xvfb requires a local"),
        (LaunchOptions(ca_cert="ca.pem", profile="work"), "ca_cert .* profile"),
        (LaunchOptions(ca_cert="ca.pem", ignore_https_errors=True), "ignore_https_errors"),
    ],
)
def test_launch_rejects_options_the_selected_browser_cannot_honor(
    options: LaunchOptions, match: str
) -> None:
    with pytest.raises(ValueError, match=match):
        Browser.launch(options)

    async def run() -> None:
        with pytest.raises(ValueError, match=match):
            await AsyncBrowser.launch(options)

    asyncio.run(run())


@pytest.mark.parametrize(
    "options,name",
    [
        (LaunchOptions(headless=False), "headless"),
        (LaunchOptions(executable_path="chrome"), "executable_path"),
        (LaunchOptions(profile="work"), "profile"),
        (LaunchOptions(storage_state="state.json"), "storage_state"),
        (LaunchOptions(proxy="http://proxy:3128"), "proxy"),
        (LaunchOptions(ca_cert="ca.pem"), "ca_cert"),
        (LaunchOptions(webgpu=True), "webgpu"),
        (LaunchOptions(no_xvfb=True), "no_xvfb"),
        (LaunchOptions(provider="kernel"), "provider"),
    ],
)
def test_attach_rejects_options_that_configure_a_launch(options: LaunchOptions, name: str) -> None:
    with pytest.raises(ValueError, match=name):
        Browser.attach(9222, launch=options)

    async def run() -> None:
        with pytest.raises(ValueError, match=name):
            await AsyncBrowser.attach(9222, launch=options)

    asyncio.run(run())


def test_environment_webgpu_conflict_names_its_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENT_BROWSER_WEBGPU", "1")

    with pytest.raises(ValueError, match="Pass webgpu=False"):
        Browser.attach(9222)


def test_environment_engine_applies_its_option_rules(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENT_BROWSER_ENGINE", "firefox")

    with pytest.raises(ValueError, match=r"profile .* firefox"):
        Browser.launch(LaunchOptions(profile="work"))


@pytest.mark.parametrize("value", ["", " ", ","])
def test_blank_environment_allowlist_fails_closed(
    value: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AGENT_BROWSER_ALLOWED_DOMAINS", value)

    with pytest.raises(ValueError, match="AGENT_BROWSER_ALLOWED_DOMAINS"):
        Browser()
    with pytest.raises(ValueError, match="AGENT_BROWSER_ALLOWED_DOMAINS"):
        AsyncBrowser()


def test_session_dashboard_requires_named_options() -> None:
    with pytest.raises(TypeError, match="DashboardOptions"):
        SessionOptions(dashboard=cast(Any, True))
