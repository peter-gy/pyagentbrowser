//! Marks the sessions whose pinned tab this process holds.
//!
//! Upstream counts a pin only while the daemon that `<session>.pid` names is
//! alive. An embedded engine has no daemon, and writing that file would make
//! upstream's command line look for one. The adapter keeps its own marker next
//! to the tab binding, and `tab_binding::pinned_owner` accepts either.

use std::{fs, path::PathBuf};

use crate::connection::{get_socket_dir, is_pid_alive};

fn marker(session: &str) -> PathBuf {
    get_socket_dir().join(format!("{session}.pin-owner"))
}

/// Records that this process holds the pin of `session`, or that it stopped.
pub(crate) fn record(session: &str, pinned: bool) -> Result<(), String> {
    if !pinned {
        release(session);
        return Ok(());
    }
    let path = marker(session);
    fs::create_dir_all(get_socket_dir())
        .and_then(|()| fs::write(&path, std::process::id().to_string()))
        .map_err(|error| format!("cannot mark the pinned tab in {}: {error}", path.display()))
}

pub(crate) fn release(session: &str) {
    let _ = fs::remove_file(marker(session));
}

/// Whether a live process holds the pin of `session`.
pub(crate) fn is_held(session: &str) -> bool {
    fs::read_to_string(marker(session))
        .ok()
        .and_then(|pid| pid.trim().parse().ok())
        .is_some_and(is_pid_alive)
}
