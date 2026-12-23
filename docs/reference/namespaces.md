---
title: Capability namespace reference
description: Exact method contracts for page, query, capture, tabs, state, network, input, diagnostics, WebMCP, saved flows, CDP, and native namespaces.
---

# Capability namespace reference

`Browser` and `AsyncBrowser` expose the same capability namespaces. Asynchronous methods await the same operation and return the same model unless this page states a difference.

| Namespace | Job |
| --- | --- |
| `page` | Page identity, navigation, frames, content, reading, queries, capture, and waits |
| `page.find` | Live element queries for one page or frame |
| `page.capture`, `diff`, `downloads` | Files and page evidence |
| `tabs`, `session` | Browser targets and session status |
| `cookies`, `storage`, `state` | Live and serialized browser data |
| `network` | Routing, requests, credentials, and HAR capture |
| `keyboard`, `mouse`, `clipboard` | User input |
| `emulation` | Device and environment settings |
| `scripts` | Page code and initialization scripts |
| `diagnostics`, `dialogs` | Runtime inspection and JavaScript dialogs |
| `webmcp`, `dashboard` | Agent tools and session observability |
| `flows` | Recorded tasks saved as replayable requests |
| `cdp` | Direct Chrome DevTools Protocol access |
| `native` | Complete pinned engine protocol |

## `browser.page`

`browser.page` returns a handle for the configured or currently active target.
Retain that handle when subsequent commands must use the same page.
`browser.tabs.get()` selects an exact browser target. `page.frames.get()` returns a `Frame` whose
observation, queries, evaluation, waits, capture, and ref actions share one
frame scope.

| Method | Contract |
| --- | --- |
| `open(url, *, wait_until="load")` | Add a missing scheme, HTTP for loopback hosts and HTTPS for others, and navigate. Returns `None`. |
| `title()` | Return this document's title. |
| `url()` | Return this document's URL. |
| `content()` | Return this document's HTML. |
| `set_content(html)` | Replace this page's document. |
| `evaluate(script)` | Evaluate JavaScript in this document's default execution context, await promises, and return the JSON value. `NaN`, `Infinity`, `-Infinity`, and `-0` become `float`, a `BigInt` becomes `int`, and `undefined` becomes `None`. |
| `read(url=None, *, mode=None, filter=None, timeout_ms=None, headers=None, allowed_domains=None)` | Return `ReadResult` for an explicit URL or this page's rendered document. |
| `ready(*, timeout_ms=None, min_text_length=1)` | Wait for minimum body text. |
| `back()`, `forward()` | Step through history and return `HistoryResult`. Invalidates direct CDP frame and execution-context handles. |
| `reload()` | Reload the page. Invalidates direct CDP frame and execution-context handles. |
| `wait_for_text(text, *, timeout_ms=None)` | Wait for text. |
| `wait_for_selector(selector, *, state="visible", timeout_ms=None)` | Wait for attached, detached, hidden, or visible selector state. |
| `wait_for_url(pattern, *, timeout_ms=None)` | Wait for a URL pattern. |
| `wait_for_function(predicate, *, timeout_ms=None)` | Wait for a JavaScript predicate. |
| `wait_for_load_state(state="load")` | Wait for a load state. |
| `observe(spec=None)` | Capture a `Snapshot` bound to this page or frame. |
| `upload(selector, *files)` | Set the files of a file input. Relative paths resolve against the Python process working directory. |
| `scroll.by(*, x=0, y=0, selector=None)` | Scroll a document or container at once and return `ScrollResult`. |
| `geometry(selector=None)` | Measure bounds, client size, scroll size, and overflow for a document or element. |
| `frames.tree()` | Return descendant frame handles with browser frame IDs, names, URLs, and parent IDs. |
| `frames.get(*, id=None, selector=None, name=None, url=None)` | Resolve exactly one frame. ID, name, and URL search descendants. A selector resolves an owning element in this document. |

`frames.get()` supplies the frame identity from the browser. Direct `Frame`
and `AsyncFrame` construction requires a non-empty `frame_id` keyword argument.

Frame load waits accept `none`, `domcontentloaded`, and `load`. Network-idle
tracking belongs to the page target.
`Page` adds navigation, document replacement, history, and `read()` to the
document operations shared with `Frame`. Use the owning `Page` for those
operations.

## `page.find`

| Factory | Match |
| --- | --- |
| `css(selector)` | CSS selector |
| `xpath(expression)` | XPath expression |
| `role(role, *, name=None, exact=False)` | Accessible role and optional name |
| `text(text, *, exact=False)` | Visible text |
| `label(label, *, exact=False)` | Associated label |
| `placeholder(placeholder, *, exact=False)` | Input placeholder |
| `alt_text(text, *, exact=False)` | Image alternative text |
| `title(text, *, exact=False)` | Title attribute |
| `test_id(test_id)` | `data-testid` attribute |

