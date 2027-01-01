//! Work in the background, with a progress bar and a way to stop it.
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering::Relaxed};
use std::sync::{Arc, Mutex};

pub type Result<T> = std::result::Result<T, String>;

#[derive(Default)]
pub struct Progress {
    done: AtomicU64,
    total: AtomicU64,
    stop: AtomicBool,
    /// right now it can't be stopped
    firm: AtomicBool,
    text: Mutex<String>,
}

pub const STOPPED: &str = "Stopped.";

impl Progress {
    pub fn say(&self, text: impl Into<String>) {
        *self.text.lock().unwrap() = text.into();
    }
    pub fn text(&self) -> String {
        self.text.lock().unwrap().clone()
    }
    pub fn begin(&self, total: u64) {
        self.done.store(0, Relaxed);
        self.total.store(total, Relaxed);
    }
    pub fn add(&self, n: u64) {
        self.done.fetch_add(n, Relaxed);
    }
    pub fn set(&self, n: u64) {
        self.done.store(n, Relaxed);
    }
    /// 0 to 1, or None while nobody knows
    pub fn part(&self) -> Option<f32> {
        let total = self.total.load(Relaxed);
        (total > 0).then(|| (self.done.load(Relaxed) as f64 / total as f64).min(1.0) as f32)
    }
    pub fn stop(&self) {
        self.stop.store(true, Relaxed);
    }
    pub fn firm(&self, on: bool) {
        self.firm.store(on, Relaxed);
    }
    pub fn is_firm(&self) -> bool {
        self.firm.load(Relaxed)
    }
    pub fn check(&self) -> Result<()> {
        if self.stop.load(Relaxed) { Err(STOPPED.into()) } else { Ok(()) }
    }
}

pub struct Job<T> {
    pub title: String,
    pub progress: Arc<Progress>,
    answer: Arc<Mutex<Option<Result<T>>>>,
}

impl<T: Send + 'static> Job<T> {
    pub fn start(title: impl Into<String>, work: impl FnOnce(&Progress) -> Result<T> + Send + 'static) -> Self {
        let progress = Arc::new(Progress::default());
        let answer = Arc::new(Mutex::new(None));
        let (p, a) = (progress.clone(), answer.clone());
        std::thread::spawn(move || {
            let r = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| work(&p)))
                .unwrap_or_else(|_| Err("Something went wrong inside the installer. Please try again.".into()));
            *a.lock().unwrap() = Some(r);
        });
        Job { title: title.into(), progress, answer }
    }
    /// The result, once.
    pub fn finished(&self) -> Option<Result<T>> {
        self.answer.lock().unwrap().take()
    }
}
