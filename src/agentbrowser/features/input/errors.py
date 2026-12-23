from __future__ import annotations

from collections.abc import Mapping
from typing import Any, cast, get_args

from agentbrowser.contracts.decode import required_objects, required_string
from agentbrowser.contracts.errors import BrowserError
from agentbrowser.features.input.models import FormRefusal, SelectOption

_REFUSALS = frozenset(get_args(FormRefusal))


class FormRefusedError(BrowserError):
    """Raised when a form control refuses an action before its value changes.

    `reason` names the refusal. `options` lists what the control offers when a
    `select` matched no option. Option text is page content.
    """

    def __init__(self, error: BrowserError) -> None:
        message = str(error.response.get("error", error))
        super().__init__(error.action, message, error.response, code=error.code)
        self.reason = cast(FormRefusal, error.code)
        self.options = _options(error.response) if self.reason == "option_not_found" else ()


def form_error(error: BaseException) -> BaseException:
    """Return the typed refusal for a form error code, or `error` unchanged."""
    if (
        isinstance(error, BrowserError)
        and not isinstance(error, FormRefusedError)
        and error.code in _REFUSALS
    ):
        return FormRefusedError(error)
    return error


def _options(response: Mapping[str, Any]) -> tuple[SelectOption, ...]:
    data = response.get("data")
    if not isinstance(data, Mapping) or "options" not in data:
        return ()
    return tuple(
        SelectOption(
            value=required_string(option, "value", action="select"),
            label=required_string(option, "label", action="select"),
        )
        for option in required_objects(data, "options", action="select")
    )
