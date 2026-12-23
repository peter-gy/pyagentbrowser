use super::super::{
    patch::replace_once_named,
    source::{path_literal, read_rewrite_source, require_file},
};
use std::{
    fs,
    path::{Path, PathBuf},
};

pub(crate) fn rewrite_browser_module(out_dir: &Path, source: &Path) -> PathBuf {
    let destination = out_dir.join("agent_browser_browser.rs");
    let contents = read_rewrite_source(source, "browser file").feature("embedding");
    let contents = replace_once_named(
        contents,
        "released page session",
        "    /// A page this session only observes: another live session pinned it, so it\n",
        r#"    /// Forgets a detached session, so the next switch to its page attaches again.
    pub fn release_page_session(&mut self, session_id: &str) {
        for page in &mut self.pages {
            if page.session_id == session_id {
                page.session_id.clear();
            }
        }
    }

    /// A page this session only observes: another live session pinned it, so it
"#,
    );
    assert!(
        contents.contains("\"targetId\": p.target_id"),
        "upstream tab_list target id contract changed"
    );
    fs::write(destination.as_path(), contents).expect("failed to write generated browser file");
    destination
}

/// Submodule and the declaration line that names it.
const SESSION_SETTINGS_SUBMODULES: &[(&str, &str)] = &[
    ("attach", "mod attach;\n"),
    ("patch", "mod patch;\n"),
    ("plan", "mod plan;\n"),
    ("proxy", "mod proxy;\n"),
    ("running", "mod running;\n"),
    ("seed", "mod seed;\n"),
    ("spec", "mod spec;\n"),
    ("store", "mod store;\n"),
    ("tests", "pub(crate) mod tests;\n"),
];

/// Exports `StoreError` so the adapter can implement the settings `Store`
/// that keeps an embedded session's security settings in memory.
pub(crate) fn rewrite_session_settings_module(out_dir: &Path, source: &Path) -> PathBuf {
    let root = source.parent().expect("session settings module directory");
    let mut contents = read_rewrite_source(source, "session settings module").feature("embedding");
    // The adapted module file lives in OUT_DIR, so each submodule names its
    // pinned source file.
    for (name, declaration) in SESSION_SETTINGS_SUBMODULES {
        let path = root.join(format!("{name}.rs"));
        require_file(&path);
        contents = replace_once_named(
            contents,
            &format!("session settings {name} source"),
            declaration,
            &format!("#[path = \"{}\"]\n{declaration}", path_literal(&path)),
        );
    }
    let contents = replace_once_named(
        contents,
        "session settings store error export",
        "#[cfg(test)]\npub use store::{MemStore, StoreError};",
        "pub use store::StoreError;\n#[cfg(test)]\npub use store::MemStore;",
    );
    let destination = out_dir.join("agent_browser_session_settings.rs");
    fs::write(destination.as_path(), contents)
        .expect("failed to write generated session settings file");
    destination
}
