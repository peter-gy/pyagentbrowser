from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

from agentbrowser.contracts.decode import (
    nullable_string,
    optional_int_field,
    optional_string,
    required_bool,
    required_int,
    required_number,
    required_string,
)
from agentbrowser.contracts.errors import NativeParseError
from agentbrowser.features.diagnostics.models import (
    AccessibilityAudit,
    AccessibilityCounts,
    AccessibilityIssue,
    AccessibilityNode,
    AccessibilityTargetPart,
    ConsoleMessage,
    PageError,
    ScreenshotDiff,
    UrlDiff,
)
from agentbrowser.features.evidence.codec import snapshot_diff_from_data


def accessibility_audit_from_data(data: Mapping[str, Any]) -> AccessibilityAudit:
    action = "a11y"
    raw_counts = data.get("counts")
    if not isinstance(raw_counts, Mapping):
        raise NativeParseError("a11y field 'counts' must be an object")
    return AccessibilityAudit(
        url=required_string(data, "url", action=action),
        axe_version=nullable_string(data, "axeVersion", action=action),
        counts=AccessibilityCounts(
            violations=required_int(raw_counts, "violations", action=action),
            incomplete=required_int(raw_counts, "incomplete", action=action),
            passes=required_int(raw_counts, "passes", action=action),
            inapplicable=required_int(raw_counts, "inapplicable", action=action),
        ),
        violations=_accessibility_issues(data, "violations"),
        incomplete=_accessibility_issues(data, "incomplete"),
        raw=data,
    )


def console_messages_from_data(data: Mapping[str, Any]) -> tuple[ConsoleMessage, ...]:
    return tuple(
        ConsoleMessage(
            type=required_string(item, "type", action="console"),
            text=required_string(item, "text", action="console"),
            args=tuple(_optional_list(item, "args", action="console")),
        )
        for item in _entries(data, "messages", action="console")
    )


def page_errors_from_data(data: Mapping[str, Any]) -> tuple[PageError, ...]:
    return tuple(
        PageError(
            text=required_string(item, "text", action="errors"),
            url=optional_string(item, "url", action="errors"),
            line=optional_int_field(item, "line", action="errors"),
            column=optional_int_field(item, "column", action="errors"),
        )
        for item in _entries(data, "errors", action="errors")
    )


def screenshot_diff_from_data(data: Mapping[str, Any]) -> ScreenshotDiff:
    action = "diff_screenshot"
    different_pixels = required_int(data, "differentPixels", action=action)
    same_size = data.get("dimensionMismatch") is None
    path = optional_string(data, "diffPath", action=action)
    # The engine echoes the requested path even when it had no diff to write.
    written = path is not None and same_size and different_pixels > 0
    return ScreenshotDiff(
        matched=required_bool(data, "match", action=action),
        mismatch_percentage=required_number(data, "mismatchPercentage", action=action),
        different_pixels=different_pixels,
        total_pixels=required_int(data, "totalPixels", action=action),
        same_size=same_size,
        path=Path(path) if path is not None and written else None,
        raw=data,
    )


def url_diff_from_data(data: Mapping[str, Any]) -> UrlDiff:
    action = "diff_url"
    snapshot = data.get("snapshot")
    if not isinstance(snapshot, Mapping):
        raise NativeParseError("diff_url field 'snapshot' must be an object")
    screenshot = data.get("screenshot")
    if screenshot is not None and not isinstance(screenshot, Mapping):
        raise NativeParseError("diff_url field 'screenshot' must be an object")
    return UrlDiff(
        before_url=required_string(data, "url1", action=action),
        after_url=required_string(data, "url2", action=action),
        snapshot=snapshot_diff_from_data(cast(Mapping[str, Any], snapshot)),
        screenshot=(
            screenshot_diff_from_data(cast(Mapping[str, Any], screenshot))
            if screenshot is not None
            else None
        ),
        raw=data,
    )


def _entries(data: Mapping[str, Any], field: str, *, action: str) -> list[Mapping[str, Any]]:
    entries = data.get(field)
    if not isinstance(entries, list):
        raise NativeParseError(f"{action} field '{field}' must be an array")
    if any(not isinstance(entry, Mapping) for entry in entries):
        raise NativeParseError(f"{action} field '{field}' entries must be objects")
    return cast(list[Mapping[str, Any]], entries)


def _optional_list(data: Mapping[str, Any], field: str, *, action: str) -> list[Any]:
    value = data.get(field, [])
    if not isinstance(value, list):
        raise NativeParseError(f"{action} field '{field}' must be an array")
    return value


def _accessibility_issues(
    data: Mapping[str, Any],
    field: str,
) -> tuple[AccessibilityIssue, ...]:
    value = data.get(field)
    if not isinstance(value, list) or any(not isinstance(item, Mapping) for item in value):
        raise NativeParseError(f"a11y field '{field}' must be an array of objects")
    return tuple(_accessibility_issue(cast(Mapping[str, Any], item)) for item in value)


def _accessibility_issue(raw: Mapping[str, Any]) -> AccessibilityIssue:
    action = "a11y"
    raw_tags = raw.get("tags")
    if not isinstance(raw_tags, list) or any(not isinstance(tag, str) for tag in raw_tags):
        raise NativeParseError("a11y issue field 'tags' must be an array of strings")
    raw_nodes = raw.get("nodes")
    if not isinstance(raw_nodes, list) or any(not isinstance(node, Mapping) for node in raw_nodes):
        raise NativeParseError("a11y issue field 'nodes' must be an array of objects")
    return AccessibilityIssue(
        id=required_string(raw, "id", action=action),
        impact=required_string(raw, "impact", action=action),
        help=required_string(raw, "help", action=action),
        help_url=required_string(raw, "helpUrl", action=action),
        tags=tuple(cast(list[str], raw_tags)),
        node_count=required_int(raw, "nodeCount", action=action),
        nodes=tuple(_accessibility_node(cast(Mapping[str, Any], node)) for node in raw_nodes),
        raw=raw,
    )


def _accessibility_node(raw: Mapping[str, Any]) -> AccessibilityNode:
    target = raw.get("target")
    if not isinstance(target, list):
        raise NativeParseError("a11y node field 'target' must be an array")
    return AccessibilityNode(
        target=tuple(_accessibility_target_part(part) for part in target),
        html=required_string(raw, "html", action="a11y"),
        failure_summary=required_string(raw, "failureSummary", action="a11y"),
        raw=raw,
    )


def _accessibility_target_part(value: Any) -> AccessibilityTargetPart:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return tuple(_accessibility_target_part(part) for part in value)
    raise NativeParseError("a11y node target entries must be strings or arrays")