`Query.click(*, button="left", modifiers=())`, `dblclick(*, button="left", modifiers=())`, `fill(value)`, `check()`, and `hover()` return the query. `Query.text()` returns a string. A refused `fill` or `check` raises `FormRefusedError`.

## `page.capture`, `browser.diff`, and `browser.downloads`

| Method | Contract |
| --- | --- |
| `capture.screenshot(path=None, *, selector=None, full_page=False, annotate=False, output_dir=None, format=None, quality=None, wait_ms=100)` | Write a PNG or JPEG screenshot and return `Screenshot`. JPEG quality ranges from 0 through 100. |
| `capture.screenshot_if_changed(path=None, *, selector=None, full_page=False, annotate=False, output_dir=None, format=None, quality=None, threshold=0.0, wait_ms=100)` | Compare pixels with the prior capture of the same document and capture mode. Return `ScreenshotObservation`, with an image when the changed-pixel ratio exceeds `threshold`. |
| `capture.pdf(path=None, *, print_background=True, landscape=False, prefer_css_page_size=False)` | Write a PDF and return its `Path`. |
| `frame.capture.screenshot(path=None, *, selector=None, annotate=False, output_dir=None, format=None, quality=None, wait_ms=100)` | Capture the visible frame rectangle, clipped by enclosing frames and overflow containers, or the element that `selector` matches in the frame. Annotation boxes use frame coordinates. |
| `frame.capture.screenshot_if_changed(path=None, *, selector=None, annotate=False, output_dir=None, format=None, quality=None, threshold=0.0, wait_ms=100)` | Conditionally capture the visible frame rectangle. Each frame keeps its own comparison baseline. |
| `diff.snapshot(baseline=None, *, spec=None)` | Compare the active page with a snapshot file, or with the tab's last snapshot. Return `SnapshotDiff`. |
| `diff.screenshot(baseline, *, output=None, threshold=0.1, selector=None, full_page=False)` | Compare the active page's pixels with an image file. Return `ScreenshotDiff`. |
| `diff.url(before, after, *, wait_until="load", selector=None, compact=False, max_depth=None, screenshot=False, full_page=False)` | Open two URLs in the active tab, compare them, and return `UrlDiff`. Invalidates direct CDP handles. |
| `downloads.download(selector, path)` | Click a selector and return the completed download path. |
| `downloads.wait(path=None, *, timeout_ms=None)` | Wait for the next download. |

`format` is `png` or `jpeg`. By default the path suffix selects it, and PNG applies to other paths. `wait_ms` must be non-negative. `threshold` ranges from 0 through 1. Pillow-backed screenshot members require the `images` extra.

Screenshot paths expand `~` and create parent directories. Full-page and PDF
capture belong to the owning page.

## `browser.tabs`

| Method | Contract |
| --- | --- |
| `list()` | Return open tabs as `tuple[TabInfo, ...]`. |
| `get(*, id=None, label=None, index=None)` | Return a `Page` bound to one exact browser target. |
| `new(url=None, *, label=None)` | Create a tab. An optional host-like URL is normalized. |
| `open(url, *, label=None, reuse=True, wait_until="load")` | Normalize and open a URL. Reuse a matching label by default. `wait_until` applies to reused-tab navigation, while new-tab creation requires an explicit readiness wait. |
| `switch(*, id=None, label=None, index=None)` | Switch by exactly one selector and return `TabSwitchResult`. `index=1` maps to stable ID `t1` and is not positional. |
| `close(*, id=None, label=None, index=None)` | Close a selected or active tab and return `TabCloseResult`. Numeric `index` maps to the stable `tN` suffix. |
| `keep(mode, *, id=None, label=None, index=None)` | Run a selected or active tab as `live`, `throttled`, or `frozen` in the background. The active tab cannot be frozen. |

Labels are unique within one session. They start with an ASCII letter and contain letters, digits, hyphens, or underscores.

New tabs inherit configured session headers, credentials, user agent, locale,
timezone, geolocation, offline mode, routes, color scheme, and init scripts
before their first navigation. The native `click` action with `newTab=True`
uses the same setup path.

## `browser.session`

`session.status() -> SessionStatus` reports native session identity, process state, browser state, restore validation, and the latest persistence result. It can inspect a lazy session before the browser launches. `engine` names the launched engine or WebDriver provider. For an attached browser it is `chrome` over CDP, the reported browser name over WebDriver BiDi, and `webdriver` over WebDriver Classic unless `LaunchOptions.engine` names one.

## `browser.cookies`

