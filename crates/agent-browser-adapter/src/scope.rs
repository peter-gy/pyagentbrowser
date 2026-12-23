//! Runs a command on the page, frame, and refs its caller holds.
//!
//! The SDK's handles name a target with `_targetId`, a frame with `_frameId`
//! (empty for the page itself), and the refs they captured with
//! `_refGeneration`. [`enter`] applies them after every policy gate and right
//! before the action runs. [`describe`] reports the resulting identity and the
//! failure codes the SDK maps to typed errors. Both serve every protocol.

use std::time::Duration;

use serde_json::{json, Value};

use crate::{
    context,
    native::{
        actions::{self, DaemonState},
        bidi,
        browser::BrowserManager,
        command_spec::Protocol,
        element, webdriver,
    },
};

/// The active tab where the engine tracks it without asking the browser.
fn known_target(state: &DaemonState) -> Option<&str> {
    match state.protocol()? {
        Protocol::Cdp => state.browser.as_ref()?.active_target_id().ok(),
        Protocol::Bidi => {
            Some(state.bidi.as_ref()?.contexts.active_tab()).filter(|tab| !tab.is_empty())
        }
        Protocol::WebDriver => None,
    }
}

async fn is_active_target(state: &mut DaemonState, target: &str) -> bool {
    if state.protocol() != Some(Protocol::WebDriver) {
        return known_target(state) == Some(target);
    }
    // Only the driver knows which window is current.
    let tabs = webdriver::actions::execute("tab_list", &json!({}), state).await;
    tabs.is_ok_and(|tabs| {
        tabs["tabs"]
            .as_array()
            .into_iter()
            .flatten()
            .any(|tab| tab["active"] == json!(true) && tab["targetId"].as_str() == Some(target))
    })
}

/// Whether the command has to change the active tab before its action runs. The
/// policy gates check that switch as `tab_switch`.
pub(crate) async fn needs_tab_switch(
    cmd: &Value,
    state: &mut DaemonState,
    needs_launch: bool,
) -> bool {
    match cmd.get("_targetId").and_then(Value::as_str) {
        Some(target) => needs_launch || !is_active_target(state, target).await,
        None => false,
    }
}

fn failure(code: &str, error: String) -> Value {
    json!({ "success": false, "code": code, "error": error })
}

/// Selects the scope the command names. The error is a response without an id.
pub(crate) async fn enter(action: &str, cmd: &Value, state: &mut DaemonState) -> Result<(), Value> {
    let generation = cmd.get("_refGeneration").and_then(Value::as_u64);
    let target = cmd.get("_targetId").and_then(Value::as_str);
    let expired = || failure("stale_ref", "Snapshot ref generation expired".to_string());
    if let Some(generation) = generation {
        if !holds_refs(state, target, generation).await {
            return Err(expired());
        }
    }
    context::set_strict_refs(generation.is_some());

    if let Some(target) = target {
        if !is_active_target(state, target).await {
            switch_tab(state, target).await?;
            context::set_scope_switched(true);
        }
    }
    if let Some(generation) = generation {
        if generation != state.ref_map.generation {
            restore_refs(state).await;
        }
        // The page may have changed documents while another tab was active.
        if generation != state.ref_map.generation {
            return Err(expired());
        }
    }
    if let Some(frame) = cmd.get("_frameId").and_then(Value::as_str) {
        select_frame(state, (!frame.is_empty()).then_some(frame)).await?;
    } else if action == "diff_url" {
        // It loads both pages in the tab, so an earlier frame selection ends.
        select_frame(state, None).await?;
    }
    element::set_active_frame(state.active_frame_id.as_deref());
    Ok(())
}

/// The main frame of a page session and the loader of the document it shows.
/// A frozen or discarded tab may not answer.
async fn main_document(manager: &BrowserManager, session: &str) -> Option<(String, String)> {
    let tree = tokio::time::timeout(
        Duration::from_secs(1),
        manager
            .client
            .send_command_no_params("Page.getFrameTree", Some(session)),
    )
    .await
    .ok()?
    .ok()?;
    let frame = &tree["frameTree"]["frame"];
    Some((
        frame["id"].as_str()?.to_owned(),
        frame["loaderId"].as_str()?.to_owned(),
    ))
}

