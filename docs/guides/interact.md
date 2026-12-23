---
title: Interact with pages
description: Choose snapshot-scoped refs or live queries, wait for page state, and use input, scripts, frames, and emulation.
---

# Interact with pages

pyagentbrowser exposes two element models. Snapshot-scoped refs produce transition evidence. Live queries resolve against the current document for direct control.

Focused snippets that start from `browser` are partial. Place them inside an active `Browser` context such as the complete examples in the first two sections.

## Act through an observed ref

```python
from agentbrowser import Browser, Wait

with Browser.launch() as browser:
    browser.page.set_content("""
        <label>Email <input id="email"></label>
        <button onclick="document.body.dataset.saved = 'yes'">Save</button>
    """)

    snapshot = browser.page.observe()
    snapshot.one(role="textbox", name="Email").fill("ada@example.com")
    result = snapshot.refresh().one(role="button", name="Save").click(
        wait=Wait.all(
            Wait.loaded("none"),
            Wait.text("Save"),
        )
    )

    print(result.diff.changed)
```

Ref mutations include `click`, `dblclick`, `fill`, `type`, `select`, `check`, `uncheck`, `upload`, `hover`, `tap`, `focus`, `clear`, and `scroll_into_view`. Ref reads include text, inner text, input value, attributes, and visible, enabled, or checked state.

Use `Wait.text`, `Wait.url`, or `Wait.loaded` for one condition. `Wait.all` applies several conditions in order after the mutation.

::: tip Snapshot lifetime
Refresh the snapshot before selecting a second ref when the first action can replace the document or its accessibility nodes.
:::

## Act through a live query

```python
with Browser.launch() as browser:
    browser.page.set_content("""
        <label>Email <input id="email"></label>
        <button type="button">Continue</button>
    """)

    browser.page.find.label("Email").fill("ada@example.com")
    browser.page.find.role("button", name="Continue").hover().click()
    print(browser.page.find.role("button", name="Continue").text())
```

Query factories cover CSS selectors, XPath expressions, accessible roles, visible text, labels, placeholders, alternative text, title attributes, and test IDs. Query mutations return the query for chaining.

## Click with another button or held keys

```python
with Browser.launch() as browser:
    browser.page.set_content("""
        <button oncontextmenu="document.title = 'Menu'">Report</button>
        <script>
          document.querySelector("button").ondblclick = event => {
            document.title = event.shiftKey ? "Shift" : "Plain";
          };
        </script>
    """)
    report = browser.page.find.role("button", name="Report")

    report.click(button="right")
    print(browser.page.title())  # Menu

    report.dblclick(modifiers=("Shift",))
    print(browser.page.title())  # Shift
```

Queries and refs accept the same `button` and `modifiers` options. Buttons are `left`, `right`, `middle`, `back`, and `forward`. Modifiers are `Alt`, `Control`, `Meta`, and `Shift`. `dblclick()` sends two full clicks, so the page receives `click`, `click`, and `dblclick`. `Ref.click()` also accepts `click_count`, where `3` selects a paragraph, and `new_tab=True`, which opens a link's URL in a new tab.

## Fill forms and handle refusals

`Ref.select()` works on a `<select>` element and on an ARIA combobox or listbox. Each value matches an option value or a visible label. Pass `by="value"` or `by="label"` when one string matches both.

```python
from agentbrowser import Browser, FormRefusedError

with Browser.launch() as browser:
    browser.page.set_content("""
        <label>Plan <select><option value="f">Free<option value="p">Pro</select></label>
    """)
    plan = browser.page.observe().one(role="combobox", name="Plan")

    plan.select("Pro", by="label")
    print(plan.input_value())  # p

    try:
        plan.select("Gold")
    except FormRefusedError as error:
        print(error.reason)  # option_not_found
        print([option.label for option in error.options])  # ['Free', 'Pro']
```

`fill`, `type`, `select`, `check`, and `uncheck` inspect the control first. When they raise `FormRefusedError`, the control keeps its value. `reason` is one of:

| Reason | Cause |
| --- | --- |
| `not_editable` | The element takes no text, or `select` targets something other than a select, combobox, or listbox. |
| `read_only`, `disabled` | The control or the matched option rejects changes. |
| `not_checkable` | The element is not a checkbox or radio, or the action would uncheck a radio. |
| `option_not_found` | No option matched. `error.options` lists the available values and labels, which are page content. |
| `ambiguous` | A string matched options with different values. Pass `by`. |
| `not_multiple` | Several values were passed to a single-choice `<select>`. |
| `malformed_value` | A date, time, color, or range input rejected the value. |

An accepted value that the page then rewrites or truncates emits an `EngineWarning`.

## Upload files

```python
browser.page.upload("input[type=file]", "report.csv", "notes.txt")
```

