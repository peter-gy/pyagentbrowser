use super::super::{
    patch::{replace_n_named, replace_once_named},
    source::{read_rewrite_source, Source},
};
use std::{
    fs,
    path::{Path, PathBuf},
};

// Upstream resolves its socket and state directories from one process-wide
// namespace variable. Each rewrite sends that read to the adapter, which
// answers for the engine the calling thread works for. Every upstream caller
// of the two directory functions then follows the engine's namespace.

pub(crate) fn rewrite_connection_module(out_dir: &Path, source: &Path) -> PathBuf {
    let destination = out_dir.join("agent_browser_connection.rs");
    let contents = read_rewrite_source(source, "connection file").feature("namespace");
    // The socket directory and the Windows port identity.
    let contents = replace_n_named(
        contents,
        "connection namespace source",
        "    if let Ok(namespace) = env::var(\"AGENT_BROWSER_NAMESPACE\") {\n",
        "    if let Some(namespace) = crate::context::namespace() {\n",
        2,
    );
    fs::write(destination.as_path(), contents).expect("failed to write generated connection file");
    destination
}

pub(crate) fn rewrite_state_module(out_dir: &Path, source: &Path) -> PathBuf {
    let destination = out_dir.join("agent_browser_state.rs");
    let contents = read_rewrite_source(source, "state file").feature("namespace");
    let contents = replace_once_named(
        contents,
        "state namespace source",
        "    if let Ok(namespace) = std::env::var(\"AGENT_BROWSER_NAMESPACE\") {\n",
        "    if let Some(namespace) = crate::context::namespace() {\n",
    );
    fs::write(destination.as_path(), contents).expect("failed to write generated state file");
    destination
}

/// Keeps an engine's attach record in memory.
pub(crate) fn rewrite_attach_record_module(out_dir: &Path, source: &Path) -> PathBuf {
    let destination = out_dir.join("agent_browser_attach_record.rs");
    let mut contents = read_rewrite_source(source, "attach record file").feature("embedding");
    for (name, signature, body) in [
        (
            "attach record load",
            "pub fn load(session: &str) -> Result<Option<AttachVia>, String> {\n",
            "    let _ = session;\n    return Ok(crate::context::attachment());\n",
        ),
        (
            "attach record save",
            "pub fn save(session: &str, via: &AttachVia) -> Result<(), String> {\n",
            "    let _ = session;\n    crate::context::set_attachment(Some(via.clone()));\n    return Ok(());\n",
        ),
        (
            "attach record clear",
            "pub fn clear(session: &str) {\n",
            "    let _ = session;\n    crate::context::set_attachment(None);\n    return;\n",
        ),
    ] {
        contents = replace_once_named(
            contents,
            name,
            signature,
            &format!("#[allow(unreachable_code)]\n{signature}{body}"),
        );
    }
    fs::write(destination.as_path(), contents).expect("failed to write generated attach record");
    destination
}

/// Lets a pin held by an embedded engine keep other sessions off its tab.
pub(crate) fn rewrite_tab_binding_module(out_dir: &Path, source: &Path) -> PathBuf {
    let destination = out_dir.join("agent_browser_tab_binding.rs");
    let contents = read_rewrite_source(source, "tab binding file").feature("embedding");
    let contents = replace_once_named(
        contents,
        "pin owner marker",
        "pub fn save(session: &str, binding: &TabBinding) -> Result<(), String> {\n",
        "pub fn save(session: &str, binding: &TabBinding) -> Result<(), String> {\n    crate::pins::record(session, binding.pinned)?;\n",
    );
    let contents = replace_once_named(
        contents,
        "live pin owner",
        "                .is_some_and(crate::connection::is_pid_alive)\n",
        "                .is_some_and(crate::connection::is_pid_alive)\n                || crate::pins::is_held(session)\n",
    );
    fs::write(destination.as_path(), contents).expect("failed to write generated tab binding");
    destination
}

/// A session can attach to a new tab just before its owner records the pin.
/// Upstream then detaches but keeps the dead session on the tab, so a later
/// switch to the released tab fails.
pub(crate) fn rewrite_pinned_tab_release(contents: Source) -> Source {
    replace_once_named(
        contents,
        "session of a tab pinned by a peer",
        "                    if pinned_by_other && !controls_active {\n",
        "                    if pinned_by_other && !controls_active {\n                        mgr.release_page_session(page_sid);\n",
    )
}

pub(crate) fn rewrite_session_info_namespace(contents: Source) -> Source {
    replace_once_named(
        contents,
        "session info namespace source",
        "        \"namespace\": env::var(\"AGENT_BROWSER_NAMESPACE\").ok(),\n",
        "        \"namespace\": crate::context::namespace(),\n",
    )
}
