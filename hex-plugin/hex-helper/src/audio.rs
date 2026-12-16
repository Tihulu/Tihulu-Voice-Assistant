// SPDX-License-Identifier: AGPL-3.0-only
use crate::{common::*, media, store};
use std::collections::{HashSet, VecDeque};
use std::sync::atomic::AtomicUsize;
use std::sync::mpsc;
pub fn is_media(p: &Path) -> bool {
    matches!(
        p.extension()
            .and_then(|s| s.to_str())
            .unwrap_or_default()
            .to_lowercase()
            .as_str(),
        "wav"
            | "mp3"
            | "ogg"
            | "opus"
            | "flac"
            | "mp4"
            | "m4a"
            | "mov"
            | "webm"
            | "mka"
            | "mkv"
            | "aiff"
            | "caf"
            | "aac"
    )
}
#[cfg(not(target_os = "linux"))]
pub use crate::portable_audio::devices;
#[cfg(target_os = "linux")]
fn pulse(args: &[&str]) -> Result<String> {
    output(Command::new("pactl").args(args), 5)
}
#[cfg(target_os = "linux")]
pub fn devices() -> V {
    let mut default = pulse(&["get-default-source"]).unwrap_or_default();
    let mut items = vec![];
    let mut monitors = vec![];
    let mut default_sink = None;
    if exe("parec").is_some() {
        let ls = pulse(&["--format=json", "list", "sources"])
            .ok()
            .and_then(|s| serde_json::from_str::<V>(&s).ok())
            .unwrap_or_else(|| {
                V::Array(
                    pulse(&["list", "short", "sources"])
                        .unwrap_or_default()
                        .lines()
                        .filter_map(|s| s.split_whitespace().nth(1))
                        .map(|n| json!({"name":n}))
                        .collect(),
                )
            });
        for r in ls.rows() {
            let n = r.s("name");
            if n.is_empty() || n.starts_with("auto_null") {
                continue;
            }
            let d = json!({"id":n,"name":r.req("description").unwrap_or(n)});
            if n.ends_with(".monitor") || r["properties"].s("device.class").contains("monitor") {
                monitors.push(d)
            } else {
                items.push(d)
            }
        }
    }
    if (items.is_empty() || monitors.is_empty()) && exe("pw-record").is_some() {
        if let Ok(ls) =
            output(&mut Command::new("pw-dump"), 5).and_then(|s| Ok(serde_json::from_str::<V>(&s)?))
        {
            let use_pw = items.is_empty();
            let use_sink = monitors.is_empty();
            for r in ls.rows() {
                let props = &r["info"]["props"];
                let n = props.s("node.name");
                if r["type"] == "PipeWire:Interface:Node"
                    && !n.is_empty()
                    && !n.starts_with("auto_null")
                {
                    let entry = json!({"id":format!("pw:{n}"),"name":props.req("node.description").unwrap_or(n)});
                    if use_pw && props["media.class"] == "Audio/Source" && !n.ends_with(".monitor")
                    {
                        items.push(entry)
                    } else if use_sink && props["media.class"] == "Audio/Sink" {
                        monitors.push(entry)
                    }
                }
                if use_pw || use_sink {
                    for d in r["metadata"].rows() {
                        if use_sink && d["key"] == "default.audio.sink" {
                            let spec = serde_json::from_str::<V>(d.s("value"))
                                .unwrap_or_else(|_| d["value"].clone());
                            default_sink = Some(format!("pw:{}", spec.s("name")));
                        }
                        if use_pw && d["key"] == "default.audio.source" {
                            let spec = serde_json::from_str::<V>(d.s("value"))
                                .unwrap_or_else(|_| d["value"].clone());
                            default = format!("pw:{}", spec.s("name"))
                        }
                    }
                }
            }
        }
    }
    if items.iter().all(|d| d["id"] != default) {
        default = if items.len() == 1 {
            items[0].s("id").to_owned()
        } else {
            String::new()
        }
    }
    let sink = default_sink.unwrap_or_else(|| {
        format!(
            "{}.monitor",
            pulse(&["get-default-sink"]).unwrap_or_default()
        )
    });
    let monitor = monitors
        .iter()
        .find(|r| r["id"] == sink)
        .or_else(|| {
            if monitors.len() == 1 {
                monitors.first()
            } else {
                None
            }
        })
        .map(|r| r.s("id"))
        .unwrap_or_default();
    let err = if items.is_empty() && monitors.is_empty() {
        "Check PipeWire, pulseaudio-utils and your audio devices."
    } else {
        ""
    };
    json!({"devices":items,"default":default,"monitors":monitors,"monitor":monitor,"error":err,"cli":media::hex().is_some(),"api":media::api().exists()})
}
fn capture_command(name: &str, monitor: bool) -> Result<Command> {
    #[cfg(not(target_os = "linux"))]
    let c = crate::portable_audio::input(name)?;
    #[cfg(not(target_os = "linux"))]
    let _ = monitor;
    #[cfg(target_os = "linux")]
    let c = if let Some(source) = name.strip_prefix("pw:") {
        let mut cmd = Command::new("pw-record");
        cmd.args([
            "--target",
            source,
            "--rate",
            "16000",
            "--channels",
            "1",
            "--format",
            "s16",
        ]);
        if monitor {
            cmd.args(["--properties", "{ stream.capture.sink = true }"]);
        }
        cmd.arg("-");
        cmd
    } else {
        let mut cmd = Command::new("parec");
        cmd.args([
            "--raw",
            "--rate=16000",
            "--format=s16le",
            "--channels=1",
            "--latency-msec=100",
            &format!("--device={name}"),
            "--stream-name=Jarvis Hex Helper",
        ]);
        cmd
    };

    Ok(c)
}
/// The browser can never choose a capture device. Revalidate the desktop
/// preference against the current list of output monitors on every new stream.
pub(crate) fn browser_monitor() -> Result<Command> {
    let cfg = store::prefs(&json!({}), false)?;
    let d = devices();
    let name = cfg.req("monitor").unwrap_or(d.s("monitor"));
    ensure!(
        !name.is_empty() && d["monitors"].rows().iter().any(|r| r["id"] == name),
        "No output monitor. Select an available system audio / loopback device in Hex Helper."
    );
    capture_command(name, true)
}
struct State {
    mode: &'static str,
    elapsed: i64,
    level: u32,
    lag: usize,
    silence: i64,
    partial: bool,
    draft: String,
    name: String,
    error: String,
    tail: VecDeque<u8>,
}
pub struct Job {
    id: String,
    cfg: V,
    owner: String,
    inputs: Vec<(String, bool)>,
    file: Option<PathBuf>,
    seconds: i64,
    state: Mutex<State>,
    writer: Mutex<store::Writer>,
    processes: Mutex<Vec<Managed>>,
    stop: AtomicBool,
    pause: AtomicBool,
    done: AtomicBool,
}
impl Job {
    fn snapshot(&self) -> V {
        let s = self.state.lock().unwrap();
        json!({"id":self.id,"state":s.mode,"elapsed":s.elapsed,"level":s.level,"lag":s.lag,"silence":s.silence,"partial":s.partial,"draft":s.draft,"backend":s.name,"error":s.error,"owner":self.owner,"buffer":self.seconds,"available":s.tail.len()/32,"input":self.cfg["input"],"delay":self.cfg["delay"]})
    }
    fn halt(&self) {
        for p in self.processes.lock().unwrap().iter_mut() {
            let _ = p.0.kill();
        }
    }
    fn control(&self, op: &str, label: &str) -> Result<V> {
        let mut st = self.state.lock().unwrap();
        ensure!(!self.done.load(SeqCst), "No active session");
        match op {
            "stop" => {
                st.mode = "finishing";
                self.stop.store(true, SeqCst)
            }
            "pause" if st.mode == "recording" => {
                st.mode = "pausing";
                self.pause.store(true, SeqCst)
            }
            "resume" if st.mode == "paused" => {
                st.mode = "starting";
                self.pause.store(false, SeqCst)
            }
            "mark" if matches!(st.mode, "paused" | "recording") => {
                let ms = st.elapsed;
                drop(st);
                let text = plain(label, 120);
                self.writer.lock().unwrap().add(
                    ms,
                    ms + 1,
                    if text.is_empty() { "Bookmark" } else { &text },
                    true,
                )?;
                return Ok(self.snapshot());
            }
            _ => bail!("Action unavailable"),
        };
        drop(st);
        if op != "resume" {
            self.halt()
        }
        Ok(self.snapshot())
    }
    fn clip(&self, a: &V) -> Result<V> {
        let sec = a.n("seconds");
        let st = self.state.lock().unwrap();
        ensure!(
            matches!(st.mode, "recording" | "paused")
                && (a["id"].is_null() || a["id"] == self.id)
                && sec >= 1
                && sec <= self.seconds
                && !st.tail.is_empty(),
            "Choose an active recording and enabled audio buffer"
        );
        let start = st.tail.len().saturating_sub(sec as usize * 32000);
        let pcm = st.tail.range(start..).copied().collect::<Vec<_>>();
        let end = st.elapsed;
        drop(st);
        let begin = (end - pcm.len() as i64 / 32).max(0);
        let (f, path) = store::tail_file(&self.writer.lock().unwrap().path, begin, end, "wav")?;
        media::wav(f, &pcm)?;
        Ok(json!({"path":path,"start":begin,"end":end,"samples":pcm.len()/2}))
    }
    fn run(self: Arc<Self>) {
        let result = self.execute();
        self.halt();
        self.processes.lock().unwrap().clear();
        let mut w = self.writer.lock().unwrap();
        let mut st = self.state.lock().unwrap();
        st.error = match result {
            Err(e) => plain(&format!("{e:#}"), 350),
            Ok(_) if w.count == 0 => "No speech detected".into(),
            _ => String::new(),
        };
        if let Err(e) = w.finish(&st.error, st.elapsed) {
            st.error = e.to_string()
        }
        st.level = 0;
        st.lag = 0;
        st.silence = 0;
        st.tail = VecDeque::new();
        st.draft.clear();
        st.mode = if st.error.is_empty() { "done" } else { "error" };
        self.done.store(true, SeqCst);
    }
    fn execute(self: &Arc<Self>) -> Result<()> {
        if let Some(path) = &self.file {
            if self.cfg["speech"] == "hex" {
                self.set_name("Hex CLI", false)?;
                let t = media::transcribe(path, &self.cfg, Some(&self.stop))?;
                self.writer.lock().unwrap().add(0, 1, &t, false)?;
                return Ok(());
            }
            let mut dec = media::Decoder::new(&self.cfg)?;
            self.set_name(&dec.name, false)?;
            let mut p = Managed(
                Command::new(exe("ffmpeg").context("Install FFmpeg to import audio")?)
                    .args(["-nostdin", "-loglevel", "error", "-i"])
                    .arg(path)
                    .args(["-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "pipe:1"])
                    .stdout(Stdio::piped())
                    .stderr(Stdio::null())
                    .process_group(0)
                    .spawn()
                    .context("Install ffmpeg for Media Center file import")?,
            );
            let mut pipe = p.0.stdout.take().unwrap();
            let mut at = 0;
            loop {
                ensure!(!self.stop.load(SeqCst), "Import cancelled");
                let mut pcm = vec![];
                pipe.by_ref().take(640000).read_to_end(&mut pcm)?;
                if pcm.is_empty() {
                    break;
                }
                let end = at + pcm.len() as i64 / 32;
                let before = dec.name.clone();
                let text = dec.decode(&pcm)?;
                if before != dec.name {
                    self.set_name(&dec.name, false)?;
                }
                self.writer.lock().unwrap().add(at, end, &text, false)?;
                at = end;
                self.state.lock().unwrap().elapsed = end;
            }
            ensure!(p.0.wait()?.success(), "Could not decode media");
            return Ok(());
        }
        while !self.stop.load(SeqCst) {
            let mut backend = Backend::new(self.clone())?;
            let capture = self.capture(&mut backend);
            self.halt();
            self.processes.lock().unwrap().clear();
            backend.finish()?;
            capture?;
            if self.stop.load(SeqCst) {
                break;
            }
            ensure!(self.pause.load(SeqCst), "Audio input disconnected");
            {
                let mut s = self.state.lock().unwrap();
                if !self.stop.load(SeqCst) {
                    s.mode = "paused"
                }
                s.level = 0;
                s.lag = 0;
            }
            while self.pause.load(SeqCst) && !self.stop.load(SeqCst) {
                thread::sleep(Duration::from_millis(25))
            }
        }
        Ok(())
    }
    fn set_name(&self, name: &str, partial: bool) -> Result<()> {
        let mut s = self.state.lock().unwrap();
        s.name = name.to_owned();
        s.partial = partial;
        drop(s);
        self.writer.lock().unwrap().backend(name)
    }
    fn capture(self: &Arc<Self>, backend: &mut Backend) -> Result<()> {
        let mut pipes = vec![];
        {
            let mut procs = self.processes.lock().unwrap();
            if self.stop.load(SeqCst) {
                return Ok(());
            }
            for (name, monitor) in &self.inputs {
                let mut c = capture_command(name, *monitor)?;
                let mut p = Managed(
                    c.process_group(0)
                        .stdin(Stdio::null())
                        .stdout(Stdio::piped())
                        .stderr(Stdio::null())
                        .spawn()?,
                );
                pipes.push(p.0.stdout.take().unwrap());
                procs.push(p);
            }
        }
        {
            let mut st = self.state.lock().unwrap();
            if !self.stop.load(SeqCst) {
                st.mode = "recording"
            }
        }
        let (tx, rx) = mpsc::sync_channel::<Vec<u8>>(600);
        let pending = Arc::new(AtomicUsize::new(0));
        let n = pending.clone();
        let j = self.clone();
        let reader = thread::spawn(move || -> Result<()> {
            loop {
                let mut block = vec![];
                for p in &mut pipes {
                    let mut buf = Vec::with_capacity(6400);
                    p.take(6400).read_to_end(&mut buf)?;
                    buf.truncate(buf.len() / 2 * 2);
                    if buf.is_empty() && !j.stop.load(SeqCst) && !j.pause.load(SeqCst) {
                        bail!("Audio input disconnected");
                    }
                    if block.is_empty() {
                        block = buf
                    } else {
                        mix(&mut block, &buf)
                    }
                }
                if block.is_empty() {
                    ensure!(
                        j.pause.load(SeqCst) || j.stop.load(SeqCst),
                        "Audio input disconnected"
                    );
                    return Ok(());
                }
                let pk = peak(&block);
                let ms = block.len() as i64 / 32;
                {
                    let mut s = j.state.lock().unwrap();
                    s.elapsed += ms;
                    s.level = (((pk as f32 / 32768.).sqrt() * 125.) as u32).min(100);
                    s.silence = if pk < 160 { s.silence + ms } else { 0 };
                    if j.seconds > 0 {
                        s.tail.extend(block.iter().copied());
                        let extra = s.tail.len().saturating_sub(j.seconds as usize * 32000);
                        s.tail.drain(..extra);
                    }
                }
                n.fetch_add(1, SeqCst);
                tx.try_send(block)
                    .map_err(|_| anyhow!("Two minutes behind. Choose a faster speech model."))?;
            }
        });
        loop {
            match rx.recv_timeout(Duration::from_secs(8)) {
                Ok(pcm) => {
                    self.state.lock().unwrap().lag =
                        pending.fetch_sub(1, SeqCst).saturating_sub(1) / 5;
                    backend.send(&pcm)?
                }
                Err(mpsc::RecvTimeoutError::Disconnected) => break,
                Err(_) => {
                    self.halt();
                    bail!("Audio input timed out")
                }
            }
        }
        reader.join().map_err(|_| anyhow!("Audio reader failed"))?
    }
}
fn peak(p: &[u8]) -> u16 {
    p.chunks_exact(2)
        .map(|p| i16::from_le_bytes([p[0], p[1]]).unsigned_abs())
        .max()
        .unwrap_or(0)
}
fn mix(a: &mut [u8], b: &[u8]) {
    for (x, y) in a.chunks_exact_mut(2).zip(b.chunks_exact(2)) {
        let avg =
            (i16::from_le_bytes([x[0], x[1]]) as i32 + i16::from_le_bytes([y[0], y[1]]) as i32) / 2;
        x.copy_from_slice(&(avg as i16).to_le_bytes())
    }
}
#[derive(Default)]
pub struct Engine(Mutex<Option<Arc<Job>>>);
impl Engine {
    pub fn status(&self) -> V {
        self.0
            .lock()
            .unwrap()
            .as_ref()
            .map(|j| j.snapshot())
            .unwrap_or(json!({"state":"idle"}))
    }
    pub fn control(&self, op: &str, a: &V) -> Result<V> {
        let j = self
            .0
            .lock()
            .unwrap()
            .clone()
            .context("No active session")?;
        if op == "clip" {
            j.clip(a)
        } else {
            j.control(op, a.s("label"))
        }
    }
    pub fn forget(&self, id: &str) -> Result<V> {
        let mut job = self.0.lock().unwrap();
        let c = store::db(false)?;
        ensure!(
            c.execute("DELETE FROM sessions WHERE id=? AND state!='active'", [id])? > 0,
            "Finish the recording first"
        );
        if job.as_ref().is_some_and(|j| j.id == id) {
            *job = None
        }
        Ok(json!({}))
    }
    pub fn start(&self, a: &V) -> Result<V> {
        let mut current = self.0.lock().unwrap();
        ensure!(
            current.as_ref().is_none_or(|j| j.done.load(SeqCst)),
            "A session is already running"
        );
        let mut cfg = store::prefs(&a["settings"], false)?;
        let file = if a.s("file").is_empty() {
            None
        } else {
            Some(expand(a.s("file")).canonicalize()?)
        };
        let mut inputs = vec![];
        let mut seconds = a
            .get("buffer")
            .unwrap_or(&json!(0))
            .as_i64()
            .context("Invalid buffer")?;
        ensure!(
            matches!(seconds, 0 | 30 | 60 | 120 | 300),
            "Invalid buffer size"
        );
        if let Some(path) = &file {
            ensure!(path.is_file() && is_media(path), "Choose local media");
            seconds = 0;
            if a["settings"].s("title").is_empty() {
                cfg["title"] = json!(plain(
                    &path.file_stem().unwrap_or_default().to_string_lossy(),
                    90
                ))
            }
        } else {
            let d = devices();
            if cfg["input"] != "system" {
                let id = cfg.req("device").unwrap_or(d.s("default"));
                ensure!(
                    d["devices"].rows().iter().any(|r| r["id"] == id),
                    "Choose a microphone in Input"
                );
                inputs.push((id.to_owned(), false))
            }
            if cfg["input"] != "mic" {
                let id = cfg.req("monitor").unwrap_or(d.s("monitor"));
                ensure!(
                    d["monitors"].rows().iter().any(|r| r["id"] == id),
                    "Choose an available system audio monitor or loopback input."
                );
                inputs.push((id.to_owned(), true))
            }
        }
        if cfg["speech"] == "hex" && (file.is_some() || !media::api().is_file()) {
            media::require_hex()?;
        }
        let writer = store::Writer::start(&cfg, file.is_some())?;
        let st = State {
            mode: if file.is_some() {
                "importing"
            } else {
                "starting"
            },
            elapsed: 0,
            level: 0,
            lag: 0,
            silence: 0,
            partial: false,
            draft: String::new(),
            name: String::new(),
            error: String::new(),
            tail: VecDeque::new(),
        };
        let job = Arc::new(Job {
            id: writer.id.clone(),
            cfg,
            owner: if a.yes("ui") { "ui" } else { "cli" }.into(),
            inputs,
            file,
            seconds,
            state: Mutex::new(st),
            writer: Mutex::new(writer),
            processes: Mutex::new(vec![]),
            stop: AtomicBool::new(false),
            pause: AtomicBool::new(false),
            done: AtomicBool::new(false),
        });
        *current = Some(job.clone());
        let r = job.snapshot();
        thread::spawn(move || job.run());
        Ok(r)
    }
    pub fn active(&self) -> bool {
        self.0
            .lock()
            .unwrap()
            .as_ref()
            .is_some_and(|j| !j.done.load(SeqCst))
    }
}

enum Backend {
    Stream(Feed),
    Clips {
        dec: media::Decoder,
        job: Arc<Job>,
        start: i64,
        buf: Vec<u8>,
        quiet: usize,
    },
}
impl Backend {
    fn new(job: Arc<Job>) -> Result<Self> {
        let cfg = &job.cfg;
        let start = job.state.lock().unwrap().elapsed;
        if cfg["speech"] == "hex"
            && cfg["mode"] != "clips"
            && cfg.s("stt").is_empty()
            && cfg.s("language").is_empty()
        {
            match Feed::open(job.clone(), start) {
                Ok(f) => return Ok(Self::Stream(f)),
                Err(e) if cfg["mode"] == "stream" || e.to_string().contains("stream-busy") => {
                    bail!("Hex stream unavailable. {e}")
                }
                _ => {}
            }
        }
        let dec = media::Decoder::new(cfg)?;
        job.set_name(&dec.name, false)?;
        Ok(Self::Clips {
            dec,
            job,
            start,
            buf: vec![],
            quiet: 0,
        })
    }
    fn send(&mut self, pcm: &[u8]) -> Result<()> {
        match self {
            Self::Stream(f) => {
                if let Ok(r) = f.end.try_recv() {
                    r?;
                    bail!("Hex stream ended early")
                }
                f.http.post("/audio", pcm, 8)?;
            }
            Self::Clips {
                buf, quiet, job, ..
            } => {
                buf.extend_from_slice(pcm);
                *quiet = if peak(pcm) < 420 {
                    *quiet + pcm.len()
                } else {
                    0
                };
                let width = job.cfg.n("chunk") as usize * 32000;
                if buf.len() >= width || (buf.len() >= width.min(64000) && *quiet >= 12800) {
                    self.flush()?
                }
            }
        }
        Ok(())
    }
    fn flush(&mut self) -> Result<()> {
        if let Self::Clips {
            buf,
            quiet,
            job,
            dec,
            start,
        } = self
        {
            let before = dec.name.clone();
            let text = dec.decode(buf)?;
            if before != dec.name {
                job.set_name(&dec.name, false)?;
            }
            let end = *start + buf.len() as i64 / 32;
            job.writer.lock().unwrap().add(*start, end, &text, false)?;
            *start = end;
            buf.clear();
            *quiet = 0;
        }
        Ok(())
    }
    fn finish(&mut self) -> Result<()> {
        if let Self::Stream(f) = self {
            f.finish()
        } else {
            self.flush()
        }
    }
}
#[derive(Clone)]
struct Http {
    base: String,
    token: String,
    owner: String,
}
impl Http {
    fn req(&self, method: &str, suffix: &str, secs: u64) -> ureq::Request {
        let mut r = agent(secs)
            .request(method, &format!("{}{suffix}", self.base))
            .set("Authorization", &format!("Bearer {}", self.token));
        if !self.owner.is_empty() {
            r = r.set("X-Hex-Stream-Token", &self.owner)
        }
        r
    }
    fn post(&self, path: &str, data: &[u8], secs: u64) -> Result<V> {
        let result = self
            .req("POST", path, secs)
            .set(
                "Content-Type",
                if path == "/streams" {
                    "application/json"
                } else {
                    "application/octet-stream"
                },
            )
            .send_bytes(data);
        match result {
            Ok(r) => read_response(r),
            Err(ureq::Error::Status(n, r)) => bail!(
                "Hex HTTP {n} {}",
                read_response(r).unwrap_or_default().s("code")
            ),
            _ => bail!("Cannot reach Hex"),
        }
    }
}
struct Segments {
    job: Arc<Job>,
    offset: i64,
    seen: HashSet<i64>,
    closed: bool,
}
impl Segments {
    fn commit(&mut self, s: &V) -> Result<()> {
        let k = s["segment"].as_i64().context("Missing segment number")?;
        if !self.closed && self.seen.insert(k) {
            let a = self.offset + s.n("startMs").clamp(0, 604800000);
            let b = self.offset + s.n("endMs").clamp(0, 604800000);
            self.job
                .writer
                .lock()
                .unwrap()
                .add(a, b, s.s("text"), false)?;
            self.job.state.lock().unwrap().draft.clear()
        }
        Ok(())
    }
}
struct Feed {
    http: Http,
    segments: Arc<Mutex<Segments>>,
    end: mpsc::Receiver<Result<()>>,
}
impl Feed {
    fn open(job: Arc<Job>, offset: i64) -> Result<Self> {
        let info = read_json(&media::api())?;
        let mut http = Http {
            base: format!("http://127.0.0.1:{}", port(&info)?),
            token: check_key(info.req("token")?)?.into(),
            owner: String::new(),
        };
        let hello = http.post(
            "/streams",
            br#"{"sampleFormat":"s16le","sampleRate":16000}"#,
            7,
        )?;
        http.base.push_str(&format!(
            "/streams/{}",
            hello["id"].as_u64().context("Missing stream ID")?
        ));
        http.owner = check_key(hello.req("ownerToken")?)?.into();
        job.set_name(
            &format!(
                "Hex · {} · {}",
                hello.s("model"),
                hello.req("language").unwrap_or("auto")
            ),
            hello.yes("partials"),
        )?;
        let segments = Arc::new(Mutex::new(Segments {
            job,
            offset,
            seen: HashSet::new(),
            closed: false,
        }));
        let seg = segments.clone();
        let h = http.clone();
        let (tx, end) = mpsc::channel();
        thread::spawn(move || {
            let _ = tx.send(Self::read(h, seg));
        });
        Ok(Self {
            http,
            segments,
            end,
        })
    }
    fn read(h: Http, seg: Arc<Mutex<Segments>>) -> Result<()> {
        let res = h
            .req("GET", "/events", 90)
            .call()
            .map_err(|_| anyhow!("Cannot open Hex live events"))?;
        for line in BufReader::new(res.into_reader()).lines() {
            let line = line?;
            let Some(payload) = line.strip_prefix("data:") else {
                continue;
            };
            let e: V = serde_json::from_str(payload)?;
            let mut s = seg.lock().unwrap();
            if s.closed {
                return Ok(());
            }
            match e.s("type") {
                "partial" => {
                    s.job.state.lock().unwrap().draft =
                        format!("{}{}", e.s("stable"), e.s("tentative"))
                }
                "segment" => s.commit(&e)?,
                "final" => {
                    for part in e["segments"].rows() {
                        s.commit(part)?
                    }
                    return Ok(());
                }
                "error" | "cancelled" => bail!("Hex stream error {}", e.s("code")),
                _ => {}
            }
        }
        bail!("Hex disconnected")
    }
    fn finish(&mut self) -> Result<()> {
        let reply = self.http.post("/finish", &[], 130)?;
        let reader = self.end.recv_timeout(Duration::from_secs(2));
        let mut s = self.segments.lock().unwrap();
        for part in reply["segments"].rows() {
            s.commit(part)?
        }
        s.closed = true;
        if let Ok(result) = reader {
            result?
        }
        Ok(())
    }
}
impl Drop for Feed {
    fn drop(&mut self) {
        let mut s = self.segments.lock().unwrap();
        if !s.closed {
            s.closed = true;
            drop(s);
            let _ = self.http.post("/cancel", &[], 2);
        }
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn audio_mix() {
        let mut a = i16::MAX.to_le_bytes();
        mix(&mut a, &i16::MAX.to_le_bytes());
        assert_eq!(peak(&a), 32767);
        mix(&mut a, &(-32767i16).to_le_bytes());
        assert_eq!(peak(&a), 0)
    }
}
