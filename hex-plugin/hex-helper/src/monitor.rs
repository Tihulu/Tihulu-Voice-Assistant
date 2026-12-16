// SPDX-License-Identifier: AGPL-3.0-only
//! Short-lived output-only capture. Background polling never renews the lease.
//! A separate controller owns the child so a slow decoder cannot keep it alive.
use crate::{audio, browser::Output, common::*};
use base64::engine::general_purpose::STANDARD;
use std::sync::mpsc::SyncSender;

const LEASE: Duration = Duration::from_secs(4);
const BLOCK: usize = 3 * 32000;
struct State {
    last: Instant,
    epoch: i64,
    playing: bool,
}
#[derive(Clone)]
pub struct Monitor {
    state: Arc<Mutex<State>>,
    start: Instant,
    stop: Arc<AtomicBool>,
}
impl Monitor {
    pub fn new(stop: Arc<AtomicBool>) -> Self {
        let start = Instant::now();
        Self {
            start,
            stop,
            state: Arc::new(Mutex::new(State {
                last: start,
                epoch: 0,
                playing: false,
            })),
        }
    }
    pub fn pulse(&self, v: &V) -> Result<()> {
        let mut st = self.state.lock().unwrap();
        ensure!(
            !self.stop.load(SeqCst) && st.last.elapsed() < LEASE,
            "Audio permission expired"
        );
        let epoch = v.n("epoch");
        let playing = v["playing"].as_bool().context("Missing playback state")?;
        ensure!(
            epoch > st.epoch || (epoch > 0 && epoch == st.epoch && st.playing == playing),
            "Stale playback signal"
        );
        st.epoch = epoch;
        st.playing = playing;
        st.last = Instant::now();
        Ok(())
    }
    fn epoch(&self) -> Option<i64> {
        let st = self.state.lock().unwrap();
        if self.stop.load(SeqCst) || st.last.elapsed() >= LEASE {
            None
        } else {
            Some(if st.playing { st.epoch } else { 0 })
        }
    }
    pub fn current(&self, job: &V) -> bool {
        job.n("epoch") > 0 && self.epoch() == Some(job.n("epoch"))
    }
    pub fn millis(&self) -> i64 {
        self.start.elapsed().as_millis() as i64
    }
    pub fn run(self, jobs: SyncSender<V>, out: Output) -> thread::JoinHandle<()> {
        thread::spawn(move || {
            let result = self.capture(jobs, &out);
            if !self.stop.swap(true, SeqCst) {
                let reason = result
                    .err()
                    .map(|e| plain(&e.to_string(), 220))
                    .unwrap_or_else(|| "Audio permission expired".into());
                let _ = out.send(&json!({"error":reason}));
            }
        })
    }
    fn capture(&self, jobs: SyncSender<V>, out: &Output) -> Result<()> {
        while let Some(epoch) = self.epoch() {
            if epoch == 0 {
                thread::sleep(Duration::from_millis(50));
                continue;
            }
            let mut command = audio::browser_monitor()?;
            if self.epoch() != Some(epoch) {
                continue;
            }
            let mut child = Managed(
                owned_child(&mut command)
                    .stdin(Stdio::null())
                    .stdout(Stdio::piped())
                    .stderr(Stdio::null())
                    .spawn()
                    .context("Could not open system audio")?,
            );
            let mut pipe = child.0.stdout.take().context("Missing audio pipe")?;
            let lease = self.clone();
            let tx = jobs.clone();
            let events = out.clone();
            let reader = thread::spawn(move || {
                let mut pcm = vec![0u8; BLOCK];
                while lease.epoch() == Some(epoch) && pipe.read_exact(&mut pcm).is_ok() {
                    if lease.epoch() != Some(epoch) {
                        break;
                    }
                    let now = lease.millis();
                    // Drop excess chunks on a slow machine. No raw audio leaves the engine.
                    let silent = !pcm
                        .chunks_exact(2)
                        .any(|s| i16::from_le_bytes([s[0], s[1]]).unsigned_abs() > 12);
                    // Report activity independently of ASR, even during cold model startup.
                    let id = -(now + 1);
                    let dropped = !silent
                        && tx
                            .try_send(json!({
                                "op":"pcm", "id":id, "epoch":epoch, "captured":now,
                                "data":STANDARD.encode(&pcm)
                            }))
                            .is_err();
                    if events
                        .send(&json!({"event":"signal","id":id,"epoch":epoch,
                        "silent":silent,"dropped":dropped}))
                        .is_err()
                    {
                        break;
                    }
                }
            });
            while self.epoch() == Some(epoch) && !reader.is_finished() {
                thread::sleep(Duration::from_millis(50))
            }
            child.stop();
            let _ = reader.join();
            if self.epoch() == Some(epoch) {
                bail!("System audio disconnected. Check the output device.")
            }
        }
        Ok(())
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn permission_only_covers_current_playback() {
        let m = Monitor::new(Arc::new(AtomicBool::new(false)));
        assert_eq!(m.epoch(), Some(0));
        let p = json!({"playing":true,"epoch":1});
        m.pulse(&p).unwrap();
        assert!(m.current(&p));
        m.pulse(&json!({"playing":false,"epoch":2})).unwrap();
        assert!(!m.current(&p));
        assert!(m.pulse(&p).is_err());
        m.state.lock().unwrap().last = Instant::now() - LEASE;
        assert!(m.pulse(&json!({"playing":true,"epoch":3})).is_err());
        assert_eq!(m.epoch(), None);
    }
}
