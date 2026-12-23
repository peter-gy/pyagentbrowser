from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any, Literal, get_args

from agentbrowser.contracts.connection import (
    Endpoint,
    ProxyConfig,
    capabilities_value,
    proxy_value,
)
from agentbrowser.contracts.protocol import optional, path_value, paths_value
from agentbrowser.features.emulation.models import ColorScheme
from agentbrowser.features.session.models import (
    DashboardOptions,
    RestoreOptions,
    is_valid_session_component,
)

BrowserEngine = Literal["chrome", "firefox", "lightpanda", "obscura"]
CaptureMode = Literal["flow"]

_WEBDRIVER_PROVIDERS = frozenset({"ios", "ladybird", "safari"})

_HEADLESS_ENGINE_CONFLICTS = (
    "extensions",
    "profile",
    "storage_state",
    "allow_file_access",
    "headless",
    "webgpu",
    "ca_cert",
    "args",
)
_ENGINE_CONFLICTS: Mapping[str, tuple[str, ...]] = {
    "firefox": (
        "provider",
        "extensions",
        "profile",
        "args",
        "allow_file_access",
        "webgpu",
        "ca_cert",
        "capture",
    ),
    "lightpanda": _HEADLESS_ENGINE_CONFLICTS,
    "obscura": _HEADLESS_ENGINE_CONFLICTS,
}
_LOCAL_ONLY_OPTIONS = (
    "headless",
    "executable_path",
    "profile",
    "storage_state",
    "extensions",
    "proxy",
    "ca_cert",
    "hide_scrollbars",
    "webgpu",
    "no_xvfb",
    "args",
    "allow_file_access",
)

_ALLOWLIST_BLOCKED_CHROME_SWITCHES = {
    "app",
    "app-id",
    "app-launch-url-for-shortcuts-menu-item",
    "load-and-launch-app",
    "profile-directory",
    "restore-last-session",
    "restore-session",
    "user-data-dir",
}


def _chrome_switch_name(arg: str) -> str | None:
    value = arg.strip()
    for prefix in ("--", "/", "-"):
        if value.startswith(prefix):
            switch = value.removeprefix(prefix).split("=", 1)[0].split(" ", 1)[0]
            if switch and "/" not in switch and "\\" not in switch:
                return switch.lower()
            return None
    return None


def _allowlist_arg_conflict(args: Sequence[str]) -> str | None:
    for arg in args:
        value = arg.strip()
        lowered = value.lower()
        if lowered.startswith(("http://", "https://", "file://")):
            return "a startup URL"
        switch = _chrome_switch_name(arg)
        if value and switch is None:
            return "a startup URL or path"
        if switch in _ALLOWLIST_BLOCKED_CHROME_SWITCHES:
            return f"--{switch}"
    return None


@dataclass(frozen=True, slots=True)
class LaunchOptions:
    """Options for the browser that `Browser.launch(...)` starts.

    `engine` selects the browser that runs on this machine. `provider` selects
    a hosted browser, a WebDriver driver, or a plugin by name. `capabilities`
    and `device` configure the provider.
    """

    headless: bool = True
    executable_path: str | Path | None = None
    engine: BrowserEngine | None = None
    profile: str | Path | None = None
    storage_state: str | Path | None = None
    extensions: Sequence[str | Path] = ()
    proxy: str | ProxyConfig | Mapping[str, Any] | None = None
    ca_cert: str | Path | None = None
    use_system_ca: bool = False
    provider: str | None = None
    capabilities: Mapping[str, Any] | None = None
    device: str | None = None
    color_scheme: ColorScheme | None = None
    hide_scrollbars: bool | None = None
    smooth_scrolling: bool | None = None
    webgpu: bool | None = None
    webmcp: bool | None = None
    no_xvfb: bool | None = None
    args: Sequence[str] = ()
    allow_file_access: bool = False
    ignore_https_errors: bool = False
    user_agent: str | None = None
    download_path: str | Path | None = None
    capture: Sequence[CaptureMode] = ()

    def __post_init__(self) -> None:
        if isinstance(self.extensions, str):
            raise TypeError("extensions must be a sequence, not a string")
        if isinstance(self.args, str):
            raise TypeError("args must be a sequence, not a string")
        if isinstance(self.capture, str):
            raise TypeError("capture must be a sequence, not a string")
        if self.ca_cert is not None and not str(self.ca_cert).strip():
            raise ValueError("ca_cert must not be empty")
        if self.engine is not None and self.engine not in get_args(BrowserEngine):
            supported = ", ".join(get_args(BrowserEngine))
            raise ValueError(f"unknown engine {self.engine!r}. Supported: {supported}")
        if self.provider is not None and not self.provider.strip():
            raise ValueError("provider must not be empty")
        if self.device is not None and not self.device.strip():
            raise ValueError("device must not be empty")
        capture = tuple(self.capture)
        if unknown := [mode for mode in capture if mode not in get_args(CaptureMode)]:
            raise ValueError(f"unknown capture mode {unknown[0]!r}. Supported: flow")
        object.__setattr__(self, "extensions", tuple(self.extensions))
        object.__setattr__(self, "args", tuple(self.args))
        object.__setattr__(self, "capture", capture)
        object.__setattr__(self, "capabilities", capabilities_value(self.capabilities))


