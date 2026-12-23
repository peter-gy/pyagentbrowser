include!(concat!(env!("OUT_DIR"), "/agent_browser_upstream.rs"));

mod confirmation;
mod context;
mod engine;
mod frames;
mod options;
mod pins;
mod scope;

pub use context::EngineContext;
pub use engine::{Engine, EngineIdentity, INTERNAL_SHUTDOWN_ACTION};
pub use options::EngineOptions;

pub fn browser_cache_dir() -> std::path::PathBuf {
    install::get_browsers_dir()
}

pub fn find_chrome_executable() -> Option<std::path::PathBuf> {
    native::cdp::chrome::find_chrome()
}

pub fn run_browser_install(with_deps: bool) {
    tls::configure_process_from_env();
    install::run_install(with_deps);
}

/// The directory that holds the engine's socket and session files.
pub fn socket_dir(context: &EngineContext) -> std::path::PathBuf {
    let _entered = context.enter();
    connection::get_socket_dir()
}
