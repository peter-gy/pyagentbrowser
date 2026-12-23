//! The frames of the active tab, and where one of them is painted.

use std::collections::{HashMap, HashSet};

use serde_json::{json, Value};

use crate::native::{actions::DaemonState, cdp::client::CdpClient, command_spec::Protocol};

/// One frame and the CDP session that hosts its document.
struct Frame {
    id: String,
    parent: Option<String>,
    name: String,
    url: String,
    session: String,
}

/// Collects `tree` depth first. An out-of-process frame appears twice, in the
/// tree of its parent's process and as the root of its own, and the second one
/// has its current URL and hosting session.
fn collect(
    tree: &Value,
    parent: Option<&str>,
    session: &str,
    iframe_sessions: &HashMap<String, String>,
    frames: &mut Vec<Frame>,
) {
    let field = |name: &str| tree["frame"][name].as_str().unwrap_or_default().to_owned();
    let id = field("id");
    if id.is_empty() {
        return;
    }
    let url = field("url") + &field("urlFragment");
    let parent = parent
        .map(str::to_owned)
        .or_else(|| tree["frame"]["parentId"].as_str().map(str::to_owned));
    let session = iframe_sessions.get(&id).map_or(session, String::as_str);
    match frames.iter_mut().find(|frame| frame.id == id) {
        Some(known) => {
            known.parent = known.parent.take().or(parent);
            if !url.is_empty() {
                known.url = url;
            }
            if !field("name").is_empty() {
                known.name = field("name");
            }
        }
        None => frames.push(Frame {
            id: id.clone(),
            parent,
            name: field("name"),
            url,
            session: session.to_owned(),
        }),
    }
    for child in tree["childFrames"].as_array().into_iter().flatten() {
        collect(child, Some(&id), session, iframe_sessions, frames);
    }
}

/// Every frame of the page on `top_session`, with the main frame first.
async fn page_frames(
    client: &CdpClient,
    top_session: &str,
    iframe_sessions: &HashMap<String, String>,
) -> Result<Vec<Frame>, String> {
    let top = client
        .send_command_no_params("Page.getFrameTree", Some(top_session))
        .await?;
    let mut frames = Vec::new();
    collect(
        &top["frameTree"],
        None,
        top_session,
        iframe_sessions,
        &mut frames,
    );
    let mut sessions: Vec<&String> = iframe_sessions.values().collect();
    sessions.sort_unstable();
    sessions.dedup();
    for session in sessions {
        // A session can detach while its page is navigating.
        if let Ok(tree) = client
            .send_command_no_params("Page.getFrameTree", Some(session))
            .await
        {
            collect(
                &tree["frameTree"],
                None,
                session,
                iframe_sessions,
                &mut frames,
            );
        }
    }
    Ok(frames)
}

/// Lists the frames below `parent` in tree order. Sessions kept for background
/// tabs contribute frames that never reach it.
fn list_below(frames: &[Frame], parent: &str, seen: &mut HashSet<String>, listed: &mut Vec<Value>) {
    for frame in frames {
        if frame.parent.as_deref() != Some(parent) || !seen.insert(frame.id.clone()) {
            continue;
        }
        listed.push(json!({
            "frameId": frame.id,
            "parentFrameId": parent,
            "name": frame.name,
            "url": frame.url,
        }));
        list_below(frames, &frame.id, seen, listed);
    }
}

fn below(frames: &[Frame], root: &str) -> Vec<Value> {
    let mut listed = Vec::new();
    list_below(
        frames,
        root,
        &mut HashSet::from([root.to_owned()]),
        &mut listed,
    );
    listed
}

/// The URL of the document `frame` shows.
pub(crate) async fn url(
    client: &CdpClient,
    top_session: &str,
    iframe_sessions: &HashMap<String, String>,
    frame: &str,
) -> Result<String, String> {
    page_frames(client, top_session, iframe_sessions)
        .await?
        .into_iter()
        .find(|known| known.id == frame)
        .map(|known| known.url)
        .ok_or_else(|| detached(frame))
}

