use super::super::{
    patch::{replace_n_named, replace_once_named},
    source::{path_literal, read_rewrite_source, require_file, Source},
};
use std::{
    fs,
    path::{Path, PathBuf},
};

/// Runs each command on the page, frame, and refs its caller names. The adapter
/// owns that behavior in `scope.rs`, and these hooks place it.
pub(crate) fn rewrite_command_scope(contents: Source) -> Source {
    let contents = replace_once_named(
        contents,
        "response identity",
        "    execute_command_flow(cmd, state).await\n}\n",
        "    let mut resp = execute_command_flow(cmd, state).await;\n    crate::scope::describe(&mut resp, cmd, state).await;\n    resp\n}\n",
    );
    // Stream broadcasts and flow recordings drop the envelope keys.
    let contents = replace_once_named(
        contents,
        "scope envelope keys",
        "pub(crate) const ENVELOPE_KEYS: &[&str] = &[\n",
        "pub(crate) const ENVELOPE_KEYS: &[&str] = &[\n    \"_targetId\",\n    \"_frameId\",\n    \"_refGeneration\",\n    \"_timeoutMs\",\n",
    );
    let contents = replace_once_named(
        contents,
        "implied tab switch",
        "    // The flow is read once per command: policy, confirmation and the run all\n    // see the same file.\n",
        "    let needs_tab_switch = crate::scope::needs_tab_switch(cmd, state, needs_launch).await;\n    // The flow is read once per command: policy, confirmation and the run all\n    // see the same file.\n",
    );
    let contents = replace_once_named(
        contents,
        "implied tab switch policy action",
        "        effective_settings,\n        target_protocol,\n    );\n",
        "        effective_settings,\n        target_protocol,\n    );\n    if needs_tab_switch {\n        policy_actions.insert(0, \"tab_switch\".to_string());\n    }\n",
    );
    // Past every gate and any launch, and before the tab is thawed, the dialog
    // check runs, or the action starts.
    let contents = replace_once_named(
        contents,
        "command scope",
        "    subscribe_observation_tap(cmd, state, observe_tap);\n",
        "    if let Err(mut resp) = crate::scope::enter(cmd, state).await {\n        resp[\"id\"] = json!(id);\n        attach_settings_outcome(&mut resp, &settings_outcome);\n        return resp;\n    }\n    subscribe_observation_tap(cmd, state, observe_tap);\n",
    );
    let contents = replace_once_named(
        contents,
        "frame listing",
        "    let mut result = match action {\n",
        "    let mut result = match action {\n        _ if crate::frames::is_listing(action, cmd) => crate::frames::list(state).await,\n",
    );
    replace_once_named(
        contents,
        "scoped tab switch access",
        "async fn handle_tab_switch(",
        "pub(crate) async fn handle_tab_switch(",
    )
}

/// Upstream's CDP path clicks a semantic locator's match with the default
/// button. Its BiDi path runs the whole click command on the match, which is
/// what the SDK's `button`, `modifiers`, and `clickCount` need.
pub(crate) fn rewrite_semantic_click(contents: Source) -> Source {
    replace_once_named(
        contents,
        "semantic locator click options",
        r#"        "click" => {
            let result = interaction::click(
                &mgr.client,
                &session_id,
                &state.ref_map,
                selector,
                ClickSpec::default(),
                &state.iframe_sessions,
            )
            .await?;
            record_click_animation(
                &result,
                &mut state.mouse_state,
                &state.recording_state.shared_cursor,
            );
            if result.dialog_opened {
                state.pending_pointer_release = result.pending_release;
                return Ok(json!({ "clicked": selector, "dialogOpened": true }));
            }
            Ok(json!({ "clicked": selector }))
        }
"#,
        r#"        "click" => {
            let mut click = cmd.clone();
            click["selector"] = json!(selector);
            Box::pin(handle_click(&click, state, 1)).await
        }
"#,
    )
}

pub(crate) fn rewrite_element_module(out_dir: &Path, source: &Path) -> PathBuf {
    let contents = read_rewrite_source(source, "element file").feature("documents");
    let contents = replace_once_named(
        contents,
        "engine frame selection",
        r#"static ACTIVE_FRAME: std::sync::OnceLock<std::sync::Mutex<Option<String>>> =
    std::sync::OnceLock::new();

pub fn set_active_frame(frame_id: Option<&str>) {
    *ACTIVE_FRAME
        .get_or_init(|| std::sync::Mutex::new(None))
        .lock()
        .unwrap() = frame_id.map(String::from);
}

fn active_frame() -> Option<String> {
    ACTIVE_FRAME.get().and_then(|m| m.lock().unwrap().clone())
}
"#,
        r#"pub fn set_active_frame(frame_id: Option<&str>) {
    crate::context::select_frame(frame_id);
}

fn active_frame() -> Option<String> {
    crate::context::selected_frame()
}
"#,
    );
    let contents = rewrite_ref_generation(contents);
    let contents = replace_n_named(
        contents,
        "refs keep captured node identity",
        "    if !entry.allow_role_fallback {\n",
        "    if !entry.allow_role_fallback || crate::context::strict_refs() {\n",
        2,
    );
    let destination = out_dir.join("agent_browser_element.rs");
    fs::write(&destination, contents).expect("write element module");
    destination
}

