from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

import pytest
from fakes import ScriptedNative
from support.sdk import _command_without_id

from agentbrowser import (
    AsyncBrowser,
    Browser,
    DashboardOptions,
    EngineUnavailableError,
    LaunchOptions,
    SessionOptions,
    UnsupportedActionError,
)
from agentbrowser.transport.async_ import AsyncNativeSession
from agentbrowser.transport.sync import NativeSession

pytestmark = pytest.mark.sdk_dx


def test_public_options_use_named_types_and_python_units(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    class CapturingSession:
        def __init__(self, **options: Any) -> None:
            captured.update(options)

    monkeypatch.setattr("agentbrowser.execution.controller.NativeSession", CapturingSession)
    session = SessionOptions(
        timeout=2.5,
        allowed_domains=("example.com", "*.example.org"),
        confirm_actions=("click",),
        auto_dialogs=False,
        pin_tab=True,
        dashboard=DashboardOptions(port=0),
    )

    Browser(session=session)
    assert captured["default_timeout_ms"] == 2500
    assert captured["allowed_domains"] == "example.com,*.example.org"
    assert captured["confirm_actions"] == ("click",)
    assert captured["no_auto_dialog"] is True
    assert captured["pin_tab"] is True
    assert captured["dashboard"] == DashboardOptions(port=0)
    assert LaunchOptions(headless=False).headless is False
    with pytest.raises(TypeError, match="LaunchOptions"):
        cast(Any, Browser.launch)({"headless": True})


@pytest.fixture
def launched(monkeypatch: pytest.MonkeyPatch) -> Callable[..., dict[str, Any]]:
    """Return the `launch` command that sync and async callers both send."""

    def installed() -> None:
        pytest.fail("the scripted launch must not install Chrome")

    monkeypatch.setattr("agentbrowser.execution.startup.ensure_installed", installed)

    def run(options: LaunchOptions | None = None, **attach: Any) -> dict[str, Any]:
        native = ScriptedNative(default={})
        async_native = ScriptedNative(default={})
        monkeypatch.setattr(
            "agentbrowser.execution.controller.NativeSession",
            lambda **_options: NativeSession(native=native),
        )
        monkeypatch.setattr(
            "agentbrowser.execution.controller_async.AsyncNativeSession",
            lambda **_options: AsyncNativeSession(native=async_native),
        )

        async def run_async() -> None:
            browser = (
                await AsyncBrowser.attach(**attach, launch=options)
                if attach
                else await AsyncBrowser.launch(options)
            )
            await browser.close()

        browser = Browser.attach(**attach, launch=options) if attach else Browser.launch(options)
        browser.close()
        asyncio.run(run_async())

        command = _command_without_id(native.commands[0])
        assert command["action"] == "launch"
        assert _command_without_id(async_native.commands[0]) == command
        return command

    return run


LOCAL = Path("/opt/browser")


def test_unset_launch_options_inherit_engine_defaults(
    launched: Callable[..., dict[str, Any]],
) -> None:
    command = launched(LaunchOptions(executable_path=LOCAL))

    assert command == {
        "action": "launch",
        "headless": True,
        "executablePath": str(LOCAL),
        "args": [],
        "extensions": [],
        "allowFileAccess": False,
        "ignoreHTTPSErrors": False,
    }


def test_launch_serializes_browser_process_controls(
    launched: Callable[..., dict[str, Any]],
) -> None:
    command = launched(
        LaunchOptions(
            executable_path=LOCAL,
            webgpu=True,
            webmcp=False,
            no_xvfb=True,
            smooth_scrolling=True,
        )
    )

    assert command["webgpu"] is True
    assert command["webmcp"] is False
    assert command["noXvfb"] is True
    assert command["smoothScrolling"] is True


def test_private_ca_reaches_the_browser_and_the_engine_connections(
    launched: Callable[..., dict[str, Any]],
) -> None:
    command = launched(LaunchOptions(provider="kernel", ca_cert=Path("ca.pem"), use_system_ca=True))

    assert command["caCert"] == "ca.pem"
    assert command["tls"] == {"useSystemCa": True, "caCert": "ca.pem"}


@pytest.mark.parametrize("engine", ["firefox", "lightpanda", "obscura"])
def test_other_engines_launch_without_installing_chrome(
    launched: Callable[..., dict[str, Any]], engine: Any
) -> None:
    assert launched(LaunchOptions(engine=engine))["engine"] == engine


def test_webdriver_provider_receives_device_and_capabilities(
    launched: Callable[..., dict[str, Any]],
) -> None:
    command = launched(
        LaunchOptions(
            provider="ios",
            device="iPhone 16 Pro",
            capabilities={"appium:noReset": True},
        )
    )

    assert command["provider"] == "ios"
    assert command["deviceName"] == "iPhone 16 Pro"
    assert command["capabilities"] == {"appium:noReset": True}


@pytest.mark.parametrize(
    "endpoint,field",
    [
        (9222, "cdpPort"),
        ("ws://127.0.0.1:9222/session", "cdpUrl"),
        ("https://grid.example.com", "cdpUrl"),
    ],
)
def test_attach_sends_one_endpoint_without_naming_its_protocol(
    launched: Callable[..., dict[str, Any]], endpoint: str | int, field: str
) -> None:
    command = launched(endpoint=endpoint)

    assert command[field] == endpoint
    assert {"cdpPort", "cdpUrl", "provider", "engine"} & command.keys() == {field}


def test_attach_sends_connection_headers_and_capabilities(
    launched: Callable[..., dict[str, Any]],
) -> None:
    command = launched(
        endpoint="https://grid.example.com",
        headers={"Authorization": "Bearer token"},
        capabilities={"browserName": "firefox"},
        options=LaunchOptions(user_agent="agent", webgpu=False),
    )

    assert command["cdpHeaders"] == {"Authorization": "Bearer token"}
    assert command["capabilities"] == {"browserName": "firefox"}
    assert command["userAgent"] == "agent"


@pytest.mark.parametrize(
    "code",
    [
        "engine_not_installed",
        "engine_unsupported_version",
        "driver_not_installed",
        "driver_failed_to_start",
        "remote_automation_disabled",
        "unknown_engine",
        "unknown_provider",
    ],
)
def test_unavailable_engine_raises_its_typed_error(code: str) -> None:
    native = ScriptedNative({"launch": {"success": False, "error": f"{code}: no", "code": code}})
    browser = Browser(_native_session=NativeSession(native=native))

    with pytest.raises(EngineUnavailableError) as caught:
        browser.page.open("https://example.com")

    assert caught.value.code == code
    assert caught.value.action == "launch"


def test_direct_cdp_names_the_unsupported_action_on_another_protocol() -> None:
    refusal = {
        "success": False,
        "error": "action_unsupported: `cdp_url` requires Chrome (CDP)",
        "code": "action_unsupported",
    }

    def native() -> ScriptedNative:
        return ScriptedNative({"cdp_url": refusal}, default={})

    with (
        Browser(_native_session=NativeSession(native=native())) as browser,
        pytest.raises(UnsupportedActionError) as caught,
    ):
        browser.cdp.evaluate("document.title")
    assert caught.value.action == "cdp_url"

    async def run() -> None:
        async with AsyncBrowser(_native_session=AsyncNativeSession(native=native())) as browser:
            with pytest.raises(UnsupportedActionError):
                await browser.cdp.evaluate("document.title")

    asyncio.run(run())