/// Whether refs numbered `generation` are active, or kept for the document that
/// the tab `target` still shows. A tab that does not answer keeps its refs until
/// the command reaches it.
async fn holds_refs(state: &DaemonState, target: Option<&str>, generation: u64) -> bool {
    if generation == state.ref_map.generation {
        return true;
    }
    let Some(manager) = state.browser.as_ref() else {
        return false;
    };
    let Some(session) = target.and_then(|target| manager.session_id_for_target(target)) else {
        return false;
    };
    match state.ref_map.kept_loader(session, generation) {
        Some(kept) => main_document(manager, session)
            .await
            .is_none_or(|(_, loader)| loader == kept),
        None => false,
    }
}

/// Brings back the refs a page had when its tab stopped being active, while it
/// still shows the same document.
pub(crate) async fn restore_refs(state: &mut DaemonState) {
    let Some(manager) = state.browser.as_ref() else {
        return;
    };
    let Ok(session) = manager.active_session_id().map(str::to_owned) else {
        return;
    };
    if !state.ref_map.keeps_refs(&session) {
        return;
    }
    if let Some((frame, loader)) = main_document(manager, &session).await {
        state
            .ref_map
            .on_frame_navigated(&session, &frame, &loader, true);
    }
}

async fn switch_tab(state: &mut DaemonState, target: &str) -> Result<(), Value> {
    let missing = || failure("frame_scope", format!("No tab with target id: {target}"));
    let switched = match state.protocol() {
        Some(Protocol::Cdp) => {
            let tab = state
                .browser
                .as_ref()
                .map(|manager| manager.tab_list())
                .unwrap_or_default()
                .into_iter()
                .find(|tab| tab["targetId"].as_str() == Some(target))
                .ok_or_else(missing)?;
            actions::handle_tab_switch(&json!({ "tabId": tab["tabId"] }), state).await
        }
        Some(Protocol::Bidi) => {
            let session = state.bidi.as_ref().ok_or_else(missing)?;
            if !session
                .contexts
                .tabs()
                .any(|(context, _)| context == target)
            {
                return Err(missing());
            }
            bidi::tabs::tab_switch(&json!({ "tabId": target }), state).await
        }
        Some(Protocol::WebDriver) => {
            webdriver::actions::execute("tab_switch", &json!({ "tabId": target }), state).await
        }
        None => return Err(missing()),
    };
    match switched {
        Ok(_) => Ok(()),
        Err(error) if error.starts_with("No tab") => Err(missing()),
        Err(error) => Err(json!({
            "success": false,
            "error": crate::native::browser::to_ai_friendly_error(&error),
        })),
    }
}

async fn select_frame(state: &mut DaemonState, frame: Option<&str>) -> Result<(), Value> {
    let detached = |frame: &str| failure("frame_detached", format!("Frame detached: {frame}"));
    match state.protocol() {
        Some(Protocol::Bidi) => {
            let Some(session) = state.bidi.as_mut() else {
                return Ok(());
            };
            match frame {
                Some(frame) => {
                    let tab = session.contexts.active_tab().to_owned();
                    let known = session.contexts.is_frame_of(frame, &tab)
                        || (session.refresh_frame_tree().await.is_ok()
                            && session.contexts.is_frame_of(frame, &tab));
                    if !known {
                        return Err(detached(frame));
                    }
                    session.contexts.activate(frame);
                }
                None => session.contexts.leave_frame(),
            }
        }
        Some(Protocol::WebDriver) if state.active_frame_id.as_deref() != frame => {
            if let Some(frame) = frame {
                return Err(detached(frame));
            }
            webdriver::actions::execute("mainframe", &json!({}), state)
                .await
                .map_err(|error| json!({ "success": false, "error": error }))?;
        }
        _ => {}
    }
    state.active_frame_id = frame.map(str::to_owned);
    Ok(())
}

/// Adds the tab and ref identity a response leaves behind.
pub(crate) fn identify(response: &mut Value, state: &DaemonState) {
    response["refGeneration"] = json!(state.ref_map.generation);
    response["targetId"] = json!(known_target(state));
    response["scopeSwitched"] = json!(context::scope_switched());
}

