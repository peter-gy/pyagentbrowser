use std::{env, sync::Arc};

use serde::Deserialize;
use serde_json::Value;

use crate::{
    native::{
        actions::DaemonState,
        command_spec,
        network::ensure_allowed_domains_not_empty,
        policy::{action_category, ActionPolicy, ACTION_CATEGORIES, ACTION_FAMILIES},
        tab_binding,
    },
    session_settings::{Key, Running, SecurityView, Store, StoreError},
    validation::{is_valid_session_name, session_name_error},
};

#[derive(Default, Deserialize)]
pub struct EngineOptions {
    pub session: Option<String>,
    pub restore_key: Option<String>,
    pub restore_save: Option<String>,
    pub restore_check_url: Option<String>,
    pub restore_check_text: Option<String>,
    pub restore_check_fn: Option<String>,
    pub namespace: Option<String>,
    pub default_timeout_ms: Option<u64>,
    pub allowed_domains: Option<String>,
    pub engine: Option<String>,
    pub action_policy: Option<String>,
    pub confirm_actions: Option<Vec<String>>,
    pub no_auto_dialog: Option<bool>,
}

/// The owning process supplies an embedded session's security settings on
/// construction, so the engine keeps none of them on disk.
struct ProcessStore;

impl Store for ProcessStore {
    fn load(&self) -> Result<Option<SecurityView>, StoreError> {
        Ok(None)
    }

    fn save(&self, _view: &SecurityView) -> Result<(), StoreError> {
        Ok(())
    }

    fn clear(&self) -> Result<(), StoreError> {
        Ok(())
    }
}

/// Splits allowed domains the way upstream reads them from a `launch` command,
/// so a launch that repeats the session's list plans no change.
fn split_allowed_domains(value: &str) -> Vec<String> {
    value
        .split(',')
        .map(|domain| domain.trim().to_lowercase())
        .filter(|domain| !domain.is_empty())
        .collect()
}

/// Seeds the connection target the environment names. Upstream's CLI resends
/// the target with every command, and an embedded session has no CLI, so the
/// environment supplies the default that a `launch` target replaces.
fn seed_connection(settings: &mut Running) {
    let var = |name: &str| env::var(name).ok().filter(|value| !value.trim().is_empty());
    for (key, name) in [
        (Key::Cdp, "AGENT_BROWSER_CDP"),
        (Key::CdpHeaders, "AGENT_BROWSER_CDP_HEADERS"),
        (Key::Provider, "AGENT_BROWSER_PROVIDER"),
    ] {
        if let Some(value) = var(name) {
            settings.set(key, Value::from(value));
        }
    }
    let auto_connect = var("AGENT_BROWSER_AUTO_CONNECT")
        .is_some_and(|value| !matches!(value.to_lowercase().as_str(), "0" | "false" | "no"));
    if auto_connect {
        settings.set(Key::AutoConnect, Value::Bool(true));
    }
}

/// Rejects a safety rule that can match nothing. Upstream ignores such a name,
/// so a typo would run the action it was meant to stop.
fn check_action_names<'a>(
    list: &str,
    names: impl IntoIterator<Item = &'a str>,
) -> Result<(), String> {
    let groups = || {
        ACTION_CATEGORIES
            .iter()
            .chain(ACTION_FAMILIES)
            .map(|(group, _)| *group)
    };
    for name in names {
        let folded = name.trim().to_lowercase();
        // Plugin capabilities and saved-flow writes are named at run time.
        let known = folded.contains(':')
            || action_category(&folded).is_some()
            || command_spec::spec(&folded).is_some()
            || groups().any(|group| group == folded);
        if known {
            continue;
        }
        let vocabulary: Vec<&str> = groups()
            .chain(command_spec::SPECS.iter().map(|spec| spec.action))
            .collect();
        let hint = similar::get_close_matches(folded.as_str(), &vocabulary, 1, 0.6)
            .first()
            .map(|close| format!(" Did you mean '{close}'?"))
            .unwrap_or_default();
        return Err(format!(
            "Unknown action '{name}' in {list}.{hint} Use a category such as click, fill, eval, \
             navigate, or network, or a native action name"
        ));
    }
    Ok(())
}

