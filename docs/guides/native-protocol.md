---
title: Call the raw native protocol
description: Use the complete agent-browser JSON action surface while retaining Python lifecycle, safety, and confirmation handling.
---

# Call the raw native protocol

`browser.native` exposes every JSON action in the pinned `agent-browser` engine. Use it when the installed engine supports a capability that has no typed Python namespace yet.

```python
from agentbrowser import Browser

with Browser.launch() as browser:
    response = browser.native.execute("stream_status")
    print(response.success)
```

## Choose raw envelope or checked data

`native.execute()` preserves the complete `BrowserResponse` envelope, including unsuccessful and confirmation-required results.

`native.data()` raises `BrowserError` or `ConfirmationRequired` for those envelopes and returns checked response data. The default `expect="object"` requires a mapping. Pass `expect="any"` for scalar, array, or null data.

```python
with Browser.launch() as browser:
    data = browser.native.data("stream_status")
    print(data)
```

Both paths retain local-browser preparation, domain checks, policy and confirmation context, lifecycle updates, and direct CDP invalidation.

For an explicit HTTPS `read`, the `tls` object selects the [TLS](https://www.rfc-editor.org/rfc/rfc8446) certificate trust used to verify the server. `useSystemCa=True` selects the operating system trust store, and `caCert` adds a private certificate authority file. These fields configure the HTTP reader on every platform. Browser trust remains configured by `LaunchOptions.ca_cert`.

```python
with Browser() as browser:
    document = browser.native.data(
        "read",
        url="https://example.com",
        tls={"useSystemCa": True},
    )
    print(document["url"])
```

An explicit `caCert` path must contain a valid certificate. Certificate and hostname verification remain enabled.

Pass `_timeoutMs` as a positive integer to bound one native dispatch. The async
worker includes queue time in this budget. Expiry before dispatch raises
`TimeoutError`. An interrupted native command reports `code="execution_timeout"`.
Inspect page state before retrying an interrupted mutation.

## Change a session setting with a command

Every native command accepts a `settings` object keyed by the engine's setting names. A live setting such as `default-timeout` applies in place, and the response reports each change under `lifecycle.settings`:

```python
with Browser.launch() as browser:
    data = browser.native.data("url", settings={"default-timeout": 9000})
    print(data["lifecycle"]["settings"]["changes"])
    # [{'option': 'default-timeout', 'requested': 9000, 'running': 15000,
    #   'effect': 'live', 'applied': True}]
```

A launch setting such as `profile` or `args` closes the running browser and launches another one before the action runs. Refs and frame handles from the closed browser are expired. An unknown setting name fails the command. `capture` applies to a running Chrome in place. Use [`browser.flows.start()`](/guides/flows) for it.

A session keeps the `allowed-domains`, `action-policy`, and `confirm-actions` it started with. A command that would change one of them fails with `BrowserError.code == "security_settings"`. Set them through `SessionOptions`. The keyed restore settings and the pinned tab also travel as settings (`restore-key`, `restore-save`, `pin-tab`). The engine ignores top-level `restoreKey` and `pinTab` fields.

## Find the action vocabulary

The engine's native dispatcher defines JSON action names and fields. Print the installed commit and inspect that exact source revision:

```python
import agentbrowser

commit = agentbrowser.__agent_browser_commit__
print(
    "https://github.com/vercel-labs/agent-browser/blob/"
    f"{commit}/cli/src/native/actions.rs"
)
```

`cli/src/native/command_spec.rs` at the same revision lists every action with the browser protocols that support it.

The [CLI command reference](https://agent-browser.dev/commands) explains the corresponding user workflows, but CLI spellings such as `tab` can map to JSON actions such as `tab_switch`.

Pass JSON command fields as keyword arguments or through a mapping:

```python
with Browser.launch() as browser:
    browser.tabs.open("https://example.com", label="report")
    tab = browser.native.data("tab_switch", **{"tabId": "report"})
    print(tab)
```

Native action names and response shapes follow the embedded engine version. Promote repeated application code to a typed wrapper only when the application can own its validation and result shape.
