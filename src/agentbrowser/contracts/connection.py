from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from agentbrowser.contracts.types import JSONObject


@dataclass(frozen=True, slots=True)
class ProxyConfig:
    """Browser proxy configuration."""

    server: str
    bypass: str | None = None
    username: str | None = None
    password: str | None = None

    def as_command_value(self) -> JSONObject:
        return {
            key: value
            for key, value in {
                "server": self.server,
                "bypass": self.bypass,
                "username": self.username,
                "password": self.password,
            }.items()
            if value is not None
        }


@dataclass(frozen=True, slots=True)
class Endpoint:
    """Debugging endpoint of a running browser, with its connection credentials."""

    address: str | int = field(repr=False)
    headers: Mapping[str, str] | None = field(default=None, repr=False)
    capabilities: Mapping[str, Any] | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        _validate_address(self.address)
        if self.headers is not None:
            object.__setattr__(self, "headers", _header_values(self.headers))
        object.__setattr__(self, "capabilities", capabilities_value(self.capabilities))

    def as_command_params(self) -> JSONObject:
        params: JSONObject = {
            "cdpPort" if isinstance(self.address, int) else "cdpUrl": self.address
        }
        if self.headers:
            params["cdpHeaders"] = dict(self.headers)
        return params


def _validate_address(address: str | int) -> None:
    if isinstance(address, bool) or not isinstance(address, str | int):
        raise TypeError("endpoint must be a port number or a URL")
    if isinstance(address, int):
        if not 1 <= address <= 65535:
            raise ValueError("endpoint port must be between 1 and 65535")
        return
    parts = urlsplit(address)
    if parts.scheme not in {"http", "https", "ws", "wss"} or not parts.hostname:
        raise ValueError("endpoint URL must start with http://, https://, ws://, or wss://")
    if parts.fragment:
        raise ValueError("endpoint URL must not contain a fragment")


def _header_values(headers: Mapping[str, str]) -> dict[str, str]:
    if not isinstance(headers, Mapping):
        raise TypeError("headers must be a mapping")
    for name, value in headers.items():
        if not isinstance(name, str) or not isinstance(value, str):
            raise TypeError("headers must map strings to strings")
    return dict(headers)


def capabilities_value(value: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """Return a copy of a WebDriver capabilities object."""
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise TypeError("capabilities must be a mapping")
    return dict(value)


def proxy_value(
    value: str | ProxyConfig | Mapping[str, Any] | None,
) -> str | JSONObject | None:
    if isinstance(value, ProxyConfig):
        return value.as_command_value()
    if isinstance(value, Mapping):
        return {str(key): item for key, item in value.items() if item is not None}
    return value


_LOOPBACK_HOSTS = ("localhost", "127.0.0.1", "[::1]")


def normalize_url(url: str) -> str:
    """Add a scheme to a host-like URL: HTTP for loopback, HTTPS elsewhere."""
    lowered = url.lower()
    if lowered.startswith(
        (
            "http://",
            "https://",
            "about:",
            "data:",
            "file:",
            "chrome-extension://",
            "chrome://",
        )
    ):
        return url
    host = re.split(r"[/?#]", lowered, maxsplit=1)[0]
    loopback = any(host == name or host.startswith(f"{name}:") for name in _LOOPBACK_HOSTS)
    return f"{'http' if loopback else 'https'}://{url}"
