from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Self, TypeVar, cast

from agentbrowser.contracts.errors import BrowserError, ConfirmationRequired, NativeParseError
from agentbrowser.contracts.protocol import optional
from agentbrowser.execution.commands import AsyncExecutor, Command, Executor
from agentbrowser.features.input.errors import form_error
from agentbrowser.features.input.models import KeyModifier, MouseButton
from agentbrowser.features.input.params import pointer_params

T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class Queries:
    """Factory for live selector and semantic queries."""

    executor: Executor

    def css(self, selector: str) -> Query:
        """Create a live CSS query."""
        if not selector:
            raise ValueError("selector must not be empty")
        return Query(self.executor, selector=selector)

    def xpath(self, expression: str) -> Query:
        """Create a live XPath query."""
        expression = expression.removeprefix("xpath=")
        if not expression:
            raise ValueError("expression must not be empty")
        return Query(self.executor, selector=f"xpath={expression}")

    def role(self, role: str, *, name: str | None = None, exact: bool = False) -> Query:
        """Create a live accessible-role query."""
        return Query(
            self.executor,
            action="getbyrole",
            params={"role": role, "name": optional(name), "exact": exact},
        )

    def text(self, text: str, *, exact: bool = False) -> Query:
        """Create a live visible-text query."""
        return Query(
            self.executor,
            action="getbytext",
            params={"text": text, "exact": exact},
        )

    def label(self, label: str, *, exact: bool = False) -> Query:
        """Create a live form-label query."""
        return Query(
            self.executor,
            action="getbylabel",
            params={"label": label, "exact": exact},
        )

    def placeholder(self, placeholder: str, *, exact: bool = False) -> Query:
        """Create a live placeholder query."""
        return Query(
            self.executor,
            action="getbyplaceholder",
            params={"placeholder": placeholder, "exact": exact},
        )

    def alt_text(self, text: str, *, exact: bool = False) -> Query:
        """Create a live image-alt query."""
        return Query(
            self.executor,
            action="getbyalttext",
            params={"text": text, "exact": exact},
        )

    def title(self, text: str, *, exact: bool = False) -> Query:
        """Create a live title-attribute query."""
        return Query(
            self.executor,
            action="getbytitle",
            params={"text": text, "exact": exact},
        )

    def test_id(self, test_id: str) -> Query:
        """Create a live test-id query."""
        return Query(
            self.executor,
            action="getbytestid",
            params={"testId": test_id},
        )


@dataclass(frozen=True, slots=True)
class Query:
    """Live element query resolved by the native engine at action time."""

    executor: Executor
    selector: str | None = None
    action: str | None = None
    params: Mapping[str, Any] | None = None

    def __post_init__(self) -> None:
        if (self.selector is None) == (self.action is None):
            raise ValueError("query requires exactly one of selector or action")
        if self.selector is not None and not self.selector:
            raise ValueError("selector must not be empty")
        if self.action is not None and not self.action:
            raise ValueError("action must not be empty")
        if self.selector is not None and self.params is not None:
            raise ValueError("params require an action query")
        if self.executor is None:
            raise TypeError("query requires a browser")

    def click(
        self,
        *,
        button: MouseButton = "left",
        modifiers: Sequence[KeyModifier] = (),
    ) -> Self:
        """Click the current match with `modifiers` held."""
        return self._act(
            "click",
            decode=lambda _data: self,
            **pointer_params(button=button, modifiers=modifiers),
        )

    def dblclick(
        self,
        *,
        button: MouseButton = "left",
        modifiers: Sequence[KeyModifier] = (),
    ) -> Self:
        """Send two full clicks to the current match with `modifiers` held."""
        return self._act(
            "click",
            decode=lambda _data: self,
            **pointer_params(button=button, modifiers=modifiers, click_count=2),
        )

    def fill(self, value: str) -> Self:
        """Fill the current match."""
        return self._act("fill", decode=lambda _data: self, value=value)

    def check(self) -> Self:
        """Check the current match."""
        return self._act("check", decode=lambda _data: self)

    def hover(self) -> Self:
        """Hover the current match."""
        return self._act("hover", decode=lambda _data: self)

    def text(self) -> str:
        """Return text for the current match."""
        return self._act("text", decode=_text)

    def _act(
        self,
        subaction: str,
        *,
        decode: Callable[[Mapping[str, Any]], T],
        **params: Any,
    ) -> T:
        if self.selector is not None:
            action = {
                "click": "click",
                "fill": "fill",
                "check": "check",
                "hover": "hover",
                "text": "gettext",
            }[subaction]
            command = Command(action, {"selector": self.selector, **params}, decode=decode)
        else:
            command = Command(
                cast(str, self.action),
                {**dict(self.params or {}), "subaction": subaction, **params},
                decode=decode,
            )
        try:
            return self.executor.execute(command)
        except ConfirmationRequired as error:
            if error.pending is not None:
                error.pending = error.pending.map_error(form_error)
            raise
        except BrowserError as error:
            mapped = form_error(error)
            if mapped is error:
                raise
            raise mapped from error


