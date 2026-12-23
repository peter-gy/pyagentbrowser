---
title: Migration guide
description: Update applications for pyagentbrowser 0.45, 0.43, and 0.41 contracts and the scoped browser agent API.
---

# Migration guide

Each section lists the replacement for a changed contract.

## Upgrade to pyagentbrowser 0.45

### Pass the endpoint to `Browser.attach()`

`Browser.attach()` takes a local port or a URL, and `CDPTarget` is gone. The engine probes the endpoint, so the same call attaches to Chrome, Firefox, and a WebDriver server:

```python
from agentbrowser import Browser

browser = Browser.attach(9222)
browser = Browser.attach("wss://browser.example.com", headers={"Authorization": "Bearer ..."})
```

Remove `auto_connect`. The endpoint always took precedence over it. `attach(..., launch=...)` raises `ValueError` for options that only a local launch can honor, such as `profile`, `extensions`, and `args`.

### Omit `allowed_domains` to run without containment

`SessionOptions.allowed_domains` defaults to `None`. An empty sequence raises `ValueError`, and so does an `AGENT_BROWSER_ALLOWED_DOMAINS` variable that lists no domain. Earlier releases ran without containment in both cases. Pass at least one domain, or omit the option and unset the variable.

### Opt in to smooth scrolling

Chrome and Firefox launch with smooth scrolling off, and input commands return after the page stops scrolling. Pass `LaunchOptions(smooth_scrolling=True)` for a page or a recording that needs the animation.

### Take a new snapshot after a page load

