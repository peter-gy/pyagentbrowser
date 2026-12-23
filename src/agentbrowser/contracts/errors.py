from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Generic, Literal, cast

from agentbrowser.contracts.types import T


class AgentBrowserError(RuntimeError):
    """Common catchable base for Python SDK errors."""


class EngineWarning(UserWarning):
    """Advisory the engine attached to a command response.

    Checked commands emit it through `warnings.warn`. Examples are an installed
    Chrome behind the stable release with fixed CVEs and a JavaScript dialog
    that blocks the page.
    """


class NativeParseError(AgentBrowserError, ValueError):
    """Raised when native payloads cannot be parsed into typed SDK models."""


class BrowserError(AgentBrowserError):
    """Raised when the native agent-browser engine returns an unsuccessful response.

    Command behavior follows https://agent-browser.dev/commands.
    """

    def __init__(
        self,
        action: str,
        message: str,
        response: Mapping[str, Any],
        *,
        code: str | None = None,
    ) -> None:
        super().__init__(f"{action} failed: {message}")
        self.action = action
        self.response = dict(response)
        self.code = code or _error_code_from_response(response)


class EngineUnavailableError(BrowserError):
    """Raised when the selected engine, driver, or provider cannot start.

    `code` is `engine_not_installed`, `engine_unsupported_version`,
    `driver_not_installed`, `driver_failed_to_start`,
    `remote_automation_disabled`, `unknown_engine`, or `unknown_provider`.
    """


class UnsupportedActionError(BrowserError):
    """Raised when the browser's protocol does not implement an action.

    `action` names the native action and `code` is `action_unsupported`.
    """


_ERROR_TYPES: Mapping[str, type[BrowserError]] = {
    "engine_not_installed": EngineUnavailableError,
    "engine_unsupported_version": EngineUnavailableError,
    "driver_not_installed": EngineUnavailableError,
    "driver_failed_to_start": EngineUnavailableError,
    "remote_automation_disabled": EngineUnavailableError,
    "unknown_engine": EngineUnavailableError,
    "unknown_provider": EngineUnavailableError,
    "action_unsupported": UnsupportedActionError,
}


def native_error(action: str, message: str, response: Mapping[str, Any]) -> BrowserError:
    """Return the typed error for an unsuccessful native response."""
    code = _error_code_from_response(response)
    error_type = _ERROR_TYPES.get(code, BrowserError) if code is not None else BrowserError
    return error_type(action, message, response)


class FrameLookupError(AgentBrowserError, LookupError):
    """Raised when frame criteria have no unique match in one parent scope."""

    def __init__(
        self,
        reason: Literal["not_found", "ambiguous", "detached", "scope_mismatch"],
        criteria: str,
        candidates: Sequence[str] = (),
    ) -> None:
        self.reason = reason
        self.criteria = criteria
        self.candidates = tuple(candidates)
        available = ", ".join(self.candidates) or "<none>"
        super().__init__(f"frame {reason.replace('_', ' ')} for {criteria}: {available}")


class ConfirmationRequired(BrowserError, Generic[T]):
    """Raised when the native policy requires confirmation before execution.

    `action` is the command that paused. `policy_action` is the policy name
    that needs approval. They differ when one command covers several policy
    names, such as a saved-flow run that asks about `flow_write:s2r1`.
    """

    def __init__(
        self,
        action: str,
        data: Mapping[str, Any],
        response: Mapping[str, Any],
    ) -> None:
        confirmation_id = data.get("confirmation_id") or response.get("id")
        self.policy_action = policy_action(data, action)
        command = "" if self.policy_action == action else f" (command {action})"
        message = (
            f"{self.policy_action}{command} needs confirmation. "
            "Continue with pending.confirm() or reject with pending.deny()"
        )
        super().__init__(action, message, response)
        self.args = (message,)
        self.confirmation_id = str(confirmation_id) if confirmation_id is not None else None
        self.data = dict(data)
        self.pending = cast(T, None)


def policy_action(confirmation: Mapping[str, Any], action: str) -> str:
    """Return the policy name a confirmation response asks about."""
    name = confirmation.get("action")
    return name if isinstance(name, str) and name else action


def _error_code_from_response(response: Mapping[str, Any]) -> str | None:
    code = response.get("code")
    return code if isinstance(code, str) else None
