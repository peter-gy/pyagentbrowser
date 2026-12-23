---
title: Snapshots and action evidence
description: Learn how accessibility snapshots, scoped refs, waits, diffs, and live queries represent page interaction.
---

# Snapshots and action evidence

`Page.observe()` and `Frame.observe()` return an immutable `Snapshot` of their document's [accessibility tree](https://developer.mozilla.org/en-US/docs/Glossary/Accessibility_tree). The tree represents semantic roles, accessible names, states, and relationships used by assistive technology. Interactive nodes carry ref IDs such as `e1`. Each `Ref` is scoped to the snapshot that produced it.

```python
from agentbrowser import Browser, SnapshotSpec

spec = SnapshotSpec(compact=True, urls=True)

with Browser.launch() as browser:
    browser.page.open("https://example.com")
    snapshot = browser.page.observe(spec)

    print(snapshot.text)
    print(snapshot.refs)
```

`SnapshotSpec` controls an optional selector, interactive-node filtering, compact output, maximum depth, and URL inclusion. A selector covers every matching element. Refreshes and ref actions reuse the same specification. Frame snapshots cover the selected frame document and require `selector=None`.

While a modal dialog is open, a snapshot without a selector covers the topmost dialog. The page behind it returns to the snapshot after the dialog closes. Pass a selector to inspect content behind the dialog.

Repeated snapshots preserve a ref ID while the same DOM element remains in the
same document. Replacing the element, navigating its page or frame, or closing
its browser scope makes the retained `Ref` stale.

Chrome keeps the refs of a tab while another tab is active, so handles of
several tabs can each hold refs. On Firefox, using another tab expires them.
Observe the page again after returning to it.

Focused snippets that start from `snapshot` or `link` are partial. Run them inside an active `Browser` context such as the preceding example.

## Select refs from observed content

Use `one()` when one match is part of the workflow contract:

```python
link = snapshot.one(role="link", name="Learn more")
```

`one()` raises `LookupError` for zero or several matches. Use `all()` when the page can contain several matching elements. `ref("e1")` and `ref("@e1")` select an exact ref ID.

### Tell apart controls that share a name

A table with one `Delete` button per row gives every button the same role and name. The engine prints a hint beside each control whose accessible name is empty or shared with another ref in the snapshot:

```text
- button "Delete" [ref=e4] hint="icon:lucide-trash; in:Invoice 41"
- button "Delete" [ref=e7] hint="icon:lucide-trash; in:Invoice 42"
```

`Ref.hint` holds that text, and `hint=` selects by a substring of it:

```python
delete = snapshot.one(role="button", name="Delete", hint="Invoice 42")
print(delete.hint)  # icon:lucide-trash; in:Invoice 42
```

A hint lists the control's icon, image file, `data-testid`, `name` or `id`, and the text of its nearest table row or list item. `Ref.hint` is `None` for a control whose role and name are unique in the snapshot. The `LookupError` for several matches prints each candidate's hint.

## A ref mutation captures a transition

```python
from agentbrowser import Wait

result = link.click(wait=Wait.url("*://www.iana.org/*"))

print(result.before.origin)
print(result.after.origin)
print(result.diff.text)
```

The operation runs in this order:

1. **Mutate.** Run the native action against the ref selector.
2. **Wait.** Apply the requested text, URL, load, or combined conditions.
3. **Observe.** Capture the next snapshot with the source specification.
4. **Diff.** Compare each snapshot origin and accessibility text, then return `ActionResult`.

If the mutation succeeds and a later stage fails, `ActionTransitionError` reports `stage`, `before`, optional `after`, `cause`, and `observation`. Treat the page mutation as completed when handling this error.

### Report what an action started

Every ref mutation except `focus()` accepts `observe=True`. The engine then waits for the fetch, XHR, script, and document requests the action started and reports them in `ActionResult.observation`:

```python
from agentbrowser import Browser

with Browser.launch() as browser:
    browser.page.open("https://example.com")
    browser.page.evaluate("""
        document.body.innerHTML = "<button>Save</button>";
        document.querySelector("button").onclick = () => fetch("/missing.json");
    """)
    save = browser.page.observe().one(role="button", name="Save")

    result = save.click(observe=True)
    print(result.observation.network.settled)
    print(result.observation.network.failed)
```

The wait ends after 100 milliseconds without new activity, or after 1.5 seconds. `network.settled` is false when requests were still open or the report is incomplete, and `network.pending` lists the first five open ones. `network.failed` lists the first five HTTP responses of 400 or above and transport failures. `page_errors` holds up to three uncaught exceptions. Request URLs leave out the scheme and the query string, and a request to the page's own origin is a path such as `/missing.json`. Use [`browser.network.requests()`](/guides/network-and-diagnostics) for complete URLs.

The observation runs before `wait`, and the after snapshot follows both. `ActionResult.observation` is `None` without `observe=True`, and after the action itself paused for confirmation. `Observation.network` is `None` when the [action policy](/concepts/safety) denies request data or the browser is not driven over the Chrome DevTools Protocol. `Observation.skipped` names the reason when an open dialog or the policy prevented the engine's own snapshot.

## Refresh an expired ref

Page replacement can expire native element identity. A stale action raises `StaleRefError`.

```python
from agentbrowser import StaleRefError

try:
    result = link.click()
except StaleRefError as error:
    result = error.refresh().click()
```

`refresh()` captures a new snapshot and resolves the accessible role and name again. When several refs share that role and name, it selects the one that carries the stale ref's hint. Pass new criteria when the page changed the element's accessible identity.

### Return to an earlier page

`page.back()` and `page.forward()` return a `HistoryResult`. Its `refs_valid` field is true when Chrome restored the document from its [Back/Forward Cache](https://developer.mozilla.org/en-US/docs/Glossary/bfcache) or the step stayed in the same document. Refs from the earlier snapshot of that document then work again:

```python
listing = browser.page.observe()
browser.page.open("https://example.com/item")

if not browser.page.back().refs_valid:
    listing = listing.refresh()
```

## Use a live query for direct control

```python
from agentbrowser import Browser

with Browser.launch() as browser:
    browser.page.set_content("""
        <label>Email <input id="email"></label>
        <button type="button">Continue</button>
    """)
    browser.page.find.label("Email").fill("ada@example.com")
    browser.page.find.role("button", name="Continue").click()
```

A `Query` resolves against the live document when each operation runs. Query mutations return the query for chaining. Query reads return a direct value.

| Contract | Snapshot-scoped `Ref` | Live `Query` |
| --- | --- | --- |
| Resolution time | Snapshot capture | Each operation |
| Mutation result | `ActionResult` | Query for chaining |
| Before-and-after evidence | Captured automatically | Capture separately |
| Stale identity | Refresh against a new snapshot | Locator resolves again |

Use [Interact with pages](/guides/interact) for complete ref and query workflows.
