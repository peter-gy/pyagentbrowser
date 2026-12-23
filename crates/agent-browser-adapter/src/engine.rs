use serde_json::{json, Value};

use crate::{
    context::{self, EngineContext},
    native,
    options::{configure, EngineOptions},
};

pub const INTERNAL_SHUTDOWN_ACTION: &str = "__agent_browser_internal_shutdown";

/// Owns one embedded engine and its ordered command state.
pub struct Engine {
    state: native::actions::DaemonState,
    context: EngineContext,
}

pub struct EngineIdentity<'a> {
    pub session: &'a str,
    pub namespace: Option<&'a str>,
    pub engine: &'a str,
}

impl Engine {
    pub fn new(options: &EngineOptions) -> Result<Self, String> {
        // Provider calls and `read` trust what the environment names. Upstream
        // reads it once per process.
        crate::tls::configure_process_from_env();
        let context = EngineContext::new(options.namespace.clone());
        let state = {
            let _entered = context.enter();
            // Upstream's CLI creates this directory before it starts a
            // daemon. The engine writes its session files there and skips
            // most of them when the directory is missing.
            let _ = std::fs::create_dir_all(crate::connection::get_socket_dir());
            configure(options)?
        };
        Ok(Self { state, context })
    }

    pub fn identity(&self) -> EngineIdentity<'_> {
        EngineIdentity {
            session: &self.state.session_id,
            namespace: self.context.namespace(),
            engine: &self.state.engine,
        }
    }

    /// The context this engine's runtime threads must enter when they start.
    pub fn context(&self) -> EngineContext {
        self.context.clone()
    }

    pub async fn execute(&mut self, command: &Value) -> Value {
        let context = self.context.clone();
        context.scope(self.dispatch(command)).await
    }

    async fn dispatch(&mut self, command: &Value) -> Value {
        context::set_scope_switched(false);
        crate::confirmation::dispatch(command, &mut self.state).await
    }

    /// Expires refs after an interrupted dispatch whose page effects may have
    /// completed, and reports the identity that dispatch left behind.
    pub fn describe_interruption(&mut self, response: &mut Value) {
        self.state.ref_map.invalidate_all_documents();
        let _entered = self.context.enter();
        crate::scope::identify(response, &self.state);
    }

    pub async fn maintain(&mut self, autosave_interval_ms: u64) {
        let context = self.context.clone();
        context
            .scope(self.maintain_browser(autosave_interval_ms))
            .await;
    }

    /// The work upstream's daemon does between commands.
    async fn maintain_browser(&mut self, autosave_interval_ms: u64) {
        let state = &mut self.state;
        let process_exited = state
            .browser
            .as_mut()
            .map(|browser| browser.has_process_exited())
            .or_else(|| state.bidi.as_mut().map(|session| session.has_exited()))
            .or_else(|| state.webdriver.as_mut().map(|session| session.has_exited()))
            .unwrap_or(false);
        if process_exited {
            let _ = native::actions::close_all_browser_backends(state).await;
        } else if state.browser.is_some() || state.bidi.is_some() {
            match state.drain_cdp_events_background().await {
                Ok(()) => {
                    native::actions::maybe_autosave_restore_state(state, autosave_interval_ms)
                        .await;
                    state.sync_firefox_live().await;
                }
                Err(error) => eprintln!("Failed to apply browser network controls: {error}"),
            }
        }
    }

    pub async fn enable_stream(&mut self, port: Option<u16>) -> Result<(), String> {
        let mut command = json!({"id": "py-dashboard-enable", "action": "stream_enable"});
        if let Some(port) = port {
            command["port"] = json!(port);
        }
        let response = self.execute(&command).await;
        if response
            .get("success")
            .and_then(Value::as_bool)
            .unwrap_or(false)
        {
            Ok(())
        } else {
            Err(response
                .get("error")
                .and_then(Value::as_str)
                .unwrap_or("failed to start dashboard stream")
                .to_string())
        }
    }

    pub async fn disable_stream(&mut self) {
        if self.state.stream_server.is_some() {
            let _ = self
                .execute(&json!({"id": "py-dashboard-disable", "action": "stream_disable"}))
                .await;
        }
    }

    pub async fn shutdown(&mut self) {
        let _ = self
            .execute(&json!({"id": "py-drop-shutdown", "action": INTERNAL_SHUTDOWN_ACTION}))
            .await;
        let _entered = self.context.enter();
        crate::pins::release(&self.state.session_id);
    }
}