| Method | Contract |
| --- | --- |
| `get(urls=None, *, unsafe_export_all=False)` | Return cookies visible to selected URLs. |
| `set(name, value, *, url=None, domain=None, path=None, expires=None, http_only=None, secure=None, same_site=None)` | Set one cookie. Without `url` or `domain`, the cookie belongs to the active page URL. |
| `clear(*, unsafe_clear_all=False)` | Clear cookies. A restricted session requires explicit unscoped authorization. |

Set several cookies in one native call with `browser.native.data("cookies_set", cookies=[...])`. The domain allowlist checks every entry.

## `browser.storage` and `browser.state`

| Method | Contract |
| --- | --- |
| `storage.get(key=None, *, area="local")` | Return one string value, or `None` for a missing key. Without `key`, return a mapping of every entry. |
| `storage.set(key, value, *, area="local")` | Write one storage value. |
| `storage.clear(*, area="local")` | Clear one storage area. |
| `state.save(path=None, *, unsafe_export_all=False)` | Write cookies and origin storage to a state file. |
| `state.load(path, *, unsafe_import_all=False)` | Load a state file and return `StateLoadResult`. Web Storage is written only for the active page's origin. Domain-restricted sessions reject this operation. |
| `state.list()` | Return a `StateFile` for each file in the engine's saved-state directory. |
| `state.show(path)` | Return `StateFileDetails` with cookie and origin counts and the saved content. |
| `state.clear(path=None, *, restore_key=None, all=False)` | Delete one file, the files of one restore key, or every saved file, and return `StateClearResult`. Exactly one target is required. |
| `state.clean(*, days=30)` | Remove saved state older than the requested age. |
| `state.rename(path, name)` | Rename one saved-state record. |

## `browser.network`

| Method | Contract |
| --- | --- |
| `route(url, response=None, *, abort=False, resource_types=None)` | Answer matching requests with a `RouteResponse`, abort them, or continue them. A response and `abort=True` are mutually exclusive. |
| `unroute(url=None)` | Remove one route or every route. |
| `requests(*, url_pattern=None, resource_type=None, method=None, status=None)` | Start capture on first use and return captured `NetworkRequest` records. |
| `clear_requests()` | Empty the request capture buffer. |
| `request(request_id)` | Return one `NetworkRequest` with its response body. |
| `har_start(*, content="text")` | Start HTTP Archive capture. Content is `text`, `all`, or `none`. |
| `har_stop(path=None)` | Stop capture and return the written path. Raises `BrowserError` with `code="no_har_recording"` when capture is not running. |
| `credentials(username, password)` | Set HTTP authentication credentials. |

`RouteResponse(allow_origin=...)` answers CORS preflights from that origin and adds `Access-Control-Allow-Origin` to the mocked response.

## `browser.keyboard`

| Method | Contract |
| --- | --- |
| `type(text)` | Type text with keyboard events. |
| `insert_text(text)` | Insert text directly. |
| `press(key)` | Press a key or chord such as `Control+A`. |
| `down(key)` | Hold a key. A held modifier applies to later `browser.keyboard` and `browser.mouse` input. |
| `up(key)` | Release a held key. |
| `dispatch(event_type, *, key=None, code=None, text=None)` | Send one keyboard event with exactly the given fields. |

## `browser.mouse`

| Method | Contract |
| --- | --- |
| `move(x, y)` | Move to CSS pixel coordinates. |
| `down(*, button="left")`, `up(*, button="left")` | Dispatch a mouse button transition. |
| `wheel(delta_y=100, *, delta_x=0, x=0, y=0)` | Dispatch wheel input. |
| `dispatch(event_type, *, x=0, y=0, button="none", click_count=0)` | Dispatch a low-level mouse event. |

## `browser.clipboard`

`read()` returns text. `write(text)`, `copy()`, and `paste()` mutate clipboard or page selection state and return `None`.

## `browser.emulation`

| Method | Contract |
| --- | --- |
| `viewport(width, height, *, device_scale_factor=1.0, mobile=False)` | Set CSS viewport and device scale. |
| `device(name)` | Apply a named device preset. |
| `headers(headers)` | Set extra HTTP headers. |
| `offline(enabled=True)` | Set network offline emulation. |
| `user_agent(value)` | Set the browser user agent. |
| `media(*, media=None, color_scheme=None, reduced_motion=None, features=None)` | Set CSS media features. |
| `timezone(timezone_id)` | Set the emulated timezone. |
| `locale(locale)` | Set the emulated locale. |
| `geolocation(latitude, longitude, *, accuracy=None)` | Set coordinates. |
| `permissions(permissions, *, origin=None)` | Grant permissions for an optional origin. |

## `browser.scripts`

