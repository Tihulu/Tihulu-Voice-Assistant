// SPDX-License-Identifier: AGPL-3.0-only
//! A narrowly scoped transport for installed extensions whose browser cannot launch
//! the native host. Shares the existing loopback listener, never the desktop API key.
use crate::{
    browser::{self, Output},
    common::*,
    monitor::Monitor,
    registration::{BRAVE, FIREFOX},
    store, subtitles,
};
use std::collections::HashMap;
use std::sync::mpsc::{self, Receiver, SyncSender};

const MAX_SESSIONS: usize = 4;
// An active port polls at most every 2.2 s, even while recognition is slow.
// Bound abandoned sessions if the browser dies before delivering close.
const TTL: Duration = Duration::from_secs(12);
const CLEANUP: Duration = Duration::from_secs(3);
struct Pair {
    file: PathBuf,
    auth: String,
    proof: String,
    firefox: bool,
}
fn same(a: &str, b: &str) -> bool {
    a.len() == b.len() && a.bytes().zip(b.bytes()).fold(0u8, |d, (a, b)| d | (a ^ b)) == 0
}
impl Pair {
    fn publish(dir: PathBuf, port: u16, firefox: bool) -> Result<Self> {
        let file = dir.join("desktop.json");
        ensure!(
            !dir.is_symlink() && !file.is_symlink(),
            "Unsafe extension path"
        );
        let manifest = read_json(&dir.join("manifest.json"))?;
        #[cfg(not(target_os = "linux"))]
        let expected = crate::registration::manifest(firefox)?;
        #[cfg(target_os = "linux")]
        let expected: V = if dir == crate::registration::flatpak_dir() {
            crate::registration::flatpak_manifest()?
        } else {
            serde_json::from_str(if firefox {
                include_str!("../extension/firefox.json")
            } else {
                include_str!("../extension/brave.json")
            })?
        };
        ensure!(
            manifest == expected
                && (!firefox || manifest["browser_specific_settings"]["gecko"]["id"] == FIREFOX),
            "Extension version mismatch"
        );
        if file.exists() {
            ensure!(
                read_json(&file)?.s("service") == "hex-helper-captions",
                "Unrelated file"
            )
        }
        let key = token();
        let proof = token();
        atomic(
            &file,
            &serde_json::to_vec(
                &json!({"service":"hex-helper-captions","version":VERSION,"port":port,"key":key,"proof":proof}),
            )?,
        )?;
        Ok(Self {
            file,
            auth: format!("Hex-Captions {key}"),
            proof,
            firefox,
        })
    }
    fn allows(&self, origin: Option<&str>, auth: &str) -> bool {
        if !same(auth, &self.auth) {
            return false;
        }
        // Some extension contexts omit Origin. Any supplied web origin is rejected.
        origin.is_none_or(|value| {
            if self.firefox {
                value.strip_prefix("moz-extension://").is_some_and(|id| {
                    id.len() == 36 && id.bytes().all(|b| b.is_ascii_hexdigit() || b == b'-')
                })
            } else {
                value == format!("chrome-extension://{BRAVE}")
            }
        })
    }
}
impl Drop for Pair {
    fn drop(&mut self) {
        if read_json(&self.file).is_ok_and(|v| same(v.s("proof"), &self.proof)) {
            let _ = fs::remove_file(&self.file);
        }
    }
}

struct Tab {
    updated: Instant,
    owner: usize,
    input: SyncSender<V>,
    output: Arc<Mutex<Receiver<V>>>,
    cancelled: Arc<AtomicBool>,
    finished: Receiver<()>,
    monitor: Option<Monitor>,
}
impl Drop for Tab {
    fn drop(&mut self) {
        self.cancelled.store(true, SeqCst)
    }
}

