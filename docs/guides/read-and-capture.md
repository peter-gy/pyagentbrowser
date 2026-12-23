---
title: Read and capture browser content
description: Read rendered or remote documents and write screenshots, PDFs, downloads, and snapshot diffs.
---

# Read and capture browser content

`browser.page.read()` returns agent-readable content from an explicit URL or from the
rendered active tab. `page.capture` writes document artifacts.
`browser.downloads` waits for files produced by the page.

Focused snippets that start from `browser` are partial. Place them inside an active `Browser` context such as the screenshot example.

## Read a document

```python
from agentbrowser import Browser, ReadMode

with Browser() as browser:
    document = browser.page.read(
        "https://example.com",
        mode=ReadMode.markdown(),
    )

    print(document.final_url)
    print(document.content)
```

An explicit URL can use the engine's HTTP reader before a lazy browser starts. Omit the URL to read the rendered active tab.

`ReadMode` selects the response contract:

| Mode | Result |
| --- | --- |
| `markdown(*, require=False)` | Prefer Markdown. Fall back through a `.md` path, plain text, a matching `llms.txt` link, HTML-to-text conversion, or the raw response body. |
| `html()` | Unprocessed response body, regardless of its media type |
| `outline_only()` | Compact heading outline |
| `llms_index(*, require_markdown=False)` | First `llms.txt` found from the target directory toward the site root |
| `llms_full(*, require_markdown=False)` | First `llms-full.txt` found from the target directory toward the site root |

`ReadResult` records the requested URL, final URL, status, content type, source, truncation state, content, and raw native data.

`llms.txt` is a site-provided Markdown index for language models. The [llms.txt proposal](https://llmstxt.org/) defines its intended shape. `require=True` accepts an exact `text/markdown` response and raises `BrowserError` for another content type. A caller-supplied `Accept` header disables Markdown negotiation fallbacks.

## Capture a screenshot

```python
from agentbrowser import Browser

with Browser.launch() as browser:
    browser.page.open("https://example.com")
    screenshot = browser.page.capture.screenshot(
        "artifacts/example.png",
        full_page=True,
        annotate=True,
    )

print(screenshot.path)
print(screenshot.annotations)
```

Screenshot capture creates the artifact directory. `page.capture` targets the
page and `frame.capture` targets the rendered frame rectangle. The path suffix
selects PNG or JPEG. Set `format` to `png` or `jpeg` for a path without an image
suffix. A format that conflicts with the suffix raises `ValueError`. JPEG quality
ranges from 0 through 100. `wait_ms` adds a
bounded delay before capture and defaults to 100 milliseconds.
`frame.capture.screenshot()` clips the visible rectangle through enclosing
frames and overflow containers. Pass `selector` to capture one element in the
frame. Use the owning page for full-page or PDF capture. Rotated, skewed, reflected, and three-dimensional
frame transforms raise `BrowserError`.

`Screenshot.content()` returns image bytes, MIME type, and the source path.
Pass those values to the calling application's image channel. See
[Code-mode integration](/guides/code-mode) for a tool-result example.

Use conditional capture when repeated observations should write an image only
after the rendered pixels change:

```python
with Browser.launch() as browser:
    browser.page.open("https://example.com")
    observation = browser.page.capture.screenshot_if_changed(
        "artifacts/example.png",
        threshold=0.01,
    )
    if observation.screenshot is not None:
        print(observation.path, observation.pixel_change_ratio)
```

The first call for a document and capture mode establishes a baseline and
writes an image. Later calls increment `revision`. An unchanged revision sets
`changed=False`, `path=None`, and `screenshot=None`.

## Record the active page

The native recorder captures the active tab at 30 frames per second by default.
Install [FFmpeg](https://ffmpeg.org/download.html), the video encoder, and make
`ffmpeg` available on `PATH` before starting a recording.
The FFmpeg build needs `libvpx` for WebM or `libx264` for MP4 output.

```python
from agentbrowser import Browser

with Browser.launch() as browser:
    browser.page.set_content('<button id="start">Start</button>')
    browser.native.data("recording_start", path="take.webm", fps=30)
    browser.page.evaluate("""
      document.getElementById('start').animate(
        [{transform: 'translateX(0)'}, {transform: 'translateX(200px)'}],
        {duration: 1000, fill: 'forwards'}
      ).finished.then(() => { document.body.dataset.done = 'true' })
    """)
    browser.page.wait_for_function("document.body.dataset.done === 'true'")
    recording = browser.native.data("recording_stop")
    print(recording["path"], recording["fps"])
```

`recording_start` and `recording_restart` accept integer `fps` values from 1
through 60. Use a `.webm` or `.mp4` output path. `recording_restart` stops the
current take and starts another at the requested path. Invalid frame rates or
extensionless paths are rejected before replacing an active take.

Pass `cursor=True` to render the pointer and click ripple. Pass
`contactSheet=True` to write a timestamped summary image of visual changes.
`contactSheetThreshold` controls the changed-pixel ratio used for the summary.

Pass `url="https://example.com"` to either action to navigate the active tab
before recording. These URL calls invalidate direct CDP frame and
execution-context handles. Omit `url` to capture the current page and its live
state. Open a tab with `browser.tabs.new()` first when the recording needs a
separate page.

## Write a PDF

```python
path = browser.page.capture.pdf(
    "report.pdf",
    print_background=True,
    prefer_css_page_size=True,
)
```

PDF capture uses the active tab and returns the written `Path`.

## Compare the current page with a baseline

```python
baseline = browser.page.observe()
# Perform work that can change the page.
diff = baseline.diff()
print(diff.changed, diff.additions, diff.removals)
```

`Snapshot.diff()` captures the current page with the baseline's `SnapshotSpec` and compares origin plus accessibility text. 
Compare with a file from an earlier run through `browser.diff`:

```python
from pathlib import Path

Path("baseline.txt").write_text(browser.page.observe().text)
shot = browser.page.capture.screenshot("baseline.png")

# Perform work that can change the page.
tree = browser.diff.snapshot("baseline.txt")
pixels = browser.diff.screenshot(shot.path, output="changes.png")
print(tree.changed, pixels.mismatch_percentage)
```

`diff.snapshot(path, spec=...)` captures with `SnapshotSpec()` by default. Pass the spec the baseline was captured with. Without a path, the engine compares with the tab's most recent snapshot and repeats its options. `BrowserError.code` is `no_baseline` when the tab has no earlier snapshot, `baseline_mismatch` when `spec` names an option that snapshot did not use or it came from another frame, and `file_not_found` for a missing file.

`diff.screenshot()` compares pixels with a PNG or JPEG file. `threshold` sets the color distance a pixel may differ by. `output` receives an image that marks the different pixels. `ScreenshotDiff.path` is `None` when the images match or have different dimensions.

`diff.url()` opens two URLs in the active tab, compares their accessibility trees, and leaves the tab on the second URL:

```python
pages = browser.diff.url("https://example.com", "https://example.org", screenshot=True)
print(pages.snapshot.changed, pages.screenshot.matched)
```

## Wait for a download

```python
browser.page.set_content(
    '<a download="report.csv" href="data:text/csv,name%0AAda">Download</a>'
)
path = browser.downloads.download("a[download]", "report.csv")
print(path)
```

Use `downloads.wait(path=None, *, timeout_ms=None)` when another action starts the download. `LaunchOptions.download_path` sets the browser's default download directory.

Screenshots, PDFs, downloads, and read results can contain account data. Store them according to the origin, account, and retention rules described in the [safety model](/concepts/safety#treat-captured-artifacts-as-sensitive).
