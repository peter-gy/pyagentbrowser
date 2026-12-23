from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, cast

import pytest

from agentbrowser import (
    AccessibilityAudit,
    BrowserError,
    RouteResponse,
)
from agentbrowser.cdp import CDPStaleObjectError
from tests.support.browser import (
    _browser,
)
from tests.support.browser_site import LocalSite
from tests.support.browser_site import local_site as local_site

pytestmark = pytest.mark.integration


def test_accessibility_audit_runs_the_embedded_engine_with_scope(
    chrome_path: Path,
    local_site: LocalSite,
) -> None:
    page_name = "accessibility-audit.html"
    image_source = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw=="
    (local_site.root / page_name).write_text(
        "<!doctype html>"
        '<html lang="en"><head><title>Audit</title></head><body>'
        f'<img id="outside-image" src="{image_source}">'
        '<main id="audit-root">'
        f'<img id="missing-alt" src="{image_source}">'
        "</main>"
        "</body></html>"
    )

    with _browser(chrome_path) as browser:
        previous_frame = browser.cdp.frames.get()
        audit = browser.diagnostics.accessibility(
            f"{local_site.base_url}/{page_name}",
            tags=("wcag2a",),
            selector="#audit-root",
        )

        with pytest.raises(CDPStaleObjectError, match="stale"):
            previous_frame.evaluate("document.title")

        current_frame = browser.cdp.frames.get()
        browser.diagnostics.accessibility(
            tags=("wcag2a",),
            selector="#audit-root",
        )
        assert current_frame.evaluate("document.title") == "Audit"

        with pytest.raises(BrowserError, match="No element matches"):
            browser.diagnostics.accessibility(
                f"{local_site.base_url}/{page_name}",
                selector="#missing",
            )
        with pytest.raises(CDPStaleObjectError, match="stale"):
            current_frame.evaluate("document.title")

    assert isinstance(audit, AccessibilityAudit)
    assert audit.axe_version == "4.12.1"
    issue = next(item for item in audit.violations if item.id == "image-alt")
    assert issue.node_count == 1
    assert issue.nodes[0].target == ("#missing-alt",)


def test_accessibility_audit_reports_an_invalid_selector(chrome_path: Path) -> None:
    with _browser(chrome_path) as browser:
        browser.page.set_content("<main>Audit</main>")

        with pytest.raises(BrowserError, match=r"Invalid selector: main::bogus\("):
            browser.diagnostics.accessibility(selector="main::bogus(")


def test_webmcp_discovery_invocation_and_cancellation_cross_the_native_boundary(
    chrome_path: Path,
    local_site: LocalSite,
) -> None:
    page_name = "webmcp.html"
    (local_site.root / page_name).write_text(
        """<!doctype html>
<output id="result">idle</output>
<script>
  const modelContext = document.modelContext ?? navigator.modelContext;
  if (typeof modelContext?.registerTool !== "function") {
    document.body.dataset.webmcpReady = "unavailable";
  } else {
    const setMessage = modelContext.registerTool({
      name: "set_message",
      description: "Sets the visible message",
      inputSchema: {
        type: "object",
        properties: {message: {type: "string"}},
        required: ["message"],
        additionalProperties: false
      },
      annotations: {readOnlyHint: false},
      execute: async ({message}) => {
        document.getElementById("result").textContent = message;
        return {message};
      }
    });
    const waitForCancel = modelContext.registerTool({
      name: "wait_for_cancel",
      description: "Waits until canceled",
      inputSchema: {type: "object", properties: {}},
      annotations: {readOnlyHint: true},
      execute: async () => new Promise(() => {})
    });
    Promise.all([setMessage, waitForCancel]).then(() => {
      document.body.dataset.webmcpReady = "true";
    });
  }
</script>
"""
    )

    with _browser(chrome_path) as browser:
        navigation = browser.native.data("navigate", url=f"{local_site.base_url}/{page_name}")
        browser.page.wait_for_function("document.body.dataset.webmcpReady !== undefined")
        if browser.page.evaluate("document.body.dataset.webmcpReady") == "unavailable":
            assert sys.platform == "darwin"
            try:
                assert browser.webmcp.list() == ()
            except BrowserError as error:
                assert error.code == "webmcp_unsupported"
            return

        tools = browser.webmcp.list()
        availability = cast(dict[str, Any], navigation["webmcp"])
        assert isinstance(availability, dict)
        assert availability["experimental"] is True
        assert availability["available"] is True
        assert 1 <= availability["toolCount"] <= len(tools)
        set_message = next(tool for tool in tools if tool.name == "set_message")
        completed = browser.webmcp.invoke(
            set_message.name,
            {"message": "WebMCP works"},
            timeout_ms=5000,
        )
        pending = browser.webmcp.invoke("wait_for_cancel", detach=True)
        canceled = browser.webmcp.cancel(pending.invocation_id)

        assert set_message.origin == local_site.base_url
        assert set_message.input_schema["type"] == "object"
        assert completed.status == "completed"
        assert completed.output == {"message": "WebMCP works"}
        assert (
            browser.page.evaluate("document.getElementById('result').textContent") == "WebMCP works"
        )
        assert canceled.status == "canceled"
        with pytest.raises(BrowserError) as missing:
            browser.webmcp.invoke("missing_tool")
        assert missing.value.code == "webmcp_tool_not_found"


