from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from typing import TYPE_CHECKING, Any

from agentbrowser.contracts.errors import ConfirmationRequired
from agentbrowser.features.evidence.changes import (
    ActionResult,
    ActionTransitionError,
    diff_snapshot_data,
)
from agentbrowser.features.evidence.observation import Observation, observation_from_data
from agentbrowser.features.evidence.waiting import _apply_async_wait as _apply_wait
from agentbrowser.features.evidence.waits import Wait

if TYPE_CHECKING:
    from agentbrowser.features.evidence.ref_async import AsyncRef
    from agentbrowser.features.evidence.snapshots import AsyncSnapshot


async def transition(
    ref: AsyncRef,
    action: str,
    run: Callable[[], Awaitable[Mapping[str, Any]]],
    *,
    wait: Wait | None,
    observe: bool,
) -> ActionResult[AsyncRef, AsyncSnapshot]:
    try:
        data = await run()
    except ConfirmationRequired as error:
        if error.pending is not None:
            # The engine drops `observe` from a command it parks for confirmation.
            error.pending = error.pending.map(
                lambda data: _result(ref, action, data, wait=wait, observe=False)
            )
        raise
    return await _result(ref, action, data, wait=wait, observe=observe)


async def _result(
    ref: AsyncRef, action: str, data: Mapping[str, Any], *, wait: Wait | None, observe: bool
) -> ActionResult[AsyncRef, AsyncSnapshot]:
    observation = None
    if observe:
        try:
            observation = observation_from_data(data)
        except Exception as cause:
            raise ActionTransitionError(
                action=action,
                target=ref,
                stage="observation",
                before=ref.snapshot,
                after=None,
                cause=cause,
            ) from cause
    try:
        await _apply_wait(ref.document, wait)
    except ConfirmationRequired as error:
        if error.pending is not None:
            error.pending = error.pending.map(
                lambda _value: _capture_result(ref, action, observation)
            )
        raise
    except Exception as cause:
        raise ActionTransitionError(
            action=action,
            target=ref,
            stage="wait",
            before=ref.snapshot,
            after=None,
            cause=cause,
            observation=observation,
        ) from cause
    return await _capture_result(ref, action, observation)


async def _capture_result(
    ref: AsyncRef, action: str, observation: Observation | None
) -> ActionResult[AsyncRef, AsyncSnapshot]:
    try:
        after = await ref.snapshot.refresh()
    except ConfirmationRequired as error:
        if error.pending is not None:
            error.pending = error.pending.map(
                lambda captured: _finish_result(ref, action, captured, observation)
            )
        raise
    except Exception as cause:
        raise ActionTransitionError(
            action=action,
            target=ref,
            stage="snapshot",
            before=ref.snapshot,
            after=None,
            cause=cause,
            observation=observation,
        ) from cause
    return _finish_result(ref, action, after, observation)


def _finish_result(
    ref: AsyncRef, action: str, after: AsyncSnapshot, observation: Observation | None
) -> ActionResult[AsyncRef, AsyncSnapshot]:
    try:
        diff = diff_snapshot_data(ref.snapshot._data, after._data)
    except Exception as cause:
        raise ActionTransitionError(
            action=action,
            target=ref,
            stage="diff",
            before=ref.snapshot,
            after=after,
            cause=cause,
            observation=observation,
        ) from cause
    return ActionResult(
        action=action,
        target=ref,
        before=ref.snapshot,
        after=after,
        diff=diff,
        observation=observation,
    )
