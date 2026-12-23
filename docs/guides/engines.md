---
title: Engines and providers
description: Launch Firefox, Lightpanda, or Obscura, connect to a running browser over CDP, WebDriver BiDi, or WebDriver Classic, and drive Safari, iOS, Ladybird, and hosted browsers.
---

# Engines and providers

pyagentbrowser launches Chrome by default. `LaunchOptions.engine` selects another local browser, `LaunchOptions.provider` selects a WebDriver driver or a hosted browser, and `Browser.attach()` connects to a browser that is already running.

## Launch Firefox

Firefox runs through [WebDriver BiDi](https://w3c.github.io/webdriver-bidi/), the W3C bidirectional browser automation protocol. Install Firefox 150 or newer, then select the engine:

```python
from agentbrowser import Browser, LaunchOptions

with Browser.launch(LaunchOptions(engine="firefox")) as browser:
    browser.page.open("data:text/html,<button onclick=\"this.textContent='Done'\">Run</button>")
    result = browser.page.observe().one(role="button", name="Run").click()
    print(result.after.one(role="button").name)
    print(browser.session.status().engine)
```

```text
Done
firefox
```

The engine looks for Firefox on `PATH` and in the standard install locations. Set `executable_path` to select one binary. `ensure_installed()` prepares Chrome only, so install Firefox yourself. The Snap package, which Ubuntu installs by default, fails with `engine_unsupported_version` or `driver_failed_to_start` because it cannot use temporary profiles. Use the [Mozilla build](https://www.mozilla.org/firefox/) on those systems.

Each launch uses a fresh temporary profile and deletes it on close. `LaunchOptions` rejects `profile`, `extensions`, `args`, `allow_file_access`, `webgpu`, `ca_cert`, `capture`, and `provider` with `ValueError` when the engine is Firefox. `SessionOptions.allowed_domains` works on a launched Firefox.

## Choose an engine

| Engine | Protocol | Rejected launch options |
| --- | --- | --- |
| `chrome` | [Chrome DevTools Protocol](https://chromedevtools.github.io/devtools-protocol/) (CDP) | `storage_state` with `profile` or `extensions`, `ca_cert` with `profile` |
| `firefox` | WebDriver BiDi | `profile`, `extensions`, `args`, `allow_file_access`, `webgpu`, `ca_cert`, `capture`, `provider` |
| `lightpanda` | CDP | `profile`, `storage_state`, `extensions`, `args`, `allow_file_access`, `webgpu`, `ca_cert`, `headless=False` |
| `obscura` | CDP | The Lightpanda list and proxy bypass rules |

`AGENT_BROWSER_ENGINE` selects the engine when `LaunchOptions.engine` is unset, and the same option rules apply.

## Handle a missing engine or an unsupported action

`EngineUnavailableError` means the selected engine, driver, or provider cannot start on this host. `UnsupportedActionError` means the running browser's protocol has no implementation of the action. Both inherit from `BrowserError`.

```python
from agentbrowser import Browser, EngineUnavailableError, LaunchOptions, UnsupportedActionError

try:
    browser = Browser.launch(LaunchOptions(engine="firefox"))
except EngineUnavailableError as error:
    print(error.code)
else:
    with browser:
        try:
            browser.diagnostics.accessibility()
        except UnsupportedActionError as error:
            print(error.action)
```

| `EngineUnavailableError.code` | Cause |
| --- | --- |
| `engine_not_installed` | The browser executable was not found. |
| `engine_unsupported_version` | The browser is too old, is a Snap build of Firefox, or is another browser than the engine expects. |
| `driver_not_installed` | `safaridriver`, the Ladybird driver, or [Appium](https://appium.io/) was not found. |
| `driver_failed_to_start` | The browser or driver process exited or did not answer in time. |
| `remote_automation_disabled` | Safari refused the session. Run `safaridriver --enable`. |
| `unknown_engine` | `AGENT_BROWSER_ENGINE` names an engine the pinned release does not support. |
| `unknown_provider` | No built-in provider or configured plugin has that name. |

On Firefox and WebDriver sessions these raise `UnsupportedActionError`, and the session stays usable:

- `browser.cdp`, `browser.webmcp`, and `browser.tabs.keep()`
- `diagnostics.accessibility()`, `diagnostics.vitals()`, and the React, trace, and profiler actions
- `scripts.add_init()` and recording
- on Firefox, `page.set_content()`, `scripts.add()`, `scripts.add_style()`, `browser.clipboard`, `browser.activate()`, `capture.screenshot_if_changed()`, and print media

Open a `data:` URL in place of `page.set_content()` on Firefox. Saved flows also need Chrome, and replay fails with `BrowserError`.

## Attach to a running browser

`Browser.attach()` takes a local port or a URL. The engine probes the endpoint for CDP, WebDriver BiDi, and [WebDriver Classic](https://www.w3.org/TR/webdriver2/), so the call is the same for every browser. Start Chrome or Firefox with `--remote-debugging-port=9222`, then attach:

```python
from agentbrowser import Browser

with Browser.attach(9222) as browser:
    print(browser.session.status().engine)
    print(browser.page.title())
```

Closing the controller disconnects and leaves the browser running. Firefox accepts one BiDi client at a time.

Pass `headers` when the endpoint authenticates its connection, and `capabilities` when it is a WebDriver server such as [Selenium Grid](https://www.selenium.dev/documentation/grid/):

```python
import os

from agentbrowser import Browser

with Browser.attach(
    "https://grid.example.com",
    headers={"Authorization": f"Bearer {os.environ['GRID_TOKEN']}"},
    capabilities={"browserName": "firefox"},
) as browser:
    browser.page.open("https://example.com")
```

The engine sends `headers` only to the origin of the endpoint. Page request headers are separate. A WebDriver server is asked for a BiDi session first and falls back to WebDriver Classic. A remote debugging port gives its clients full control of the browser. Expose it on loopback or through an encrypted tunnel.

Pass `launch=LaunchOptions(engine="firefox")` to fail when the endpoint is another browser. `user_agent` applies to an attached Firefox and is ignored by an attached Chrome. `SessionOptions(pin_tab=True)` works on CDP endpoints and raises `BrowserError` on attached BiDi and WebDriver endpoints. `allowed_domains` cannot be combined with attachment.

## Drive Safari, iOS, and Ladybird

These providers start a WebDriver driver on this machine and close it with the session:

| Provider | Requires |
| --- | --- |
| `safari` | macOS with Allow Remote Automation enabled in Safari |
| `ios` | macOS with Xcode, Appium, and its XCUITest driver |
| `ladybird` | [Ladybird](https://ladybird.org/) with its WebDriver server |

```python
from agentbrowser import Browser, LaunchOptions

options = LaunchOptions(provider="ios", device="iPhone 16 Pro")

with Browser.launch(options) as browser:
    browser.page.open("https://example.com")
    print(browser.page.observe().text)
```

`device` matches part of a simulator or connected device name. When it is unset, the engine picks an iPhone simulator. `capabilities` adds W3C or vendor capabilities to the driver session, such as `{"appium:noReset": True}`.

These sessions currently use WebDriver Classic. It covers navigation, snapshots and refs, form and element commands, evaluation, screenshots, tabs, cookies, storage, and viewport size. Network interception, console messages, and other emulation raise `UnsupportedActionError`. `SessionStatus.page_count` is 0 on a WebDriver Classic session. Use `browser.tabs.list()` to count tabs. These providers cannot enforce `allowed_domains`, and `LaunchOptions` rejects the combination.

## Use a hosted browser

`browserbase`, `browserless`, `browser-use`, `kernel`, and `agentcore` connect to hosted browsers. They need the service's credentials in the environment and can create billable sessions:

```python
from agentbrowser import Browser, LaunchOptions

with Browser.launch(LaunchOptions(provider="browserbase")) as browser:
    browser.page.open("https://example.com")
```

Another name selects a [`browser.provider` plugin](https://agent-browser.dev/plugins). The plugin is a local executable that returns an `endpoint` with optional `headers` and `capabilities`, and the engine probes that endpoint for its protocol. Register plugins as a JSON array before creating the controller:

```bash
export AGENT_BROWSER_PLUGINS='[{"name":"cloud-browser","command":"/usr/local/bin/cloud-browser","capabilities":["browser.provider"]}]'
```

Then select it with `LaunchOptions(provider="cloud-browser")`. Plugins run with the permissions of the Python process.

## Connect through a proxy or a private CA

Remote endpoints and hosted browsers follow `HTTPS_PROXY`, `HTTP_PROXY`, `ALL_PROXY`, and `NO_PROXY`. Loopback endpoints connect directly. The proxy URL must use `http://`. A SOCKS or `https://` proxy fails with `BrowserError`. `LaunchOptions.proxy` configures page traffic in a launched browser and has no effect on these connections.

`LaunchOptions(use_system_ca=True)` makes provider API calls and endpoint connections trust the operating system's certificate store. It also applies through `Browser.attach(..., launch=...)`. `ca_cert` adds one CA file for a provider session.

## Limit scrolling animation

Chrome and Firefox launch with smooth scrolling off, so page-triggered scrolls finish at once and later positions are stable. Pass `LaunchOptions(smooth_scrolling=True)` to keep native animation for a page that depends on it or for a recording. An attached browser accepts the same option.

## Join a Personal Agent Protocol session

The engine's `poppy_join` action is experimental and has no typed method. It joins a launched Chrome to a site's [Personal Agent Protocol](https://personalagentprotocol.org/docs/1.0/spec) session. The `authorizer` is a shell command that runs on this machine with the permissions of the Python process:

```python
from agentbrowser import Browser, LaunchOptions

options = LaunchOptions(args=("--webrtc-ip-handling-policy=disable_non_proxied_udp",))

with Browser.launch(options) as browser:
    response = browser.native.execute(
        "poppy_join",
        url="https://app.example.com",
        authorizer="node /absolute/path/to/authorize.mjs",
    )
    print(response.success, response.raw.get("code"))
```

A failure after the join starts closes the browser. The [upstream guide](https://agent-browser.dev/poppy) defines the authorizer contract and error codes.

See [Browser controllers](/reference/browser) for every option and [Environment and platforms](/reference/environment) for the matching variables.
