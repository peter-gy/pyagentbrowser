---
title: Browser controller reference
description: Exact construction, lifecycle, configuration, installation, and page-handle contracts for Browser and AsyncBrowser.
---

# Browser controller reference

Import the public controller and configuration objects from `agentbrowser`.

```python
from agentbrowser import Browser, LaunchOptions, SessionOptions
```

`AsyncBrowser` exposes the same operations with awaitable engine calls.

## Construction

| API | Contract |
| --- | --- |
| `Browser(*, session=None)` | Create a lazy controller. The first browser-dependent operation launches a local browser. |
| `Browser.launch(options=None, *, session=None)` | Launch a local browser or provider and return an active controller. |
| `Browser.attach(endpoint, *, headers=None, capabilities=None, launch=None, session=None)` | Connect to one running browser and select a responsive tab. |
| `AsyncBrowser(...)` | Create the asynchronous lazy controller. |
| `await AsyncBrowser.launch(...)` | Launch before returning the asynchronous controller. |
| `await AsyncBrowser.attach(...)` | Attach before returning the asynchronous controller. |

`Browser.launch()` raises `BrowserInstallError` when browser preparation fails, `EngineUnavailableError` when the engine, driver, or provider cannot start, and `BrowserError` for other launch failures.

| `attach()` argument | Contract |
| --- | --- |
| `endpoint` | A port on this machine from 1 through 65535, or an `http`, `https`, `ws`, or `wss` URL. |
| `headers` | HTTP headers for the connection, such as `Authorization`. The engine sends them only to the endpoint's origin. |
| `capabilities` | W3C or vendor capabilities for a WebDriver server. |
| `launch` | `LaunchOptions` that apply to a running browser. |