@dataclass(frozen=True, slots=True)
class SessionOptions:
    """Native session, restore, allowlist, and policy options for a browser.

    `allowed_domains=None` runs without containment. A supplied sequence must
    name at least one domain.
    """

    session_id: str | None = None
    restore: RestoreOptions | None = None
    namespace: str | None = None
    timeout: float | None = 15.0
    allowed_domains: Sequence[str] | None = None
    action_policy: str | Path | None = None
    confirm_actions: Sequence[str] = ()
    auto_dialogs: bool = True
    pin_tab: bool | None = None
    dashboard: DashboardOptions | None = None

    def __post_init__(self) -> None:
        if self.session_id is not None and not is_valid_session_component(self.session_id):
            raise ValueError(
                f"Invalid session_id '{self.session_id}'. Only alphanumeric characters, "
                "hyphens, and underscores are allowed."
            )
        if self.timeout is not None and self.timeout < 0:
            raise ValueError("timeout must be non-negative")
        if isinstance(self.allowed_domains, str):
            raise TypeError("allowed_domains must be a sequence, not a string")
        if isinstance(self.confirm_actions, str):
            raise TypeError("confirm_actions must be a sequence, not a string")
        if self.pin_tab is not None and not isinstance(self.pin_tab, bool):
            raise TypeError("pin_tab must be a boolean or None")
        domains = None if self.allowed_domains is None else tuple(self.allowed_domains)
        actions = tuple(self.confirm_actions)
        if domains is not None:
            if not domains:
                raise ValueError(
                    "allowed_domains must name at least one domain. Use None to run without "
                    "containment"
                )
            if any(not name.strip() for domain in domains for name in domain.split(",")):
                raise ValueError("allowed_domains entries must not be empty")
        if any(not action.strip() for action in actions):
            raise ValueError("confirm_actions entries must not be empty")
        if domains and self.restore is not None:
            raise ValueError(
                "allowed_domains cannot be combined with restore because saved origins can "
                "replay before containment starts"
            )
        if self.dashboard is not None and not isinstance(self.dashboard, DashboardOptions):
            raise TypeError("dashboard must be DashboardOptions")
        object.__setattr__(self, "allowed_domains", domains)
        object.__setattr__(self, "confirm_actions", actions)

    def _timeout_ms(self) -> int | None:
        return None if self.timeout is None else round(self.timeout * 1000)

    def _allowed_domains(self) -> str | None:
        return None if self.allowed_domains is None else ",".join(self.allowed_domains)


def normalize_launch(options: LaunchOptions | None = None) -> LaunchOptions:
    """Return normalized browser process options."""
    if options is None:
        return LaunchOptions()
    if isinstance(options, LaunchOptions):
        return options
    raise TypeError("launch options must be LaunchOptions")


def normalize_session(
    options: SessionOptions | None = None,
) -> SessionOptions:
    """Return normalized browser session options."""
    if options is None:
        return SessionOptions()
    if isinstance(options, SessionOptions):
        return options
    raise TypeError("session options must be SessionOptions")


def _enabled_in_environment(name: str) -> bool:
    return os.environ.get(name) in {"1", "true"}


def _requested_options(options: LaunchOptions) -> set[str]:
    """Name the options that ask for something other than the default."""
    defaults = LaunchOptions()
    requested = {
        item.name
        for item in fields(options)
        if getattr(options, item.name) != getattr(defaults, item.name)
    }
    # An explicit False turns off an environment default, which every browser accepts.
    requested -= {name for name in ("webgpu", "no_xvfb") if getattr(options, name) is False}
    if options.webgpu is None and _enabled_in_environment("AGENT_BROWSER_WEBGPU"):
        requested.add("webgpu")
    return requested


def _reject(options: LaunchOptions, names: Sequence[str], reason: str) -> None:
    requested = _requested_options(options)
    for name in names:
        if name not in requested:
            continue
        hint = ""
        if name == "webgpu" and options.webgpu is None:
            hint = ". Pass webgpu=False to override AGENT_BROWSER_WEBGPU"
        raise ValueError(f"{name} {reason}{hint}")


