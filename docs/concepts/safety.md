---
title: Safety model
description: Configure domain containment, action confirmation, policy files, and explicit unsafe scope overrides.
---

# Safety model

`SessionOptions` attaches domain containment and action policy to one native session. The checks apply to typed namespaces and raw native calls.

A session keeps the allowed domains, action policy, and confirm actions it started with. A command that would change one of them fails with `BrowserError.code == "security_settings"`. The rule covers a raw `settings` object and a raw `launch`. A replayed [saved flow](/guides/flows) runs under the session's current settings, whatever its file contains. A session created without allowed domains can adopt a list through one raw `launch`.

Raw `browser.cdp` methods travel over a separate WebSocket and skip action
policy and confirmation. Use the typed or raw native action path when those
checks or controller lifecycle updates are part of the application contract.

## Restrict reachable domains

```python
from agentbrowser import Browser, SessionOptions

session = SessionOptions(
    allowed_domains=("example.com", "*.example.com", "iana.org"),
)

with Browser.launch(session=session) as browser:
    browser.page.open("https://example.com")
```

An exact entry authorizes one host. A wildcard such as `*.example.com` authorizes the root host and its subdomains.

Containment begins before page, popup, frame, worker, and [WebRTC](https://www.w3.org/TR/webrtc/) real-time communication scripts. The SDK rejects launch modes that can restore or open pages before containment starts. An allowlisted session cannot use a profile, storage-state replay, keyed restore, Chrome DevTools Protocol attachment, iOS or Safari providers, or browser arguments that open existing pages.

Python validates direct URLs and host-qualified patterns before dispatch. The native browser enforces network containment. Cookie and storage-state exports are filtered after successful native work.

## Confirm selected actions

```python
from agentbrowser import Browser, ConfirmationRequired, SessionOptions

session = SessionOptions(confirm_actions=("click",))

with Browser.launch(session=session) as browser:
    browser.page.set_content("<button>Publish</button>")
    publish = browser.page.observe().one(role="button", name="Publish")

    try:
        result = publish.click()
    except ConfirmationRequired as required:
        result = required.pending.confirm()
```

`PendingAction.confirm()` resumes the initiating operation and preserves its return type. For a ref mutation, the continuation also completes the requested wait, next snapshot, and diff. `deny()` rejects it. `map()` attaches higher-level work that runs after confirmation.

Confirmation replay loads the current policy and checks target domains again.

`SessionOptions.action_policy` accepts a JSON file with `default`, `allow`, `deny`, and `confirm` fields:

```json
{
  "default": "allow",
  "deny": ["eval", "state_load"],
  "confirm": ["click", "cookies_set"]
}
```

Each entry names a native action or a category. `SessionOptions.confirm_actions` takes the same names. Names ignore case, and an entry applies to typed methods and raw native calls alike. A name that matches no action raises `ValueError` when the session starts, so a typo cannot disable a rule.

| Category | Native actions |
| --- | --- |
| `navigate` | `navigate`, `back`, `forward`, `reload`, `tab_new`, `pushstate` |
| `click` | `click`, `dblclick`, `tap` |
| `fill` | `fill`, `type`, `keyboard_type`, `select`, `check`, `uncheck`, `setvalue`, `inserttext`, `multiselect`, `clear`, `selectall` |
| `eval` | `evaluate`, `evalhandle`, `addscript`, `addinitscript`, `removeinitscript`, `addstyle`, `expose`, `setcontent` |
| `download` | `download`, `waitfordownload` |
| `upload` | `upload` |
| `snapshot` | `snapshot`, `screenshot`, `pdf`, `diff_snapshot`, `diff_url`, `diff_screenshot` |
| `scroll` | `scroll`, `scrollintoview` |
| `wait` | `wait`, `waitforurl`, `waitforloadstate`, `waitforfunction` |
| `read` | `read` |
| `get` | `gettext`, `innertext`, `innerhtml`, `inputvalue`, `getattribute`, `url`, `title`, `count`, `isvisible`, `isenabled`, `ischecked`, `boundingbox`, `styles`, `content`, and the locator commands `getbyrole`, `getbytext`, `getbylabel`, `getbyplaceholder`, `getbyalttext`, `getbytitle`, `getbytestid`, `nth` |
| `interact` | `hover`, `focus`, `drag`, `press`, `keydown`, `keyup`, `keyboard_key`, `mousemove`, `mousedown`, `mouseup`, `mouse`, `input_mouse`, `input_keyboard`, `input_touch`, `dispatch`, `swipe`, `wheel` |
| `network` | `route`, `unroute`, `requests`, `request_detail`, `responsebody`, `har_start`, `har_stop`, `offline`, `headers`, `credentials` |
| `state` | `state_*`, `cookies_*`, and `storage_*` actions |

Every other action, such as `launch`, `tab_switch`, `auth_login`, or `flow_run`, matches its exact name only. An allow list that denies by default must name `launch` and each uncategorized action the application uses.

Deny rules run first, then confirmation rules. A nonempty allow list denies unmatched actions unless `default` is `allow`. A missing allow list uses `default`, with `allow` as the fallback behavior.

`click`, `fill`, `download`, `upload`, `snapshot`, `scroll`, `wait`, `read`, and `navigate` are both an action and a category. An entry with one of these names covers the whole category, so `click` also covers `dblclick` and `tap`.

Some commands are checked under more than one name. A rule for any of them applies, and an allow list must cover all of them:

| Call | Also checked as |
| --- | --- |
| A semantic query, such as `page.find.role("button").click()` | The action on the match: `click`, `fill`, `check`, `hover`, or `gettext` |
| `Frame.title()`, `Frame.url()`, `Frame.content()`, `frames.get(selector=...)`, `scroll.by()`, `geometry()`, and `ready()` | Only as `evaluate`, because they read the document with a script |
| `page.wait_for_function()`, and raw `waitforfunction`, `addscript`, or `setcontent` | `evaluate` |
| `a11y` with a URL, `vitals`, `diff_url`, `state_load`, `tab_new` with a URL, a recording with a URL, and `auth_login` that opens the sign-in page | `navigate` |
| Raw `keyboard` | `keyboard_type` when it types text, `keyboard_key` when it sends a key event. A `keyboard` entry covers both. |
| `browser.flows.start()`, or a launch with `capture=["flow"]` | `har_start` |
| `flow_run` | `flow_write:<id>` for each write the run sends |

`ConfirmationRequired.policy_action` reports the action name that paused the operation, including when a category entry matched. A command that needs approval under two names raises `ConfirmationRequired` again from `confirm()`.

The installed engine's native dispatcher defines the JSON action vocabulary. Print `agentbrowser.__agent_browser_commit__` and inspect `cli/src/native/policy.rs` for the categories and `cli/src/native/command_spec.rs` for the actions at that exact upstream revision. The [raw native protocol guide](/guides/native-protocol#find-the-action-vocabulary) builds the source URL.

The policy file must remain readable and valid JSON. The engine rereads it before each action. While the file is unreadable or invalid, every action except `close` fails with `action policy failed to load`. Confirmation rereads it before replay and fails when the action is now denied.

## Explicit unscoped operations

Each flag widens one operation. Pass it at the call that needs the wider scope:

| Flag | Operation |
| --- | --- |
| `unsafe_export_all=True` | Export cookies or storage state beyond the session allowlist |
| `unsafe_clear_all=True` | Clear cookies without a domain scope |
| `unsafe_import_all=True` | Request an unscoped state import when session containment permits loading |

## Treat captured artifacts as sensitive

Screenshots, PDFs, downloads, saved state, and HTTP Archive files can contain page data, credentials, authorization headers, cookies, and response bodies. Store them according to the account and origin they came from.

Continue with [Tabs and state](/guides/tabs-and-state) or [Network and diagnostics](/guides/network-and-diagnostics).