pub struct Link {
    pairs: Vec<Pair>,
    permits: Mutex<HashMap<usize, (String, Instant)>>,
    tabs: Mutex<HashMap<String, Tab>>,
}
impl Link {
    pub fn new(port: u16) -> Self {
        let base = data().join("browser");
        let mut pairs = Vec::new();
        if !base.is_symlink()
            && base.join(".hex-helper").is_file()
            && base.join(".desktop-link").is_file()
            && env::var_os("HEX_HELPER_DISABLE_DESKTOP_LINK").is_none()
        {
            if crate::registration::flatpak_installed() {
                match Pair::publish(crate::registration::flatpak_dir(), port, false) {
                    Ok(pair) => pairs.push(pair),
                    Err(e) => eprintln!(
                        "Flatpak desktop link unavailable. {}",
                        plain(&e.to_string(), 140)
                    ),
                }
            }
            for family in ["brave", "firefox"] {
                match Pair::publish(base.join(family), port, family == "firefox") {
                    Ok(p) => pairs.push(p),
                    Err(e) => eprintln!(
                        "Desktop link for {family} unavailable. {}",
                        plain(&e.to_string(), 140)
                    ),
                }
            }
        }
        Self {
            pairs,
            permits: Mutex::new(HashMap::new()),
            tabs: Mutex::new(HashMap::new()),
        }
    }
    pub fn authorize(&self, origin: Option<&str>, auth: &str) -> Option<usize> {
        self.pairs.iter().position(|p| p.allows(origin, auth))
    }
    pub fn active(&self) -> bool {
        self.session_count() > 0
    }
    pub fn session_count(&self) -> usize {
        let mut tabs = self.tabs.lock().unwrap();
        tabs.retain(|_, tab| tab.updated.elapsed() < TTL);
        tabs.len()
    }
    pub fn close(&self) {
        self.permits.lock().unwrap().clear();
        let tabs = std::mem::take(&mut *self.tabs.lock().unwrap());
        for tab in tabs.values() {
            tab.cancelled.store(true, SeqCst);
        }
        let start = Instant::now();
        for tab in tabs.into_values() {
            let _ = tab.finished.recv_timeout(CLEANUP.saturating_sub(start.elapsed()));
        }
    }
    fn open(&self, owner: usize, v: &V) -> Result<V> {
        let (tx, output) = mpsc::sync_channel(64);
        let out = Output::Desktop(tx);
        let (input, jobs) = mpsc::sync_channel(4);
        let (finished_tx, finished) = mpsc::channel();
        let sid = token();
        let mut decoder = None;
        let is_monitor = v.s("input") == "monitor";
        let mut start = v.clone();
        if is_monitor {
            let code = v
                .req("permit")
                .context("Allow computer audio in the extension first")?;
            let mut grants = self.permits.lock().unwrap();
            ensure!(
                grants.get(&owner).is_some_and(|(key, time)| time.elapsed()
                    < Duration::from_secs(10)
                    && same(key, code)),
                "Audio permission expired"
            );
            grants.remove(&owner);
            start["input"] = json!("video");
        }
        let mut info = browser::handle(&start, &mut decoder, &out)?;
        let cancelled = decoder.as_ref().context("Missing caption decoder")?.cancellation();
        let stop = cancelled.clone();
        let monitor = is_monitor.then(|| Monitor::new(stop.clone()));
        info["id"] = json!(v.n("id"));
        let mut tabs = self.tabs.lock().unwrap();
        ensure!(
            tabs.len() < MAX_SESSIONS,
            "Too many active caption sessions"
        );
        let capture = monitor.clone().map(|m| m.run(input.clone(), out.clone()));
        tabs.insert(
            sid.clone(),
            Tab {
                owner,
                input,
                output: Arc::new(Mutex::new(output)),
                updated: Instant::now(),
                cancelled,
                finished,
                monitor: monitor.clone(),
            },
        );
        // Decoding may take longer than an extension service worker's fetch timeout.
        // Send results and translation updates through the same bounded queue.
        thread::spawn(move || {
            while !stop.load(SeqCst) {
                let job = match jobs.recv_timeout(Duration::from_millis(50)) {
                    Ok(job) => job,
                    Err(mpsc::RecvTimeoutError::Disconnected) => break,
                    Err(mpsc::RecvTimeoutError::Timeout) => continue,
                };
                if stop.load(SeqCst) {
                    break;
                }
                if monitor
                    .as_ref()
                    .is_some_and(|m| !m.current(&job) || m.millis() - job.n("captured") > 6000)
                {
                    continue;
                }
                let mut answer = browser::handle(&job, &mut decoder, &out)
                    .unwrap_or_else(|e| json!({"error":plain(&e.to_string(),350)}));
                if let Some(m) = &monitor {
                    if !m.current(&job) {
                        continue;
                    }
                    answer["event"] = json!("system");
                    answer["epoch"] = job["epoch"].clone();
                    answer["lag"] = json!(m.millis() - job.n("captured"));
                }
                answer["id"] = json!(job.n("id"));
                if stop.load(SeqCst) || out.send(&answer).is_err() {
                    break;
                }
                if let Some(session) = &mut decoder {
                    if session.enqueue(&answer).is_err() {
                        break;
                    }
                }
            }
            stop.store(true, SeqCst);
            drop(decoder);
            if let Some(task) = capture {
                let _ = task.join();
            }
            let _ = finished_tx.send(());
        });
        Ok(json!({"session":sid,"frames":[info]}))
    }
    pub fn post(&self, owner: usize, v: &V) -> Result<V> {
        let op = v.req("op")?;
        match op {
            "hello" => {
                let cfg = store::prefs(&json!({}), false)?;
                return Ok(
                    json!({"proof":self.pairs[owner].proof,"info":subtitles::capabilities(&cfg)}),
                );
            }
            "save" => {
                let mut saved = crate::server::archive(v)?;
                saved["id"] = json!(v.n("id"));
                return Ok(json!({"frames":[saved]}));
            }
            "permit" => {
                let key = token();
                self.permits
                    .lock()
                    .unwrap()
                    .insert(owner, (key.clone(), Instant::now()));
                return Ok(json!({"permit":key}));
            }
            "start" => return self.open(owner, v),
            "pcm" | "cue" | "pulse" | "poll" | "close" => (),
            _ => bail!("Unknown caption operation"),
        }
        let id = v.req("session")?;
        let mut tabs = self.tabs.lock().unwrap();
        let tab = tabs
            .get_mut(id)
            .filter(|tab| tab.owner == owner && tab.updated.elapsed() < TTL)
            .context("Caption session expired")?;
        tab.updated = Instant::now();
        if op == "close" {
            // Remove only this owner's session. Never wait for a decoder while
            // holding the table lock (other tabs must be able to keep playing).
            let tab = tabs.remove(id).unwrap();
            drop(tabs);
            tab.cancelled.store(true, SeqCst);
            tab.finished.recv_timeout(CLEANUP).context("Caption cleanup still pending")?;
            return Ok(json!({"frames":[],"closed":true}));
        }
        if op == "pulse" {
            tab.monitor
                .as_ref()
                .context("Start computer audio first")?
                .pulse(v)?;
            return Ok(json!({"frames":[{"id":v.n("id"),"ok":true}]}));
        }
        if op == "pcm" || op == "cue" {
            ensure!(
                tab.monitor.is_none(),
                "This session only accepts playback signals"
            );
            tab.input
                .try_send(v.clone())
                .map_err(|_| anyhow!("Speech engine queue is full or closed"))?;
            return Ok(json!({"frames":[]}));
        }
        let rx = tab.output.clone();
        drop(tabs);
        let receiver = rx
            .try_lock()
            .map_err(|_| anyhow!("Already waiting for captions"))?;
        let frames = match receiver.recv_timeout(Duration::from_millis(2200)) {
            Ok(first) => std::iter::once(first)
                .chain(receiver.try_iter().take(15))
                .collect::<Vec<_>>(),
            Err(mpsc::RecvTimeoutError::Timeout) => vec![],
            Err(_) => bail!("The caption session ended"),
        };
        Ok(json!({"frames":frames}))
    }
}