pub(crate) fn is_listing(action: &str, cmd: &Value) -> bool {
    action == "frame" && cmd.get("list").and_then(Value::as_bool) == Some(true)
}

/// Lists the frames below the selected page or frame.
pub(crate) async fn list(state: &mut DaemonState) -> Result<Value, String> {
    let selected = state.active_frame_id.clone();
    let frames =
        match state.protocol() {
            Some(Protocol::Cdp) => {
                let manager = state.browser.as_ref().ok_or("Browser not launched")?;
                let session = manager.active_session_id()?;
                let frames = page_frames(&manager.client, session, &state.iframe_sessions).await?;
                let root = selected
                    .or_else(|| frames.first().map(|frame| frame.id.clone()))
                    .ok_or("Page frame tree has no root")?;
                below(&frames, &root)
            }
            Some(Protocol::Bidi) => {
                let session = state.bidi.as_mut().ok_or("Browser not launched")?;
                let tree = session.refresh_frame_tree().await?;
                let mut frames = Vec::new();
                for root in tree["contexts"].as_array().into_iter().flatten() {
                    collect_contexts(root, None, &mut frames);
                }
                let names = crate::native::bidi::query::frame_names(session, &tree).await?;
                for frame in &mut frames {
                    if let Some(name) = names.get(&frame.id) {
                        frame.name.clone_from(name);
                    }
                }
                let root = selected.unwrap_or_else(|| session.contexts.active_tab().to_owned());
                below(&frames, &root)
            }
            Some(Protocol::WebDriver) => return Err(
                "action_unsupported: frame handles require Chrome or Firefox. Select a frame with \
                 the native `frame` action on a WebDriver backend"
                    .to_owned(),
            ),
            None => return Err("Browser not launched".to_owned()),
        };
    Ok(json!({ "frames": frames }))
}

fn collect_contexts(context: &Value, parent: Option<&str>, frames: &mut Vec<Frame>) {
    let Some(id) = context["context"].as_str() else {
        return;
    };
    frames.push(Frame {
        id: id.to_owned(),
        parent: parent.map(str::to_owned),
        name: String::new(),
        url: context["url"].as_str().unwrap_or_default().to_owned(),
        session: String::new(),
    });
    for child in context["children"].as_array().into_iter().flatten() {
        collect_contexts(child, Some(id), frames);
    }
}

/// A rectangle in CSS pixels.
pub(crate) struct Rect {
    pub x: f64,
    pub y: f64,
    pub width: f64,
    pub height: f64,
}

/// The iframe element's content box in its own viewport, and the part of that
/// viewport its ancestors leave visible.
const FRAME_OWNER_GEOMETRY: &str = include_str!("frame-owner-geometry.js");

/// The visible part of `frame` in the page's viewport.
pub(crate) async fn viewport_rect(
    client: &CdpClient,
    top_session: &str,
    iframe_sessions: &HashMap<String, String>,
    frame: &str,
) -> Result<Rect, String> {
    let frames = page_frames(client, top_session, iframe_sessions).await?;
    let root = frames.first().ok_or("Page frame tree has no root")?;
    let find = |id: &str| {
        frames
            .iter()
            .find(|frame| frame.id == id)
            .ok_or_else(|| detached(id))
    };
    let mut current = find(frame)?;
    let viewport = evaluate(
        client,
        current,
        "({width: innerWidth, height: innerHeight})",
    )
    .await?;
    let mut rect = Rect {
        x: 0.0,
        y: 0.0,
        width: number(&viewport, "width")?,
        height: number(&viewport, "height")?,
    };
    let mut seen = HashSet::new();
    while current.id != root.id {
        if !seen.insert(current.id.as_str()) {
            return Err("Frame ancestor cycle".to_owned());
        }
        let parent = find(
            current
                .parent
                .as_deref()
                .ok_or_else(|| detached(&current.id))?,
        )?;
        let owner = owner_geometry(client, parent, current).await?;
        let (x, y) = (number(&owner, "x")?, number(&owner, "y")?);
        let (sx, sy) = (number(&owner, "sx")?, number(&owner, "sy")?);
        let left = (x + rect.x * sx).max(x).max(number(&owner, "left")?);
        let top = (y + rect.y * sy).max(y).max(number(&owner, "top")?);
        let right = (x + (rect.x + rect.width) * sx)
            .min(x + number(&owner, "width")?)
            .min(number(&owner, "right")?);
        let bottom = (y + (rect.y + rect.height) * sy)
            .min(y + number(&owner, "height")?)
            .min(number(&owner, "bottom")?);
        rect = Rect {
            x: left,
            y: top,
            width: (right - left).max(0.0),
            height: (bottom - top).max(0.0),
        };
        if rect.width <= 0.0 || rect.height <= 0.0 {
            return Err(format!("Frame is outside the visible viewport: {frame}"));
        }
        current = parent;
    }
    Ok(rect)
}