Relative paths resolve against the Python process working directory. Use `Ref.upload()` when a snapshot shows the file input. A missing file raises `BrowserError` with `code="file_not_found"`, and another kind of element raises `code="not_file_input"`. A browser on another machine reads the path on its own host, so a file missing locally emits an `EngineWarning` there.

## Wait on observable state

The `browser.page` namespace waits for text, a URL pattern, selector state, a JavaScript predicate, a load state, or a minimum amount of body text.

```python
browser.page.set_content('<div data-ready="true">Ready</div>')
browser.page.wait_for_selector("[data-ready]", state="visible")
browser.page.wait_for_function("document.querySelector('[data-ready]') !== null")
browser.page.wait_for_load_state("domcontentloaded")
```

Selector states are `attached`, `detached`, `hidden`, and `visible`. Load states are `load`, `domcontentloaded`, `networkidle`, and `none`. Operation timeouts use milliseconds.

## Use keyboard, mouse, and clipboard input

```python
browser.keyboard.press("Control+A")
browser.keyboard.type("replacement text")
browser.mouse.move(200, 160)
browser.mouse.wheel(600)
browser.clipboard.write("copied by pyagentbrowser")
browser.clipboard.paste()
```

Hold a modifier across several operations with `down()` and `up()`:

```python
browser.keyboard.down("Shift")
browser.keyboard.press("ArrowRight")
browser.keyboard.press("ArrowRight")
browser.keyboard.up("Shift")
```

A held modifier applies to later `browser.keyboard` and `browser.mouse` input. Pass `modifiers` to an element click. `keyboard.dispatch()` and `mouse.dispatch()` send one event with exactly the fields you pass.

## Inject scripts and styles

`scripts.add_init()` registers JavaScript before scripts on future documents run. It returns an identifier accepted by `remove_init()`.

```python
identifier = browser.scripts.add_init("window.__agentReady = true")
browser.page.open("https://example.com")
print(browser.page.evaluate("window.__agentReady"))
browser.scripts.remove_init(identifier)
```

`scripts.add()` injects JavaScript into the current document. `scripts.add_style()` injects CSS. Each accepts inline content or a URL according to its signature.

## Work in a child frame

```python
browser.page.set_content("""
    <iframe name="checkout" srcdoc="<button>Pay</button>"></iframe>
""")
checkout = browser.page.frames.get(selector="iframe[name='checkout']")
checkout.find.role("button", name="Pay").click()
print(checkout.evaluate("document.title"))
```

The `Frame` carries its browser frame identity through queries, evaluation,
waits, snapshots, and ref actions. `frame.frames` resolves nested child frames.
`frames.tree()` returns descendants with their IDs, names, URLs, and parent
IDs. Pass exactly one `id`, `selector`, `name`, or `url` to `frames.get()`.
ID, name, and URL search those descendants. A selector resolves an iframe
element in the document that owns `frames`.
An iframe exposed in a snapshot can also resolve its child through
`ref.content_frame()`.
Zero matches raise `FrameLookupError` with reason `not_found`, and multiple
matches raise it with reason `ambiguous`. Inspect `error.candidates` to refine
the lookup.

Frame evaluation shares the document's default JavaScript global scope and
awaits promises. Frame load waits accept `load`, `domcontentloaded`, and `none`.
Use the owning page for navigation, document replacement, and network-idle
waits.

## Measure scrolling

```python
movement = checkout.scroll.by(y=600)
print(movement.before.y, movement.after.y, movement.moved)
```

`scroll.by()` operates in the page or frame document that owns it. Its
`ScrollResult` identifies the document scope and reports the selected
container's offsets before and after the mutation.
Pass `selector="#results"` to measure a scrollable element inside the document.
The scroll jumps to its target on pages that set `scroll-behavior: smooth`, so
`after` is the final position.

Clicks, key presses, and wheel input wait for the scrolling they start. When a
page is still moving after three seconds, the action succeeds and emits an
`EngineWarning`. Capture a new snapshot before relying on positions.

## Emulate the browser environment

```python
browser.emulation.viewport(390, 844, device_scale_factor=3, mobile=True)
browser.emulation.media(color_scheme="dark", reduced_motion="reduce")
browser.emulation.timezone("Europe/Zurich")
browser.emulation.locale("de-CH")
```

The emulation namespace also controls named devices, HTTP headers, offline mode, user agent, geolocation, and permissions. Dialogs are available through `browser.dialogs.status()`, `accept()`, and `dismiss()`.

Read [Snapshots and action evidence](/concepts/evidence) for transition semantics, [Models and errors](/reference/models#snapshot) for exact ref and wait signatures, and [Capability namespaces](/reference/namespaces) for browser namespace methods.