@dataclass(frozen=True, slots=True)
class LaunchConfiguration:
    """Launch options with the session's attach endpoint and allowlist."""

    options: LaunchOptions = field(default_factory=LaunchOptions)
    attach: Endpoint | None = None
    allowed_domains: str | None = None

    def __post_init__(self) -> None:
        if self.allowed_domains is not None:
            self._check_containment()
        if self.attach is not None:
            _reject(
                self.options,
                ("provider", "capabilities", "device"),
                "belongs to a launch. Pass attach() its own endpoint and capabilities",
            )
            _reject(self.options, _LOCAL_ONLY_OPTIONS, "requires a local browser launch")
            return
        self._check_provider()
        self._check_engine()
        self._check_ca_cert()

    @property
    def _provider(self) -> str | None:
        provider = self.options.provider
        return None if provider is None else provider.strip().lower()

    def _check_containment(self) -> None:
        options = self.options
        if self.attach is not None:
            raise ValueError(
                "allowed_domains cannot be combined with attachment because containment must "
                "start before page scripts"
            )
        if options.storage_state is not None:
            raise ValueError(
                "allowed_domains cannot be combined with storage_state because saved origins can "
                "replay before containment starts"
            )
        if options.profile is not None:
            raise ValueError(
                "allowed_domains cannot be combined with profile because the browser can restore "
                "pages before containment starts"
            )
        if self._provider in _WEBDRIVER_PROVIDERS:
            raise ValueError(f"allowed_domains cannot be enforced by the {self._provider} provider")
        if conflict := _allowlist_arg_conflict(options.args):
            raise ValueError(
                "allowed_domains cannot be combined with browser args containing "
                f"{conflict} because pages can open before containment starts"
            )

    def _check_provider(self) -> None:
        options, provider = self.options, self._provider
        if provider is None:
            _reject(options, ("capabilities", "device"), "requires a provider")
            return
        if provider != "ios":
            _reject(options, ("device",), "requires the ios provider")
        if provider in _WEBDRIVER_PROVIDERS:
            _reject(options, ("capture",), f"is not supported by the {provider} provider")
        _reject(options, ("webgpu", "no_xvfb"), "requires a local browser launch")

    def _check_engine(self) -> None:
        options = self.options
        engine = options.engine or os.environ.get("AGENT_BROWSER_ENGINE", "").strip()
        # A provider brings its own browser. Only Firefox rejects one outright.
        if options.provider is not None and engine != "firefox":
            return
        _reject(
            options, _ENGINE_CONFLICTS.get(engine, ()), f"is not supported by the {engine} engine"
        )
        proxy = proxy_value(options.proxy)
        if engine == "obscura" and isinstance(proxy, dict) and proxy.get("bypass") is not None:
            raise ValueError("proxy bypass is not supported by the obscura engine")
        if options.storage_state is not None:
            _reject(options, ("profile", "extensions"), "cannot be combined with storage_state")

    def _check_ca_cert(self) -> None:
        options = self.options
        if options.ca_cert is None:
            return
        if options.ignore_https_errors:
            raise ValueError("ca_cert cannot be combined with ignore_https_errors")
        if options.provider is None and options.profile is not None:
            raise ValueError("ca_cert cannot be combined with profile")

    @classmethod
    def from_options(
        cls,
        options: LaunchOptions | None = None,
        *,
        attach: Endpoint | None = None,
        allowed_domains: str | None = None,
    ) -> LaunchConfiguration:
        """Build a launch configuration from the public option objects."""
        return cls(normalize_launch(options), attach=attach, allowed_domains=allowed_domains)

    def command_params(self) -> dict[str, Any]:
        """Return native `launch` parameters."""
        options, attach = self.options, self.attach
        capabilities = options.capabilities if attach is None else attach.capabilities
        return {
            "headless": options.headless,
            "executablePath": optional(path_value(options.executable_path)),
            "engine": optional(options.engine),
            "args": list(options.args),
            "profile": optional(path_value(options.profile)),
            "storageState": optional(path_value(options.storage_state)),
            "extensions": paths_value(options.extensions),
            "proxy": optional(proxy_value(options.proxy)),
            "caCert": optional(path_value(options.ca_cert)),
            "tls": optional(self._trust()),
            "provider": optional(options.provider),
            "capabilities": optional(capabilities),
            "deviceName": optional(options.device),
            **(attach.as_command_params() if attach is not None else {}),
            "allowFileAccess": options.allow_file_access,
            "ignoreHTTPSErrors": options.ignore_https_errors,
            "userAgent": optional(options.user_agent),
            "downloadPath": optional(path_value(options.download_path)),
            "colorScheme": optional(options.color_scheme),
            "hideScrollbars": optional(options.hide_scrollbars),
            "smoothScrolling": optional(options.smooth_scrolling),
            "webgpu": optional(options.webgpu),
            "webmcp": optional(options.webmcp),
            "noXvfb": optional(options.no_xvfb),
            "capture": optional(list(options.capture) or None),
            "allowedDomains": optional(self.allowed_domains),
        }

    def _trust(self) -> dict[str, Any] | None:
        """Return the roots the engine's own HTTPS and WebSocket clients trust."""
        options = self.options
        if options.ca_cert is None and not options.use_system_ca:
            return None
        trust: dict[str, Any] = {"useSystemCa": options.use_system_ca}
        if options.ca_cert is not None:
            trust["caCert"] = str(options.ca_cert)
        return trust
