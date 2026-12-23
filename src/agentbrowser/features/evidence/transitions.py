from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING, Any

from agentbrowser.contracts.errors import ConfirmationRequired
from agentbrowser.features.evidence.changes import (
    ActionResult,
    ActionTransitionError,
    diff_snapshot_data,
)
from agentbrowser.features.evidence.observation import Observation, observation_from_data
from agentbrowser.features.evidence.waiting import _apply_wait
from agentbrowser.features.evidence.waits import Wait

if TYPE_CHECKING:
    from agentbrowser.features.evidence.ref import Ref
    from agentbrowser.features.evidence.snapshots import Snapshot


def transition(
    ref: Ref,
    action: str,
    run: Callable[[], Mapping[str, Any]],
    *,
    wait: Wait | None,
    observe: bool,
) -> ActionResult[Ref, Snapshot]:
    try:
        data = run()
    except ConfirmationRequired as error:
        if error.pending is not None:
            # The engine drops `observe` from a command it parks for confirmation.
            error.pending = error.pending.map(
                lambda data: _result(ref, action, data, wait=wait, observe=False)
            )
        raise
    return _result(ref, action, data, wait=wait, observe=observe)


def _result(
    ref: Ref, action: str, data: Mapping[str, Any], *, wait: Wait | None, observe: bool
) -> ActionResult[Ref, Snapshot]:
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
        _apply_wait(ref.document, wait)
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
    return _capture_result(ref, action, observation)


def _capture_result(
    ref: Ref, action: str, observation: Observation | None
) -> ActionResult[Ref, Snapshot]:
    try:
        after = ref.snapshot.refresh()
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
    ref: Ref, action: str, after: Snapshot, observation: Observation | None
) -> ActionResult[Ref, Snapshot]:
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
