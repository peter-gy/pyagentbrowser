//! What one engine keeps apart from the others in its process.
//!
//! Upstream runs one engine per process, so it reads its namespace from
//! `AGENT_BROWSER_NAMESPACE` and mirrors the selected frame in a static. An
//! embedding process can own several engines. The adapter rewrites those reads
//! to ask this module, which answers for the engine the calling thread is
//! working for. An engine enters its context around every poll of its own
//! futures. Tasks that upstream spawns run on the engine's runtime threads,
//! which enter it once through [`EngineContext::enter_thread`].

use std::{
    cell::RefCell,
    env,
    future::Future,
    marker::PhantomData,
    pin::Pin,
    sync::{
        atomic::{AtomicBool, Ordering},
        Arc, Mutex, PoisonError,
    },
    task::{Context, Poll},
};

use crate::native::attach_record::AttachVia;

thread_local! {
    static ENTERED: RefCell<Option<EngineContext>> = const { RefCell::new(None) };
}

fn entered<T>(read: impl FnOnce(&EngineContext) -> T) -> Option<T> {
    ENTERED.with_borrow(|context| context.as_ref().map(read))
}

/// The namespace of the engine this thread works for. A thread that entered
/// none uses the process environment, as upstream does.
pub(crate) fn namespace() -> Option<String> {
    entered(|context| context.namespace.clone())
        .unwrap_or_else(|| env::var("AGENT_BROWSER_NAMESPACE").ok())
}

/// The frame that selectors resolve in, or `None` for the page itself.
pub(crate) fn selected_frame() -> Option<String> {
    entered(|context| {
        context
            .selection
            .frame
            .lock()
            .unwrap_or_else(PoisonError::into_inner)
            .clone()
    })
    .flatten()
}

pub(crate) fn select_frame(frame: Option<&str>) {
    entered(|context| {
        *context
            .selection
            .frame
            .lock()
            .unwrap_or_else(PoisonError::into_inner) = frame.map(str::to_owned);
    });
}

/// Whether the running command addresses the exact node its ref captured. A
/// replaced node then fails instead of resolving to one with the same role and
/// name.
pub(crate) fn strict_refs() -> bool {
    entered(|context| context.selection.strict_refs.load(Ordering::Relaxed)).unwrap_or(false)
}

pub(crate) fn set_strict_refs(strict: bool) {
    entered(|context| {
        context
            .selection
            .strict_refs
            .store(strict, Ordering::Relaxed)
    });
}

/// How this engine attached to a browser it did not launch. Upstream keeps the
/// record on disk for a daemon that restarts. An engine keeps it for its own
/// life, so it leaves the file of a command line session alone.
pub(crate) fn attachment() -> Option<AttachVia> {
    entered(|context| {
        context
            .attachment
            .lock()
            .unwrap_or_else(PoisonError::into_inner)
            .clone()
    })
    .flatten()
}

pub(crate) fn set_attachment(via: Option<AttachVia>) {
    entered(|context| {
        *context
            .attachment
            .lock()
            .unwrap_or_else(PoisonError::into_inner) = via;
    });
}

/// Whether the running command changed the active tab to reach its target.
pub(crate) fn scope_switched() -> bool {
    entered(|context| context.selection.switched.load(Ordering::Relaxed)).unwrap_or(false)
}

pub(crate) fn set_scope_switched(switched: bool) {
    entered(|context| {
        context
            .selection
            .switched
            .store(switched, Ordering::Relaxed)
    });
}

#[derive(Debug, Default)]
struct Selection {
    frame: Mutex<Option<String>>,
    strict_refs: AtomicBool,
    switched: AtomicBool,
}

/// One engine's namespace, attachment, and command selection. Clones share the
/// last two.
#[derive(Clone, Debug, Default)]
pub struct EngineContext {
    namespace: Option<String>,
    selection: Arc<Selection>,
    attachment: Arc<Mutex<Option<AttachVia>>>,
}

impl EngineContext {
    /// `None` keeps the engine's files in the base directories.
    pub(crate) fn new(namespace: Option<String>) -> Self {
        Self {
            namespace,
            ..Self::default()
        }
    }

    pub fn namespace(&self) -> Option<&str> {
        self.namespace.as_deref()
    }

    /// Enters the context until the guard drops, then restores what the thread
    /// had entered before. Guards must drop in reverse order on the thread that
    /// made them, so the guard stays inside this crate.
    pub(crate) fn enter(&self) -> Entered {
        Entered {
            previous: ENTERED.replace(Some(self.clone())),
            thread_bound: PhantomData,
        }
    }

    /// Enters the context for the rest of the thread's life. Call it when a
    /// runtime thread that serves one engine starts.
    pub fn enter_thread(&self) {
        ENTERED.set(Some(self.clone()));
    }

    /// Runs `future` with the context entered on every poll, so the future can
    /// move between threads.
    pub(crate) fn scope<'a, T: 'a>(
        &self,
        future: impl Future<Output = T> + Send + 'a,
    ) -> impl Future<Output = T> + Send + 'a {
        Scoped {
            context: self.clone(),
            future: Box::pin(future),
        }
    }
}

/// Restores the thread's previous context on drop.
pub(crate) struct Entered {
    previous: Option<EngineContext>,
    thread_bound: PhantomData<*const ()>,
}

impl Drop for Entered {
    fn drop(&mut self) {
        ENTERED.set(self.previous.take());
    }
}

struct Scoped<'a, T> {
    context: EngineContext,
    future: Pin<Box<dyn Future<Output = T> + Send + 'a>>,
}

impl<T> Future for Scoped<'_, T> {
    type Output = T;

    fn poll(mut self: Pin<&mut Self>, task: &mut Context<'_>) -> Poll<T> {
        let _entered = self.context.enter();
        self.future.as_mut().poll(task)
    }
}