/// The visible part of `frame` in page coordinates, which
/// `Page.captureScreenshot` clips use.
pub(crate) async fn page_rect(
    client: &CdpClient,
    top_session: &str,
    iframe_sessions: &HashMap<String, String>,
    frame: &str,
) -> Result<Rect, String> {
    let mut rect = viewport_rect(client, top_session, iframe_sessions, frame).await?;
    let metrics = client
        .send_command_no_params("Page.getLayoutMetrics", Some(top_session))
        .await?;
    rect.x += number(&metrics["cssVisualViewport"], "pageX")?;
    rect.y += number(&metrics["cssVisualViewport"], "pageY")?;
    Ok(rect)
}

async fn owner_geometry(
    client: &CdpClient,
    parent: &Frame,
    frame: &Frame,
) -> Result<Value, String> {
    let owner = client
        .send_command(
            "DOM.getFrameOwner",
            Some(json!({ "frameId": frame.id })),
            Some(&parent.session),
        )
        .await?;
    let node = client
        .send_command(
            "DOM.resolveNode",
            Some(json!({ "backendNodeId": owner["backendNodeId"] })),
            Some(&parent.session),
        )
        .await?;
    let object = &node["object"]["objectId"];
    let measured = client
        .send_command(
            "Runtime.callFunctionOn",
            Some(json!({
                "objectId": object,
                "functionDeclaration": FRAME_OWNER_GEOMETRY,
                "returnByValue": true,
            })),
            Some(&parent.session),
        )
        .await;
    let _ = client
        .send_command(
            "Runtime.releaseObject",
            Some(json!({ "objectId": object })),
            Some(&parent.session),
        )
        .await;
    value(measured?)
}

/// Evaluates `expression` in a world the frame's own scripts cannot change.
async fn evaluate(client: &CdpClient, frame: &Frame, expression: &str) -> Result<Value, String> {
    let world = client
        .send_command(
            "Page.createIsolatedWorld",
            Some(json!({ "frameId": frame.id, "worldName": "pyagentbrowser-frame" })),
            Some(&frame.session),
        )
        .await?;
    let response = client
        .send_command(
            "Runtime.evaluate",
            Some(json!({
                "expression": expression,
                "contextId": world["executionContextId"],
                "returnByValue": true,
            })),
            Some(&frame.session),
        )
        .await?;
    value(response)
}

fn value(mut response: Value) -> Result<Value, String> {
    if let Some(exception) = response.get("exceptionDetails") {
        return Err(exception
            .pointer("/exception/description")
            .and_then(Value::as_str)
            .unwrap_or("Frame geometry evaluation failed")
            .to_owned());
    }
    Ok(response["result"]["value"].take())
}

fn detached(frame: &str) -> String {
    format!("Frame {frame} not found in active tab")
}

fn number(value: &Value, key: &str) -> Result<f64, String> {
    value
        .get(key)
        .and_then(Value::as_f64)
        .filter(|value| value.is_finite())
        .ok_or_else(|| format!("Frame geometry missing {key}"))
}