def test_page_errors_are_captured_and_cleared(chrome_path: Path, local_site: LocalSite) -> None:
    (local_site.root / "index.html").write_text(
        "<script>console.log('ready', 2); throw new Error('boot failed')</script>"
    )
    with _browser(chrome_path) as browser:
        browser.page.open(f"{local_site.base_url}/index.html")

        errors = browser.diagnostics.errors()
        messages = browser.diagnostics.console()
        assert any("boot failed" in error.text for error in errors)
        assert any(message.type == "log" and message.text == "ready 2" for message in messages)

        browser.diagnostics.clear_errors()
        browser.diagnostics.clear_console()
        assert browser.diagnostics.errors() == ()
        assert browser.diagnostics.console() == ()


def test_routed_cross_origin_response_answers_cors_preflight(
    chrome_path: Path, local_site: LocalSite
) -> None:
    (local_site.root / "index.html").write_text("<title>App</title>")
    api_url = local_site.base_url.replace("127.0.0.1", "localhost") + "/api/data"
    fetch = (
        f"fetch({api_url!r}, {{headers: {{'X-Client': 'sdk'}}}}).then(response => response.json())"
    )
    with _browser(chrome_path) as browser:
        browser.page.open(f"{local_site.base_url}/index.html")
        browser.network.route(
            "**/api/data",
            RouteResponse(body='{"ok": true}', allow_origin=local_site.base_url),
        )
        assert browser.network.requests() == ()

        assert browser.page.evaluate(fetch) == {"ok": True}
        requests = browser.network.requests(url_pattern="/api/data")
        assert requests and requests[-1].url == api_url
        browser.network.clear_requests()
        assert browser.network.requests() == ()


def test_requests_report_transport_failures(chrome_path: Path) -> None:
    with _browser(chrome_path) as browser:
        assert browser.network.requests() == ()
        browser.page.evaluate("fetch('http://127.0.0.1:1/down').catch(() => null)")

        (failed,) = browser.network.requests(url_pattern="/down")

        assert failed.status is None
        assert failed.error is not None and "ERR_" in failed.error


def test_diffs_compare_files_and_urls(
    chrome_path: Path, local_site: LocalSite, tmp_path: Path
) -> None:
    for name, color in (("one", "white"), ("two", "red")):
        (local_site.root / f"{name}.html").write_text(
            f"<body style='background:{color}'><button>{name}</button>"
        )
    one, two = (f"{local_site.base_url}/{name}.html" for name in ("one", "two"))
    with _browser(chrome_path) as browser:
        browser.page.open(one)
        with pytest.raises(BrowserError) as missing:
            browser.diff.snapshot()
        assert missing.value.code == "no_baseline"

        snapshot = browser.page.observe()
        baseline = tmp_path / "baseline.txt"
        baseline.write_text(snapshot.text)
        shot = browser.page.capture.screenshot(tmp_path / "one.png")
        assert browser.diff.snapshot(baseline).changed is False
        assert browser.diff.screenshot(shot.path).matched is True
        with pytest.raises(BrowserError) as absent:
            browser.diff.snapshot(tmp_path / "absent.txt")
        assert absent.value.code == "file_not_found"

        browser.page.open(two)
        pixels = browser.diff.screenshot(shot.path, output=tmp_path / "diff.png")
        assert pixels.matched is False
        assert pixels.path == tmp_path / "diff.png"
        assert (tmp_path / "diff.png").is_file()

        urls = browser.diff.url(one, two, screenshot=True)
        assert urls.snapshot.changed is True
        assert urls.screenshot is not None and urls.screenshot.matched is False
        assert browser.page.url() == two


def test_har_stop_without_a_recording_names_the_precondition(chrome_path: Path) -> None:
    with _browser(chrome_path) as browser:
        browser.page.set_content("<p>Ready</p>")

        with pytest.raises(BrowserError) as refused:
            browser.network.har_stop()

        assert refused.value.code == "no_har_recording"
