//! Runs a command on the page, frame, and refs its caller holds.
//!
//! The SDK's handles name a target with `_targetId`, a frame with `_frameId`
//! (empty for the page itself), and the refs they captured with
//! `_refGeneration`. [`enter`] applies them after every policy gate and right
//! before the action runs. [`describe`] reports the resulting identity and the
//! failure codes the SDK maps to typed errors. Both serve every protocol.

use serde_json::{json, Value};

use crate::{
    context,
    native::{
        actions::{self, DaemonState},
        bidi,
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
pub(crate) async fn enter(cmd: &Value, state: &mut DaemonState) -> Result<(), Value> {
    let generation = cmd.get("_refGeneration").and_then(Value::as_u64);
    if generation.is_some_and(|generation| generation != state.ref_map.generation) {
        return Err(failure(
            "stale_ref",
            "Snapshot ref generation expired".to_string(),
        ));
    }
    context::set_strict_refs(generation.is_some());

    if let Some(target) = cmd.get("_targetId").and_then(Value::as_str) {
        if !is_active_target(state, target).await {
            switch_tab(state, target).await?;
            context::set_scope_switched(true);
        }
    }
    if let Some(frame) = cmd.get("_frameId").and_then(Value::as_str) {
        select_frame(state, (!frame.is_empty()).then_some(frame)).await?;
    }
    element::set_active_frame(state.active_frame_id.as_deref());
    Ok(())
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

/// Adds the page, frame, and ref identity the response was produced under, and
/// the code for a failure that ended that identity.
pub(crate) async fn describe(response: &mut Value, cmd: &Value, state: &DaemonState) {
    let action = cmd.get("action").and_then(Value::as_str).unwrap_or("");
    let generation = state.ref_map.generation;
    let target = known_target(state);
    response["refGeneration"] = json!(generation);
    response["targetId"] = json!(target);
    response["scopeSwitched"] = json!(context::scope_switched());

    if response["success"] == json!(true) {
        let page = match action {
            "screenshot" => document_url(state).await,
            _ => None,
        };
        let Some(data) = response["data"].as_object_mut() else {
            return;
        };
        data.insert("refGeneration".to_string(), json!(generation));
        data.entry("targetId").or_insert_with(|| json!(target));
        if matches!(action, "frame" | "screenshot") {
            data.insert("frameId".to_string(), json!(state.active_frame_id));
        }
        if action == "screenshot" {
            data.insert("origin".to_string(), json!(page.unwrap_or_default()));
        }
    } else if response.get("code").is_none() {
        let code = response["error"].as_str().and_then(scope_code);
        if let Some(code) = code {
            response["code"] = json!(code);
        }
    }
}

/// The URL of the selected frame, or of the page.
async fn document_url(state: &DaemonState) -> Option<String> {
    match state.protocol()? {
        Protocol::Cdp => {
            let manager = state.browser.as_ref()?;
            let Some(frame) = state.active_frame_id.as_deref() else {
                return manager.get_url().await.ok();
            };
            let session = manager.active_session_id().ok()?;
            let host = crate::native::a11y::frame_host_info(
                &manager.client,
                session,
                &state.iframe_sessions,
                frame,
            )
            .await
            .ok()??;
            Some(host.url)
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
    if error.contains("Unknown ref: ") {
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