| Method | Contract |
| --- | --- |
| `add_init(script=None, *, path=None)` | Register inline or file-backed JavaScript for future documents and return its identifier. |
| `remove_init(identifier)` | Remove one init script. |
| `add(script=None, *, url=None)` | Inject JavaScript into the current document. |
| `add_style(content=None, *, url=None)` | Inject CSS into the current document. |

Supply one inline value or URL according to the method signature.

## `browser.dialogs` and `browser.dashboard`

| Method | Contract |
| --- | --- |
| `dialogs.status()` | Return current JavaScript dialog state. |
| `dialogs.accept(prompt_text=None)` | Accept a dialog and optionally provide prompt text. |
| `dialogs.dismiss()` | Dismiss a dialog. |
| `dashboard.status()` | Return configured dashboard stream status. |
| `dashboard.stop()` | Stop streaming and release the dashboard helper. |

## `browser.diagnostics`

| Method | Contract |
| --- | --- |
| `console()` | Return `ConsoleMessage` records. |
| `clear_console()` | Empty the console buffer. |
| `errors()` | Return `PageError` records for uncaught page exceptions. |
| `clear_errors()` | Empty the page error buffer. |
| `vitals()` | Reload the active page, wait three seconds, and return Core Web Vitals plus navigation and React hydration timing. |
| `accessibility(url=None, *, tags=(), selector=None)` | Run axe-core and return `AccessibilityAudit`. |
| `react_tree(*, selector=None)` | Return React tree data. Launch with `AGENT_BROWSER_ENABLE=react-devtools`. |

## `browser.webmcp`

| Method | Contract |
| --- | --- |
| `list()` | Return page-provided tools as `WebMCPTool` models. |
| `invoke(tool, params=None, *, frame_id=None, detach=False, timeout_ms=None)` | Start a tool call and return `WebMCPInvocation`. |
| `result(invocation_id, *, timeout_ms=None)` | Wait for a detached invocation. |
| `cancel(invocation_id)` | Cancel an active invocation. |

## `browser.flows`

Saved flows are experimental in the embedded engine. `steps()` and `save()` need a recording, from `start()` or `LaunchOptions(capture=["flow"])`.

| Method | Contract |
| --- | --- |
| `start()` | Record commands and their requests. A running browser is not relaunched. Without a browser, recording begins at the next launch. |
| `stop()` | End the recording and discard its steps. Emits `EngineWarning` when unsaved steps are discarded. |
| `steps()` | Return the `FlowRecording` of commands captured so far. |
| `save(name, *, params=None, description=None, output=None, from_step=None, to_step=None, timeout_ms=None)` | Save recorded steps as a named flow and return `SavedFlow`. Each `params` value found in the recording becomes that parameter. |
| `run(name, *, params=None, origin=None, allow_writes=(), where=None, fields=(), limit=None, timeout_ms=None)` | Send the flow's requests and return `FlowRun`. Works before a browser is launched. |
| `list(*, origin=None)` | Return a `FlowSummary` for each flow on disk, optionally for one registrable domain. |

A flow name uses letters, digits, `-`, and `_`. `params` and `where` map strings to strings. `allow_writes` takes `"all"` or a sequence of write IDs from `SavedFlow.writes`. A write it leaves out raises `ConfirmationRequired` with the `policy_action` `flow_write:<id>`. `fields` takes dotted paths. `timeout_ms` on `save()` bounds the wait for requests still loading, and on `run()` it bounds the whole run.

`run()` raises `FlowRunError` when the site stops the run. See [Record and run saved flows](/guides/flows).

## `browser.cdp`

Every operation requires a CDP browser and raises `UnsupportedActionError` on Firefox and WebDriver sessions.

| Method | Contract |
| --- | --- |
| `frames.list()` | Return frames for the active page target. |
| `frames.get(*, selector=None, name=None, url=None)` | Return exactly one frame. |
| `evaluate(script, *, frame=None, extension_id=None, context=None, await_promise=True, return_by_value=True)` | Evaluate in a frame or execution context. |
| `send(method, params=None, *, session_id=None)` | Send one raw protocol method. |
| `target(*, label=None, url=None, target_id=None)` | Return a direct page-target handle. |

These methods require the `cdp` extra. Frame and execution-context handles expire after navigation-like transitions. Target handles resolve their selected page target when an operation runs.

## `browser.native`

| Method | Contract |
| --- | --- |
| `execute(action, **params)` | Return the complete `BrowserResponse` envelope. |
| `data(action, *, expect="object", **params)` | Check success and return data. Use `expect="any"` for arbitrary JSON. |

Typed and raw calls share browser preparation, policy, confirmation, lifecycle, and invalidation behavior. Raw `execute()` preserves unsuccessful and confirmation-required envelopes.
