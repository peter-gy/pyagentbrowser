use super::features::{
    capture::*, confirmation::*, dashboard::*, documents::*, embedding::*, namespace::*,
};
use super::source::{line, path_literal, read_rewrite_source, require_file};
use std::{
    fs,
    path::{Path, PathBuf},
};

const ROOT_MODULES: &[(&str, &str)] = &[
    ("admission", "admission.rs"),
    ("browser_security", "browser_security.rs"),
    ("ca_bundle", "ca_bundle.rs"),
    ("color", "color.rs"),
    ("commands", "commands.rs"),
    ("connection", "connection.rs"),
    ("doctor", "doctor/mod.rs"),
    ("flags", "flags.rs"),
    ("install", "install.rs"),
    ("output", "output.rs"),
    ("plugins", "plugins.rs"),
    ("poppy", "poppy.rs"),
    ("read", "read.rs"),
    ("session_files", "session_files.rs"),
    ("session_settings", "session_settings/mod.rs"),
    ("tls", "tls.rs"),
    ("validation", "validation.rs"),
];

const NATIVE_MODULES: &[(&str, &str)] = &[
    ("a11y", "a11y/mod.rs"),
    ("actions", "actions.rs"),
    ("attach_record", "attach_record.rs"),
    ("auth", "auth.rs"),
    ("bidi", "bidi/mod.rs"),
    ("browser", "browser.rs"),
    ("browser_process", "browser_process.rs"),
    ("cdp", "cdp/mod.rs"),
    ("click_point", "click_point.rs"),
    ("command_spec", "command_spec.rs"),
    ("connect", "connect.rs"),
    ("cookies", "cookies.rs"),
    ("diff", "diff.rs"),
    ("dom_walk", "dom_walk.rs"),
    ("downloads", "downloads.rs"),
    ("element", "element.rs"),
    ("error_code", "error_code.rs"),
    ("flow", "flow/mod.rs"),
    ("forms", "forms.rs"),
    ("inspect_server", "inspect_server.rs"),
    ("interaction", "interaction.rs"),
    ("network", "network.rs"),
    ("observe", "observe.rs"),
    ("page", "page.rs"),
    ("page_commands", "page_commands.rs"),
    ("pointer", "pointer.rs"),
    ("policy", "policy.rs"),
    ("poppy", "poppy.rs"),
    ("poppy_proxy", "poppy_proxy.rs"),
    ("providers", "providers.rs"),
    ("react", "react/mod.rs"),
    ("recording", "recording.rs"),
    ("screenshot", "screenshot.rs"),
    ("scroll_settle", "scroll_settle.rs"),
    ("snapshot", "snapshot.rs"),
    ("state", "state.rs"),
    ("stream", "stream/mod.rs"),
    ("tab_binding", "tab_binding.rs"),
    ("tracing", "tracing.rs"),
    ("webdriver", "webdriver/mod.rs"),
    ("webmcp", "webmcp.rs"),
];

const NATIVE_RESOURCES: &[&str] = &["recording-cursor.js", "scroll-settle.js"];