/// Environment defaults with the explicit engine options applied on top.
fn settings(options: &EngineOptions) -> Result<Running, String> {
    let mut settings = Running::from_env();
    seed_connection(&mut settings);
    for (key, value) in [
        (Key::RestoreKey, &options.restore_key),
        (Key::RestoreSave, &options.restore_save),
        (Key::RestoreCheckUrl, &options.restore_check_url),
        (Key::RestoreCheckText, &options.restore_check_text),
        (Key::RestoreCheckFn, &options.restore_check_fn),
        (Key::Engine, &options.engine),
        (Key::ActionPolicy, &options.action_policy),
    ] {
        if let Some(value) = value {
            settings.set(key, Value::from(value.as_str()));
        }
    }
    if let Some(restore_save) = &options.restore_save {
        if !matches!(restore_save.as_str(), "auto" | "always" | "never") {
            return Err(format!(
                "Invalid restore save policy '{restore_save}'. Use auto, always, or never."
            ));
        }
    }
    if let Some(action_policy) = &options.action_policy {
        let policy = serde_json::to_value(ActionPolicy::load(action_policy)?)
            .map_err(|error| format!("Invalid policy JSON: {error}"))?;
        for list in ["allow", "deny", "confirm"] {
            let names = policy[list].as_array().into_iter().flatten();
            check_action_names(list, names.filter_map(Value::as_str))?;
        }
    }
    if let Some(default_timeout_ms) = options.default_timeout_ms {
        settings.set(Key::DefaultTimeout, Value::from(default_timeout_ms));
    }
    if let Some(confirm_actions) = &options.confirm_actions {
        check_action_names(
            "confirm_actions",
            confirm_actions.iter().map(String::as_str),
        )?;
        settings.set(Key::ConfirmActions, Value::from(confirm_actions.join(",")));
    }
    // `from_env` drops a list without a domain. Upstream's daemon refuses to
    // start on one, because it would run without the containment it asks for.
    let from_env = env::var("AGENT_BROWSER_ALLOWED_DOMAINS").ok();
    if let Some(domains) = from_env.filter(|_| options.allowed_domains.is_none()) {
        ensure_allowed_domains_not_empty(&[domains])?;
    }
    if let Some(allowed_domains) = &options.allowed_domains {
        let domains = split_allowed_domains(allowed_domains);
        ensure_allowed_domains_not_empty(&domains)?;
        settings.set(Key::AllowedDomains, Value::from(domains));
    }
    if options.no_auto_dialog.unwrap_or(false) {
        settings.set(Key::NoAutoDialog, Value::Bool(true));
    }
    Ok(settings)
}

pub(crate) fn configure(options: &EngineOptions) -> Result<DaemonState, String> {
    let settings = settings(options)?;
    let pin_tab = settings.pin_tab();
    let mut daemon = DaemonState::with_store(settings, Arc::new(ProcessStore));
    if let Some(session) = &options.session {
        // The name becomes a file name in the socket directory.
        if !is_valid_session_name(session) {
            return Err(session_name_error(session));
        }
        daemon.session_id.clone_from(session);
        // Upstream read the pin for the session the environment names, both as
        // the setting and as the state.
        let pinned = pin_tab
            || tab_binding::load(session)
                .ok()
                .flatten()
                .is_some_and(|binding| binding.pinned);
        daemon.settings.set(Key::PinTab, Value::Bool(pinned));
        daemon.pin_tab = pinned;
    }
    if options.restore_key.is_some() {
        daemon.restore_status = "pending".to_string();
    }
    Ok(daemon)
}