The engine probes the endpoint for Chrome DevTools Protocol (CDP), WebDriver BiDi, and WebDriver Classic. On a CDP endpoint whose renderers are all discarded, attachment attempts to reactivate the first tab before failing. See [Engines and providers](/guides/engines#attach-to-a-running-browser).

## Lifecycle

| Member | Contract |
| --- | --- |
| `closed` | Report terminal controller state. |
| `is_launched` | Report whether this controller has observed an active browser. |
| `close() -> CloseResult` | Release owned resources. Repeated calls return the cached terminal result or re-raise the cached close error. |
| `AsyncBrowser.close(*, timeout=None)` | Share one close operation. An optional timeout limits this caller's wait in seconds while cleanup continues. |
| `activate()` | Bring the local browser window forward and return the controller. |

Both controllers support context managers. Commands after close raise `RuntimeError`.

Closing releases controller-owned browser, dashboard stream, direct CDP, confirmation, and native helper-process resources. A persistence failure completes cleanup, then raises `RestoreSaveError` with the terminal `CloseResult` on `error.result`.

## `browser.page`

| Method | Returns | Behavior |
| --- | --- | --- |
| `open(url, *, wait_until="load")` | `None` | Normalize a host-like URL, launch when needed, and navigate. |
| `observe(spec=None)` | `Snapshot` | Capture an accessibility snapshot and bind its refs to this document. |
| `read(url=None, *, mode=None, filter=None, timeout_ms=None, headers=None, allowed_domains=None)` | `ReadResult` | Read an explicit URL or this page's rendered document. `filter` narrows headings or `llms.txt` sections. |
| `title()` | `str` | Return this document's title. |
| `url()` | `str` | Return this document's URL. |
| `content()` | `str` | Return this document's HTML. |
| `evaluate(script)` | JSON-compatible value | Evaluate JavaScript through the native engine. |
| `wait_for_text(text, *, timeout_ms=None)` | `None` | Wait for page text. |
| `wait_for_url(pattern, *, timeout_ms=None)` | `None` | Wait for a native URL pattern. |
| `wait_for_load_state(state="load")` | `None` | Wait for a load state. |

`browser.page` also provides document replacement, history, readiness, selector,
function, frame, capture, scrolling, and geometry operations.

`read()` requires a positive `timeout_ms` when supplied. `headers` adds HTTP request headers. A caller-supplied `Accept` header disables Markdown negotiation fallbacks. `allowed_domains` adds a read-specific allowlist, and every redirect or fallback URL must satisfy it plus the session allowlist.

## `LaunchOptions`

`LaunchOptions` is a frozen dataclass passed to `launch()` or as `Browser.attach(..., launch=...)`.

| Field | Default | Contract |
| --- | --- | --- |
| `headless` | `True` | Run a local browser without a visible window. |
| `executable_path` | `None` | Select the executable for the chosen browser engine. |
| `engine` | `None` | Select `chrome`, `firefox`, `lightpanda`, or `obscura`. Chrome is the default. |
| `profile` | `None` | Use a browser profile directory. |
| `storage_state` | `None` | Load serialized browser storage state during launch. |
| `extensions` | `()` | Load extension paths. |
| `proxy` | `None` | Accept a URL, `ProxyConfig`, or proxy mapping. |
| `ca_cert` | `None` | Read a private proxy certificate authority from a filesystem path containing a Privacy-Enhanced Mail (PEM) bundle or Distinguished Encoding Rules (DER) certificate. |
| `use_system_ca` | `False` | Trust the operating system's certificate store for provider API calls and endpoint connections. |
| `provider` | `None` | Select a built-in provider or a configured plugin by name. |
| `capabilities` | `None` | Add W3C or vendor capabilities to a provider's WebDriver session. |
| `device` | `None` | Select a simulator or connected device by name for the `ios` provider. |
| `color_scheme` | `None` | Set `dark`, `light`, or `no-preference`. |
| `hide_scrollbars` | `None` | Control native scrollbar visibility. |
| `smooth_scrolling` | `None` | Inherit native behavior, which turns smooth scrolling off. `True` keeps the browser's scroll animation. |
| `webgpu` | `None` | Inherit native behavior. `True` enables the local [WebGPU](https://www.w3.org/TR/webgpu/) graphics and compute preset. |
| `webmcp` | `None` | Inherit native behavior. `False` disables the local Chrome WebMCP integration. |
| `no_xvfb` | `None` | Inherit native behavior. `True` disables [Xvfb](https://www.x.org/releases/current/doc/man/man1/Xvfb.1.xhtml), the virtual X display used for headed Linux launches. |
| `args` | `()` | Add browser command-line arguments. |
| `allow_file_access` | `False` | Permit `file:` URL access. |
| `ignore_https_errors` | `False` | Continue through certificate validation errors. |
| `user_agent` | `None` | Set the launch user agent. |
| `download_path` | `None` | Set the default download directory. |
| `capture` | `()` | Record the session for [saved flows](/guides/flows). `"flow"` is the supported mode. |

Pass sequences for `extensions`, `args`, and `capture`. Scalar strings raise `TypeError`. An unknown engine or capture mode raises `ValueError`. `agentbrowser.BrowserEngine` is the `Literal` type of the engine names.

A combination the selected browser cannot honor raises `ValueError` before anything starts. See [the option rules for each engine](/guides/engines#choose-an-engine).

On a local launch, `ca_cert` requires Chrome on Linux and conflicts with browser profiles. With a provider, it applies to the engine's connections on every platform. It conflicts with `ignore_https_errors` and attachment. For a local launch, the host needs `certutil` from `libnss3-tools` on Debian or Ubuntu, or `nss-tools` on RPM Linux.

WebGPU and `no_xvfb=True` apply to local launches. Providers reject those settings.

Built-in providers are `browserbase`, `browserless`, `browser-use` or `browseruse`, `kernel`, `agentcore`, `ios`, `safari`, and `ladybird`. `capabilities` requires a provider, and `device` requires `ios`. A configured browser-provider plugin can supply another name. Provider sessions require their service credentials, network access, and platform setup. Use the [upstream provider configuration](https://agent-browser.dev/configuration) for the engine version reported by `agentbrowser.__agent_browser_version__`.

When attaching, `launch` accepts `engine`, `user_agent`, `download_path`, `color_scheme`, `smooth_scrolling`, `ignore_https_errors`, `use_system_ca`, `webmcp`, and `capture`. Options that configure a local process or a provider raise `ValueError`, and so does `allowed_domains`. `engine="firefox"` requires the endpoint to be Firefox.

[Lightpanda](https://lightpanda.io/) is a headless browser engine. Install its binary before selecting it. Profiles, storage-state launch, extensions, file access, headed mode, WebGPU, private CA import, and custom Chrome arguments are Chrome-specific. The [agent-browser Lightpanda guide](https://agent-browser.dev/engines/lightpanda) records its installation and current protocol coverage.

[Obscura](https://github.com/h4ckf0r0day/obscura) is an experimental headless browser engine. Install its binary and select `LaunchOptions(engine="obscura", executable_path="/path/to/obscura")`. Its accessibility, iframe, and screenshot behavior has gaps documented in the [agent-browser Obscura guide](https://agent-browser.dev/engines/obscura). It rejects the Chrome-specific settings listed for Lightpanda and `ProxyConfig.bypass` rules. Discovery and protocol initialization each have a 10-second deadline, and failed startup closes the owned process.

## `SessionOptions`

| Field | Default | Contract |
| --- | --- | --- |
| `session_id` | `None` | Name the native session and its optional pinned tab binding. Accepts letters, digits, hyphens, and underscores. |
| `restore` | `None` | Configure keyed restore persistence. |
| `namespace` | `None` | Separate native control and saved-state paths. |
| `timeout` | `15.0` | Set the default timeout for navigation and waits, in seconds. `None` disables it. |
| `allowed_domains` | `None` | Restrict exact hosts and wildcard suffixes. `None` runs without containment. |
| `action_policy` | `None` | Load a JSON policy that names native actions or categories. |
| `confirm_actions` | `()` | Request confirmation for native actions or categories. |
| `auto_dialogs` | `True` | Enable automatic JavaScript dialog handling. |
| `pin_tab` | `None` | Leave sticky session state unchanged. `True` enables and persists strict binding. `False` disables it. |
| `dashboard` | `None` | Configure dashboard observability before startup. |

The timeout must be non-negative. Evaluation and other page reads use the engine's own limit of 30 seconds. Domain and action entries must contain text, and an action entry that names no action or category raises `ValueError`. Sequence fields reject scalar strings.

A supplied `allowed_domains` sequence must name at least one domain. An empty sequence raises `ValueError`, and so does an `AGENT_BROWSER_ALLOWED_DOMAINS` variable that is set and lists no domain.

`allowed_domains` requires a fresh browser context. It conflicts with keyed restore, storage-state replay, profiles, attachment, auto-connect, the `ios`, `safari`, and `ladybird` providers, and browser arguments that can open pages before containment. A provider plugin that connects straight to one page fails at launch with `BrowserError`.

See [Safety model](/concepts/safety#confirm-selected-actions) for the policy schema, categories, evaluation order, and confirmation replay behavior.

## `RestoreOptions`

```python
RestoreOptions(
    key,
    save=None,
    autosave_interval_ms=None,
    check_url=None,
    check_text=None,
    check_fn=None,
)
```

The key accepts letters, numbers, hyphens, and underscores. `save` accepts `auto`, `always`, or `never`. `autosave_interval_ms` accepts a non-boolean integer from 0 through 18446744073709551615.

The optional checks validate restored state through a URL pattern, page text, or JavaScript predicate.

## `ProxyConfig`

`ProxyConfig(server, bypass=None, username=None, password=None)` supplies a proxy server, optional bypass rules, and optional credentials.

## `DashboardOptions`

`DashboardOptions(port=None, cli_version=None)` configures the dashboard stream. Port 0 requests an ephemeral port. Explicit ports range from 1 through 65535. `cli_version` writes an expected dashboard CLI version into discovery metadata. Its default comes from `AGENT_BROWSER_DASHBOARD_CLI_VERSION`, then the embedded engine version.

## Browser installation

`ensure_installed(*, progress=True) -> InstallResult` selects a configured, cached, or system browser and prepares Chrome for Testing when discovery fails. `progress=True` allows native installer progress on the terminal.

`InstallResult` exposes `executable_path`, optional `version`, `source`, and `installed`. Source is `environment`, `cache`, `system`, or `download`.

## Derived session IDs

`session_id(*, scope="worktree", prefix=None, path=None) -> SessionId` derives a stable identifier from a worktree, current directory, or Git root. Converting `SessionId` to `str` returns the value accepted by `SessionOptions.session_id`.

See [Capability namespaces](/reference/namespaces) for the controller's focused APIs and [Models and errors](/reference/models) for return types.