A ref from a replaced document raises `StaleRefError`. A replaced iframe expires only the refs inside it, and on Chrome the refs of one tab stay valid while another tab is active. `page.back()` and `page.forward()` restore the earlier refs when the browser restores the page from its [Back/Forward Cache](https://web.dev/articles/bfcache).

### Catch `FormRefusedError` for a control that refuses an action

`fill`, `type`, `check`, `uncheck`, and `select` check the control first and leave its value unchanged when they cannot act. `FormRefusedError` inherits from `BrowserError` and names the cause in `reason`, such as `disabled` or `option_not_found`. Pass the option to `Ref.select()` by position. `ref.select(value="b")` is now `ref.select("b")`.

### Press and release keys by name

`keyboard.down(key)` and `keyboard.up(key)` send the complete key event and hold modifiers for later keyboard and mouse input. They no longer take `code` or `text`. Use `keyboard.dispatch()` to set those fields.

### Read typed diff results

`browser.diff.snapshot(path)` compares the page with a snapshot file, and `browser.diff.snapshot()` with the tab's last snapshot. It takes capture settings as `spec=SnapshotSpec(...)`. `snapshot.diff()` compares a captured snapshot with the current page. `browser.diff.screenshot()` and `browser.diff.url()` return `ScreenshotDiff` and `UrlDiff`.

### Match the screenshot format to the path

The path suffix selects the screenshot format. A `format` that conflicts with the suffix raises `ValueError`, and so does a `.webp` path. `click(new_tab=True)` raises `ValueError` when it is combined with `button`, `modifiers`, or `click_count`.

### Review policy entries that name a category member

The engine maps every action to a policy category, and an action name now covers its whole category. An entry in `confirm_actions` or a policy file that names no action or category raises `ValueError`. A `click` rule also covers `dblclick`, for example. `page.wait_for_function()` runs page script, so a policy with an allow list must allow `evaluate` as well as `wait`. [Browser safety](/concepts/safety) lists the categories.

### Clear stored state by target

`browser.state.clear()` needs exactly one of a path, `restore_key`, or `all=True`:

```python
browser.state.clear(all=True)
```

`browser.state.list()` returns `StateFile` values and `browser.state.show(path)` returns `StateFileDetails`. Replace `list()["files"]` with iteration and `show(path)["state"]` with `show(path).state`.

### Send session settings through `settings` in raw commands

The engine ignores the top-level `pinTab`, `restoreKey`, `restoreSave`, and `restoreCheck*` fields of a raw command. Use `SessionOptions(pin_tab=...)` and `RestoreOptions`, or send `settings={"pin-tab": True}` with the command.

### Read frames from `frames` in raw `frame` listings

`browser.native.data("frame", list=True)` returns `frames`, a flat list of `frameId`, `parentFrameId`, `name`, and `url`. `frameTree` and `oopifFrameTrees` are gone. A frame URL now includes its fragment, so `frames.get(url=...)` must include it too.

### Open loopback hosts over HTTP

`page.open("localhost:8000")` opens `http://localhost:8000`. Other hosts without a scheme still use HTTPS. `tabs.new()` adds the scheme by the same rule.

### Load the `vercel` skill

The bundled `protected-vercel-deployments` skill is now `vercel`.

## Upgrade to pyagentbrowser 0.43

### Handle `EngineWarning`

Typed methods and `browser.native.data()` emit the engine's response warning as an `EngineWarning` through `warnings.warn`. A test suite that turns warnings into errors needs one of these:

```python
import pytest

from agentbrowser import EngineWarning

with pytest.warns(EngineWarning, match="dialog is blocking the page"):
    browser.page.find.role("button", name="Publish").click()
browser.dialogs.accept()
```

```toml
[tool.pytest.ini_options]
filterwarnings = ["error", "ignore::agentbrowser.EngineWarning"]
```

The engine also warns once per launched browser when Chrome is behind the stable release and newer releases fixed CVEs. It requests the Chrome release feed to decide. Set `AGENT_BROWSER_NO_VERSION_CHECK=1` in test and offline environments to skip that request.

### Read hints through `Ref.hint`

`Snapshot.text` prints a `hint="..."` token after the attribute block of a control whose accessible name is empty or shared with another ref:

```text
- button "Delete" [ref=e7] hint="in:Invoice 42"
```

Code that parses tree lines must accept the token. Read `Ref.hint`, and pass `hint=` to `Snapshot.one()` or `Snapshot.all()` to select by it.

### Connection variables select the browser for every launch

`AGENT_BROWSER_CDP`, `AGENT_BROWSER_AUTO_CONNECT`, and `AGENT_BROWSER_PROVIDER` now apply to `Browser.launch()` as well as to a lazily started `Browser()`. Unset them in a process that must launch a local browser, or name the target with `Browser.attach(...)` or `LaunchOptions.provider`.

### Launch a local browser for downloads

`browser.downloads` raises `BrowserError` on a browser the session attached to. Move download workflows to a session that launches its own browser.

### Send complete values in a raw `launch`

A raw `browser.native` `launch` command changes the launch settings it names and keeps the session's current value for every field it omits. Name each setting a relaunch must change. A proxy URL with credentials is split into server, username, and password, and its credentials are percent-decoded.

On a session attached through CDP or a provider, the engine ignores launch settings that apply to a local browser, such as `profile`, `extensions`, and `args`, and lists them under `lifecycle.settings` in the response.

### Name sessions with letters, digits, hyphens, and underscores

From 0.43.0.1, `SessionOptions(session_id=...)` raises `ValueError` for any other character, because the name becomes a file name in the session directory. Rename a session that used dots, spaces, or path separators. `agentbrowser.session_id()` returns a valid name.

### Read a namespaced session's files from its namespace directory

From 0.43.0.1, a session with `SessionOptions(namespace=...)` writes its `.engine`, `.provider`, `.extensions`, and `.stream` files under `namespaces/<name>/run/` in the socket directory. Earlier releases wrote them to the base socket directory. `browser.session.status().socket_dir` returns the directory.

### Allow the action a semantic query performs

From 0.43.0.2, the engine checks a semantic query under its locator command and under the action it performs. `page.find.role("button").click()` matches `getbyrole` and `click`, and `.text()` matches `getbyrole` and `gettext`. A `confirm_actions` entry or a policy rule for `click`, `fill`, `check`, `hover`, or `gettext` now pauses or denies the matching query. An action policy with an allow list must name both actions:

```json
{
  "allow": ["getbyrole", "click", "gettext"]
}
```

## Upgrade to pyagentbrowser 0.41

### Pass one `RouteResponse` to `network.route()`

```python
from agentbrowser import RouteResponse

browser.network.route(
    "**/api/profile",
    RouteResponse(status=200, body='{"name":"Ada"}', content_type="application/json"),
    resource_types=["fetch"],
)
```

Move `status`, `body`, `content_type`, and `headers` keywords into
`RouteResponse`, and pass it as the second argument. Replace
`resource_type="fetch"` with `resource_types=["fetch"]`.

### Read and clear capture buffers

| Previous call | Replacement |
| --- | --- |
| `network.requests(clear=True)` | `network.clear_requests()` |
| `diagnostics.console(clear=True)` | `diagnostics.clear_console()` |
| `network.request_detail(id)` | `network.request(id)` |

`network.request()` returns `NetworkRequest` with `response_body` set.
`diagnostics.errors()` returns `PageError` records with `text`, `url`, `line`,
and `column`. `ConsoleMessage` carries `type`, `text`, and `args`.

### Set one cookie per `cookies.set()` call

```python
browser.cookies.set("session", "abc", url="https://example.com", http_only=True)
```

Replace `cookies.set(cookies=[...])` with one `cookies.set(name, value, ...)`
call per cookie, or send the batch through
`browser.native.data("cookies_set", cookies=[...])`.

### Rely on required model fields

`Cookie.domain`, `path`, `expires`, `http_only`, `secure`, and `session` are
always set, and a session cookie reports `expires == -1`. `TabInfo.target_id`
and `TabSwitchResult.target_id` are always set. Remove `None` checks for these
fields.

### Read embedded skills through `Skill`

| Previous call | Replacement |
| --- | --- |
| `skills.list()` | `[skills.get(name) for name in skills.available()]` |
| `skills.parts(name)` | `skills.get(name).parts` |
| `skills.part(name, path).content` | `skills.read(name, path)` |
| `skills.markdown(name, full=True)` | `skills.get(name).markdown(full=True)` |
| `skill.content` | `skill.read()` |
| `skill.markdown` | `skill.markdown()` |

`Skill.parts` holds relative path strings. Drop `full=True` from `get()`
calls and replace `SkillPart` and `SkillFile` imports with these path strings
and `read()`.

### Read the result of `state.load()`

`state.load()` returns `StateLoadResult`. Check `skipped_origins` for saved
origins whose Web Storage was not restored because the page was elsewhere.

## Migrate to scoped browser agents

The scoped API gives each browser operation an explicit page or frame handle.
Update controller lifecycle, frame selection, and screenshot delivery together.

### Move document operations to `browser.page`

```python
browser.page.open("https://example.com")
snapshot = browser.page.observe()
browser.page.find.role("button", name="Save").click()
screenshot = browser.page.capture.screenshot("artifacts/page.png")
```

The `Browser` owns lifecycle, tabs, session policy, storage, network, and raw
native access. The `Page` owns navigation, reading, evaluation, waits, queries,
snapshots, scrolling, geometry, frames, and capture.

### Create and retrieve controllers explicitly

```python
import agentbrowser
import agentbrowser.agent as browser_agent

browser = browser_agent.create("review")

# A later call in the same Python process
browser = browser_agent.get("review")

browser_agent.close("review")
```

Replace `connect()` with `create()` at ownership boundaries and `get()` at
retrieval sites. Replace `disconnect()` with `close()`. `create()` raises
`ValueError` for a registered name, and `get()` raises `KeyError` for an
unknown name, so a misspelled name cannot start another browser.

### Carry frame scope through a handle

```python
preview = browser.page.frames.get(selector="iframe[title='Preview']")
preview.wait_for_text("Ready")
snapshot = preview.observe()
print(preview.evaluate("document.title"))
```

Replace ambient frame selection with `Page.frames.get()`. Move observation,
queries, evaluation, waits, scrolling, geometry, and capture to the returned
`Frame`. Return to the main document by using `browser.page`.

### Read screenshot content

```python
screenshot = preview.capture.screenshot("artifacts/preview.png")
content = screenshot.content()
print(content.media_type, len(content.data))
```

`Screenshot.content()` returns image bytes and MIME type. Notebook frontends
can render the screenshot through standard image display protocols. An agent
host forwards the content through its own image channel. See
[Code-mode integration](/guides/code-mode).

### Import public types from `agentbrowser`

```python
from agentbrowser import (
    NativeParseError,
    Snapshot,
    SnapshotSpec,
)
```

Replace imports from `agentbrowser.models`, `agentbrowser.domains`,
`agentbrowser.domains_async`, `agentbrowser.query`, and
`agentbrowser.query_async` with their public `agentbrowser` exports. Internal
modules now follow capability ownership and are outside the supported import
contract.

Replace `snapshot.browser` and `ref.browser` with `snapshot.document` and
`ref.document`. They return the producing page or frame handle. Keep the browser
controller separately when a task needs session-wide operations.

Use `print(browser_agent.help())` for the installed SDK task map. Python's
built-in `help(browser_agent)` describes the module's signatures.
