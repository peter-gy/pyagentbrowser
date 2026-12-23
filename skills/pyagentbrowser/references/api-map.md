# API map

Start with `Browser` or `AsyncBrowser`. Both controllers expose the same domain
model. The async surface adds `await` to operations that cross the native
session boundary.

| Task | Python surface | Result |
| --- | --- | --- |
| Launch Firefox | `Browser.launch(LaunchOptions(engine="firefox"))` | A controller with the same page methods |
| Attach to a running browser | `Browser.attach(port_or_url)` | A controller that detaches on close |
| Open a page | `browser.page.open(url)` | `None` after navigation completes |
| Read the current location | `page.url()` and `page.title()` | URL and page title strings |
| Bind one exact tab | `browser.tabs.get(id=...)` | `Page` with stable target identity |
| Inspect accessible state | `page.observe(spec)` | Document-scoped refs and text |
| Inspect descendant frames | `page.frames.tree()` | `Frame` handles with identities and parent links |
| Bind one child frame | `page.frames.get(selector=...)` | `Frame` with scoped operations |
| Act with evidence | `snapshot.one(...).click()` | `ActionResult` with before, after, and diff |
| Act and collect failed requests | `snapshot.one(...).click(observe=True)` | `ActionResult.observation` with requests and page errors |
| Act through a live locator | `page.find.role(...).click()` | The same scoped live query |
| Read a page | `page.read(url)` | `ReadResult` with content and source metadata |
| Wait for state | `browser.page.wait_for_*()` | `None` after the condition passes |
| Measure scrolling | `page.scroll.by(...)` | `ScrollResult` with before and after offsets |
| Measure layout | `page.geometry(selector=None)` | Bounds, client size, scroll size, and overflow flags |
| Capture an image | `page.capture.screenshot()` | `Screenshot` with artifact and document scope |
| Prepare host image content | `screenshot.content()` | Image bytes, MIME type, and source path |
| Work with tabs | `browser.tabs` | Typed tab records and switch results |
| Inspect traffic | `browser.network` | Routes, requests, details, or an HTTP archive |
| Inspect failures | `browser.diagnostics` | Console, page error, vital, and audit records |
| Inspect the native session | `browser.session.status()` | Typed identity and lifecycle state |
| Call page tools | `browser.webmcp` | Typed WebMCP tools and invocations |
| Tell apart same-named controls | `snapshot.one(..., hint="Invoice 42")` | The ref whose hint contains the text |
| Record a repeatable task | `browser.flows.start()`, the task, then `browser.flows.save(name, params=...)` | `SavedFlow` with params, requests, and writes |
| Run a saved flow | `browser.flows.run(name, params=...)` | `FlowRun` with the JSON answer and the tier that produced it |
| Use a CDP session | `browser.cdp` | Direct protocol targets and execution contexts |
| Call any native action | `browser.native.execute()` | Complete native response envelope |
| Read native action data | `browser.native.data()` | Native response data mapping |

Use `SnapshotSpec` to scope and compact accessible state. Use `Wait` on ref
actions when an expected page transition should finish before the returned
snapshot. The default snapshot emphasizes interactive elements, so inspect
`result.after.origin` and use `SnapshotSpec(interactive=False)` when the result
must include surrounding page content. Use `SessionOptions` for session identity, restore policy, domain
allowlists, confirmation policy, timeouts, pinned tabs, and dashboard streaming.

Use the application URL or browser connection supplied by the user or calling
host. Read screenshot bytes with `shot.content()` and pass them to that host's
image channel.

The installed package records the exact native engine identity:

```python
import agentbrowser

print(agentbrowser.__version__)
print(agentbrowser.__agent_browser_version__)
print(agentbrowser.__agent_browser_commit__)
```

Use <https://peter-gy.github.io/pyagentbrowser/llms.txt> for the complete
versioned documentation map.