pub(crate) fn write_upstream_modules(source_root: &Path, out_dir: &Path) {
    let native_module = write_native_module(source_root, out_dir);
    let upstream_root = source_root.join("cli/src");
    let root_module = out_dir.join("agent_browser_upstream.rs");
    let mut output = String::new();

    for (name, relative_path) in ROOT_MODULES {
        let path = upstream_root.join(relative_path);
        require_file(&path);
        let module_path = match *name {
            "connection" => rewrite_connection_module(out_dir, &path),
            "session_settings" => rewrite_session_settings_module(out_dir, &path),
            _ => path,
        };
        line(
            &mut output,
            format_args!(
                "#[allow(dead_code, clippy::new_without_default, clippy::should_implement_trait)]"
            ),
        );
        if *name == "session_settings" {
            // Its re-exports cover the daemon entrypoint the adapter replaces.
            line(&mut output, format_args!("#[allow(unused_imports)]"));
        }
        line(
            &mut output,
            format_args!("#[path = \"{}\"]", path_literal(&module_path)),
        );
        line(&mut output, format_args!("pub(crate) mod {name};"));
    }

    let test_utils = upstream_root.join("test_utils.rs");
    require_file(&test_utils);
    line(&mut output, format_args!("#[cfg(test)]"));
    line(
        &mut output,
        format_args!(
            "#[allow(dead_code, clippy::new_without_default, clippy::should_implement_trait)]"
        ),
    );
    line(
        &mut output,
        format_args!("#[path = \"{}\"]", path_literal(&test_utils)),
    );
    line(&mut output, format_args!("pub(crate) mod test_utils;"));

    line(
        &mut output,
        format_args!(
            "#[allow(dead_code, clippy::new_without_default, clippy::should_implement_trait)]"
        ),
    );
    line(
        &mut output,
        format_args!("#[path = \"{}\"]", path_literal(&native_module)),
    );
    line(&mut output, format_args!("pub(crate) mod native;"));
    line(
        &mut output,
        format_args!("pub const VERSION: &str = env!(\"CARGO_PKG_VERSION\");"),
    );

    fs::write(&root_module, output).expect("failed to write generated upstream module");
}

fn write_native_module(source_root: &Path, out_dir: &Path) -> PathBuf {
    let upstream_native = source_root.join("cli/src/native");
    let native_module = out_dir.join("agent_browser_native.rs");
    let mut output = String::new();

    for relative_path in NATIVE_RESOURCES {
        require_file(&upstream_native.join(relative_path));
    }

    for (name, relative_path) in NATIVE_MODULES {
        let path = upstream_native.join(relative_path);
        require_file(&path);
        let module_path = match *name {
            "actions" => rewrite_actions_module(out_dir, &path),
            "attach_record" => rewrite_attach_record_module(out_dir, &path),
            "bidi" => rewrite_bidi_module(out_dir, &path),
            "browser" => rewrite_browser_module(out_dir, &path),
            "element" => rewrite_element_module(out_dir, &path),
            "page" => rewrite_page_module(out_dir, &path),
            "screenshot" => rewrite_screenshot_module(out_dir, &path),
            "state" => rewrite_state_module(out_dir, &path),
            "stream" => rewrite_stream_module(out_dir, &path),
            "tab_binding" => rewrite_tab_binding_module(out_dir, &path),
            _ => path,
        };
        line(
            &mut output,
            format_args!(
                "#[allow(dead_code, clippy::new_without_default, clippy::should_implement_trait)]"
            ),
        );
        if matches!(*name, "actions" | "stream") {
            line(&mut output, format_args!("#[allow(private_interfaces)]"));
        }
        if *name == "actions" {
            line(&mut output, format_args!("#[allow(clippy::drop_non_drop)]"));
        }
        if *name == "snapshot" {
            line(
                &mut output,
                format_args!("#[allow(unknown_lints, clippy::useless_borrows_in_formatting)]"),
            );
        }
        line(
            &mut output,
            format_args!("#[path = \"{}\"]", path_literal(&module_path)),
        );
        line(&mut output, format_args!("pub mod {name};"));
    }

    fs::write(&native_module, output).expect("failed to write generated native module");
    native_module
}

fn rewrite_actions_module(out_dir: &Path, source: &Path) -> PathBuf {
    let destination = out_dir.join("agent_browser_actions.rs");
    let contents = read_rewrite_source(source, "actions file");
    let contents = rewrite_confirmation_handling(contents.feature("confirmation"));
    let contents = rewrite_session_info_namespace(contents.feature("namespace"));
    let contents = rewrite_pinned_tab_release(contents.feature("embedding"));
    let contents = rewrite_command_scope(contents.feature("documents"));
    let contents = rewrite_semantic_click(contents);
    let contents = rewrite_screenshot_baseline(contents.feature("capture"));
    let contents = rewrite_dashboard_streaming(contents.feature("dashboard"));
    let contents = rewrite_stream_result_success(contents);
    fs::write(destination.as_path(), contents).expect("failed to write generated actions file");
    destination
}