/// Adds the page, frame, and ref identity the response was produced under, and
/// the code for a failure that ended that identity.
pub(crate) async fn describe(response: &mut Value, cmd: &Value, state: &DaemonState) {
    identify(response, state);
    let action = cmd.get("action").and_then(Value::as_str).unwrap_or("");
    if response["success"] == json!(true) {
        // Upstream reports the page's URL for work inside a frame and none for
        // a screenshot.
        let reports_page =
            state.active_frame_id.is_some() && response["data"].get("origin").is_some();
        let origin = if action == "screenshot" || reports_page {
            Some(document_url(state).await.unwrap_or_default())
        } else {
            None
        };
        let Some(data) = response["data"].as_object_mut() else {
            return;
        };
        data.insert("refGeneration".to_string(), json!(state.ref_map.generation));
        data.entry("targetId")
            .or_insert_with(|| json!(known_target(state)));
        if matches!(action, "frame" | "screenshot") {
            data.insert("frameId".to_string(), json!(state.active_frame_id));
        }
        if let Some(origin) = origin {
            data.insert("origin".to_string(), json!(origin));
        }
    } else if response.get("code").is_none() {
        let code = response["error"].as_str().and_then(scope_code);
        if let Some(code) = code {
            response["code"] = json!(code);
        }
    }
}

/// The URL of the open tab that a parked tab switch goes to.
pub(crate) async fn switch_url(cmd: &Value, state: &DaemonState) -> Option<String> {
    let requested = cmd
        .get("_targetId")
        .or_else(|| cmd.get("tabId"))?
        .as_str()?;
    match state.protocol()? {
        Protocol::Cdp => state
            .browser
            .as_ref()?
            .tab_list()
            .into_iter()
            .find(|tab| {
                ["targetId", "tabId", "label"]
                    .iter()
                    .any(|key| tab[*key].as_str() == Some(requested))
            })
            .and_then(|tab| tab["url"].as_str().map(str::to_owned)),
        Protocol::Bidi => {
            let session = state.bidi.as_ref()?;
            let (context, _) = session.contexts.tabs().find(|(context, tab)| {
                *context == requested
                    || tab.label.as_deref() == Some(requested)
                    || format!("t{}", tab.id) == requested
            })?;
            session.url_in_context(context).await.ok()
        }
        Protocol::WebDriver => None,
    }
}

/// The URL of the selected frame, or of the page.
pub(crate) async fn document_url(state: &DaemonState) -> Option<String> {
    match state.protocol()? {
        Protocol::Cdp => {
            let manager = state.browser.as_ref()?;
            let Some(frame) = state.active_frame_id.as_deref() else {
                return manager.get_url().await.ok();
            };
            let session = manager.active_session_id().ok()?;
            crate::frames::url(&manager.client, session, &state.iframe_sessions, frame)
                .await
                .ok()
        }
        Protocol::Bidi => {
            let session = state.bidi.as_ref()?;
            session.url_in_context(session.contexts.active()).await.ok()
        }
        Protocol::WebDriver => state.webdriver.as_ref()?.get_url().await.ok(),
    }
}

/// Codes for the failures upstream reports in prose only.
fn scope_code(error: &str) -> Option<&'static str> {
    const DETACHED: &[&str] = &[
        "not found in active tab",
        "Could not locate the selected frame",
        "Frame with the given frameId is not found",
        "Cannot find context with specified id",
    ];
    const STALE: &[&str] = &[
        "is from a document that is no longer loaded",
        "Stale ref ",
        ": the ref is stale.",
        "Unknown or stale ref: ",
    ];
    const UNSUPPORTED: &[&str] = &[
        "not yet supported on Firefox",
        "Print media emulation is not supported",
        "Firefox does not support ",
    ];
    if UNSUPPORTED.iter().any(|text| error.contains(text)) {
        Some("action_unsupported")
    } else if error.contains("Unknown ref: ") {
        Some("unknown_ref")
    } else if STALE.iter().any(|text| error.contains(text))
        || (error.starts_with("Element ref ") && error.ends_with(" is stale"))
    {
        Some("stale_ref")
    } else if error.starts_with("tab_locked: ") {
        Some("tab_locked")
    } else if DETACHED.iter().any(|text| error.contains(text)) {
        Some("frame_detached")
    } else if error.ends_with(crate::confirmation::SECURITY_SETTINGS_ERROR) {
        Some("security_settings")
    } else {
        None
    }
}

/// Keeps `--if-changed` baselines of different frames apart.
pub(crate) fn screenshot_signature(signature: String) -> String {
    match context::selected_frame() {
        Some(frame) => format!("{signature};frameId={frame}"),
        None => signature,
    }
}