def _text(data: Mapping[str, Any]) -> str:
    value = data.get("text")
    if not isinstance(value, str):
        raise NativeParseError("query text field 'text' must be a string")
    return value


@dataclass(frozen=True, slots=True)
class AsyncQueries:
    """Factory for async live selector and semantic queries."""

    executor: AsyncExecutor

    def css(self, selector: str) -> AsyncQuery:
        """Create a live CSS query."""
        if not selector:
            raise ValueError("selector must not be empty")
        return AsyncQuery(self.executor, selector=selector)

    def xpath(self, expression: str) -> AsyncQuery:
        """Create a live XPath query."""
        expression = expression.removeprefix("xpath=")
        if not expression:
            raise ValueError("expression must not be empty")
        return AsyncQuery(self.executor, selector=f"xpath={expression}")

    def role(
        self,
        role: str,
        *,
        name: str | None = None,
        exact: bool = False,
    ) -> AsyncQuery:
        """Create a live accessible-role query."""
        return AsyncQuery(
            self.executor,
            action="getbyrole",
            params={"role": role, "name": optional(name), "exact": exact},
        )

    def text(self, text: str, *, exact: bool = False) -> AsyncQuery:
        """Create a live visible-text query."""
        return AsyncQuery(
            self.executor,
            action="getbytext",
            params={"text": text, "exact": exact},
        )

    def label(self, label: str, *, exact: bool = False) -> AsyncQuery:
        """Create a live form-label query."""
        return AsyncQuery(
            self.executor,
            action="getbylabel",
            params={"label": label, "exact": exact},
        )

    def placeholder(self, placeholder: str, *, exact: bool = False) -> AsyncQuery:
        """Create a live placeholder query."""
        return AsyncQuery(
            self.executor,
            action="getbyplaceholder",
            params={"placeholder": placeholder, "exact": exact},
        )

    def alt_text(self, text: str, *, exact: bool = False) -> AsyncQuery:
        """Create a live image-alt query."""
        return AsyncQuery(
            self.executor,
            action="getbyalttext",
            params={"text": text, "exact": exact},
        )

    def title(self, text: str, *, exact: bool = False) -> AsyncQuery:
        """Create a live title-attribute query."""
        return AsyncQuery(
            self.executor,
            action="getbytitle",
            params={"text": text, "exact": exact},
        )

    def test_id(self, test_id: str) -> AsyncQuery:
        """Create a live test-id query."""
        return AsyncQuery(
            self.executor,
            action="getbytestid",
            params={"testId": test_id},
        )


@dataclass(frozen=True, slots=True)
class AsyncQuery:
    """Live async query resolved by the native engine at action time."""

    executor: AsyncExecutor
    selector: str | None = None
    action: str | None = None
    params: Mapping[str, Any] | None = None

    def __post_init__(self) -> None:
        if (self.selector is None) == (self.action is None):
            raise ValueError("query requires exactly one of selector or action")
        if self.selector is not None and not self.selector:
            raise ValueError("selector must not be empty")
        if self.action is not None and not self.action:
            raise ValueError("action must not be empty")
        if self.selector is not None and self.params is not None:
            raise ValueError("params require an action query")
        if self.executor is None:
            raise TypeError("query requires a browser")

    async def click(
        self,
        *,
        button: MouseButton = "left",
        modifiers: Sequence[KeyModifier] = (),
    ) -> Self:
        """Click the current match with `modifiers` held."""
        return await self._act(
            "click",
            decode=lambda _data: self,
            **pointer_params(button=button, modifiers=modifiers),
        )

    async def dblclick(
        self,
        *,
        button: MouseButton = "left",
        modifiers: Sequence[KeyModifier] = (),
    ) -> Self:
        """Send two full clicks to the current match with `modifiers` held."""
        return await self._act(
            "click",
            decode=lambda _data: self,
            **pointer_params(button=button, modifiers=modifiers, click_count=2),
        )

    async def fill(self, value: str) -> Self:
        """Fill the current match."""
        return await self._act("fill", decode=lambda _data: self, value=value)

    async def check(self) -> Self:
        """Check the current match."""
        return await self._act("check", decode=lambda _data: self)

    async def hover(self) -> Self:
        """Hover the current match."""
        return await self._act("hover", decode=lambda _data: self)

    async def text(self) -> str:
        """Return text for the current match."""
        return await self._act("text", decode=_text)

    async def _act(
        self,
        subaction: str,
        *,
        decode: Callable[[Mapping[str, Any]], T],
        **params: Any,
    ) -> T:
        if self.selector is not None:
            action = {
                "click": "click",
                "fill": "fill",
                "check": "check",
                "hover": "hover",
                "text": "gettext",
            }[subaction]
            command = Command(action, {"selector": self.selector, **params}, decode=decode)
        else:
            command = Command(
                cast(str, self.action),
                {**dict(self.params or {}), "subaction": subaction, **params},
                decode=decode,
            )
        try:
            return await self.executor.execute(command)
        except ConfirmationRequired as error:
            if error.pending is not None:
                error.pending = error.pending.map_error(form_error)
            raise
        except BrowserError as error:
            mapped = form_error(error)
            if mapped is error:
                raise
            raise mapped from error