/// Numbers the main document whose refs the map holds. The number changes
/// whenever those refs stop being usable, and a Back/Forward Cache restore
/// brings it back together with the refs.
fn rewrite_ref_generation(contents: Source) -> Source {
    let contents = replace_once_named(
        contents,
        "ref map generation field",
        "#[derive(Clone)]\npub struct RefMap {\n    map: HashMap<String, RefEntry>,",
        "static REF_GENERATION: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(1);\n\nfn next_generation() -> u64 {\n    REF_GENERATION.fetch_add(1, std::sync::atomic::Ordering::Relaxed)\n}\n\n#[derive(Clone)]\npub struct RefMap {\n    pub generation: u64,\n    map: HashMap<String, RefEntry>,",
    );
    let contents = replace_once_named(
        contents,
        "ref map generation initialization",
        "        Self {\n            map: HashMap::new(),\n            documents: HashMap::new(),\n",
        "        Self {\n            generation: next_generation(),\n            map: HashMap::new(),\n            documents: HashMap::new(),\n",
    );
    let contents = replace_once_named(
        contents,
        "staged ref map generation",
        "        Self {\n            map: HashMap::new(),\n            documents: self.documents.clone(),\n",
        "        Self {\n            generation: self.generation,\n            map: HashMap::new(),\n            documents: self.documents.clone(),\n",
    );
    let contents = replace_n_named(
        contents,
        "expired ref generation",
        "self.map.clear();",
        "self.map.clear();\n        self.generation = next_generation();",
        7,
    );
    let contents = replace_once_named(
        contents,
        "replaced document generation",
        "                    self.archive_document_into(page_session, &mut staged.history.bfcache);\n",
        "                    self.archive_document_into(page_session, &mut staged.history.bfcache);\n                    staged.generation = next_generation();\n",
    );
    let contents = replace_once_named(
        contents,
        "cached document generation field",
        "    main_loader: String,\n    map: HashMap<String, RefEntry>,\n",
        "    main_loader: String,\n    generation: u64,\n    map: HashMap<String, RefEntry>,\n",
    );
    let contents = replace_once_named(
        contents,
        "cached document generation",
        "            main_loader: main_loader.to_string(),\n",
        "            main_loader: main_loader.to_string(),\n            generation: self.generation,\n",
    );
    replace_once_named(
        contents,
        "restored document generation",
        "                    self.map = cached.map;\n",
        "                    self.map = cached.map;\n                    self.generation = cached.generation;\n",
    )
}

const BIDI_SUBMODULES: &[&str] = &[
    "actions",
    "capture",
    "client",
    "contexts",
    "daemon",
    "diff",
    "emulation",
    "firefox",
    "forms",
    "frame_transform",
    "input",
    "interact",
    "navigation",
    "network",
    "page",
    "permissions",
    "query",
    "session",
    "snapshot",
    "storage",
    "stream",
    "tabs",
    "target",
    "types",
];

/// Lets a Firefox capture follow the selected frame, and shares the frame names
/// that `frame <name>` matches.
pub(crate) fn rewrite_bidi_module(out_dir: &Path, source: &Path) -> PathBuf {
    let root = source.parent().expect("BiDi module directory");
    let capture = replace_n_named(
        read_rewrite_source(&root.join("capture.rs"), "BiDi capture").feature("capture"),
        "frame capture context",
        "        _ => session(state)?.contexts.active_tab().to_string(),\n",
        "        _ => session(state)?.contexts.active().to_string(),\n",
        2,
    );
    let query = replace_once_named(
        read_rewrite_source(&root.join("query.rs"), "BiDi query").feature("documents"),
        "frame name access",
        "async fn frame_names(",
        "pub(crate) async fn frame_names(",
    );
    let mut contents = read_rewrite_source(source, "BiDi module").feature("documents");
    for name in BIDI_SUBMODULES {
        let path = match *name {
            "capture" | "query" => {
                let destination = out_dir.join(format!("agent_browser_bidi_{name}.rs"));
                let source = if *name == "capture" { &capture } else { &query };
                fs::write(&destination, source).expect("write BiDi submodule");
                destination
            }
            _ => {
                let path = root.join(format!("{name}.rs"));
                require_file(&path);
                path
            }
        };
        let declaration = format!("pub mod {name};\n");
        contents = replace_once_named(
            contents,
            &format!("BiDi {name} source"),
            &declaration,
            &format!("#[path = \"{}\"]\n{declaration}", path_literal(&path)),
        );
    }
    let destination = out_dir.join("agent_browser_bidi.rs");
    fs::write(&destination, contents).expect("write BiDi module");
    destination
}
