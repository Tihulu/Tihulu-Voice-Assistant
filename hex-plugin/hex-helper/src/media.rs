// SPDX-License-Identifier: AGPL-3.0-only
//! Read-only Media Center model discovery. Never execute a path received from a web page.
use crate::{accelerator, common::*};
use base64::engine::general_purpose::STANDARD;
pub fn hex() -> Option<PathBuf> {
    exe("hex").or_else(|| {
        [".local/bin/hex", ".local/share/hex/bin/hex"]
            .iter()
            .map(|p| home().join(p))
            .find(|p| executable(p))
    })
}
pub fn api() -> PathBuf {
    share().join("hex/local-api.json")
}
pub fn require_hex() -> Result<PathBuf> {
    hex().context("Install Hex and load a speech model, or select Media Center.")
}
pub fn wav(mut f: impl Write, data: &[u8]) -> Result<()> {
    ensure!(
        data.len() % 2 == 0 && data.len() < u32::MAX as usize - 36,
        "Invalid audio"
    );
    f.write_all(b"RIFF")?;
    f.write_all(&(36 + data.len() as u32).to_le_bytes())?;
    f.write_all(b"WAVEfmt ")?;
    for i in [16u32, 0x10001, 16000, 32000, 0x100002] {
        f.write_all(&i.to_le_bytes())?
    }
    f.write_all(b"data")?;
    f.write_all(&(data.len() as u32).to_le_bytes())?;
    f.write_all(data)?;
    Ok(())
}
pub fn transcribe(path: &Path, cfg: &V, cancel: Option<&AtomicBool>) -> Result<String> {
    transcribe_with_timeout(path, cfg, cancel, if cancel.is_some() { 7200 } else { 120 })
}
fn transcribe_with_timeout(
    path: &Path,
    cfg: &V,
    cancel: Option<&AtomicBool>,
    timeout: u64,
) -> Result<String> {
    let mut c = Command::new(require_hex()?);
    c.arg("transcribe").arg(path);
    for (flag, k) in [("--model", "stt"), ("--language", "language")] {
        if let Ok(v) = cfg.req(k) {
            c.args([flag, v]);
        }
    }
    let (code, s, e) = command(&mut c, timeout, cancel)?;
    if code == 4 {
        return Ok(String::new());
    }
    ensure!(code == 0, "Hex failed. {}", plain(&e, 240));
    Ok(s)
}
pub fn gpu() -> V {
    let smi = exe("nvidia-smi").unwrap_or_else(|| {
        if cfg!(target_os = "linux") {
            PathBuf::from("/usr/bin/nvidia-smi")
        } else {
            PathBuf::from("nvidia-smi")
        }
    });
    let info = output(
        Command::new(smi).args([
            "--query-gpu=name,memory.free,memory.total",
            "--format=csv,noheader",
        ]),
        4,
    )
    .unwrap_or_default();
    let adapters = accelerator::adapters();
    let mut labels = adapters.clone();
    if !info.is_empty() {
        labels.retain(|d| !d.contains("NVIDIA"));
        labels.push(plain(&info, 240));
    }
    json!({"platform":env::consts::OS,"arch":env::consts::ARCH,"adapters":adapters,"nvidia":!info.is_empty(),"description":labels.join(" · ")})
}
pub(crate) fn root() -> PathBuf {
    env::var_os("TIHULU_ASSET_HOME")
        .map(PathBuf::from)
        .filter(|p| p.is_absolute())
        .unwrap_or_else(home)
}
// Keep each Media Center configuration, managed runtime and model directory
// together. A preview process can have its own HOME and a custom model_dir.
pub(crate) fn profiles() -> Vec<(PathBuf, V)> {
    let mut profiles = vec![];
    for h in [
        root(),
        home(),
        home().join(".local/opt/tihulu-media-stable/preview-home"),
    ] {
        if profiles.iter().any(|(old, _)| *old == h)
            || !h.is_absolute()
            || (h != home() && (!h.is_dir() || h.is_symlink()))
        {
            continue;
        }
        let mut cfg =
            read_json(&h.join(".config/tihulu-tv-center/ai-settings.json")).unwrap_or_default();
        if !cfg.is_object() {
            cfg = json!({});
        }
        for key in ["model_dir", "model_path"] {
            if let Some(rel) = cfg.s(key).strip_prefix("~/") {
                cfg[key] = json!(h.join(rel))
            }
        }
        let dir = PathBuf::from(cfg.s("model_dir"));
        if !dir.is_absolute() || dir.parent().is_none() || dir == h || dir == home() {
            cfg["model_dir"] = json!(h.join(".local/share/tihulu-tv-center"));
        }
        profiles.push((h, cfg))
    }
    profiles
}
fn cuda_root(h: &Path) -> PathBuf {
    h.join(".local/share/tihulu-tv-center/cuda-faster-whisper")
}
fn cuda_ready(h: &Path) -> bool {
    let rt = cuda_root(h);
    rt.join(".tihulu-owned-faster-whisper-cuda").is_file()
        && executable(&rt.join("bin/python3"))
        && package().is_some()
}
fn turbo(cfg: &V) -> PathBuf {
    PathBuf::from(cfg.s("model_dir")).join("faster-whisper-models/large-v3-turbo")
}
pub fn model_key(id: &str) -> String {
    if id.is_empty() {
        return String::new();
    }
    let digest = ring::digest::digest(&ring::digest::SHA256, id.as_bytes());
    B64.encode(digest.as_ref())
}
fn packages() -> impl Iterator<Item = PathBuf> {
    let mut paths: Vec<PathBuf> = env::var_os("TIHULU_MEDIA_PACKAGE")
        .map(PathBuf::from)
        .into_iter()
        .filter(|p| p.is_absolute())
        .collect();
    for rel in [
        ".local/opt/tihulu-media-stable/current",
        ".local/share/TIHULU/tihulu-media-center",
        ".local/share/tihulu-media-center",
        ".local/share/tihulu-tv-center",
        ".local/opt/tihulu-media-center/current",
    ] {
        for sub in [
            "py",
            "source/installed-package",
            "installed-package",
            "app",
            "lib",
            "share/tihulu-media-center",
            "",
        ] {
            paths.push(home().join(rel).join(sub))
        }
    }
    paths.extend(
        [
            "/opt/tihulu-media-center",
            "/usr/share/tihulu-media-center",
            "/usr/lib/tihulu-media-center",
        ]
        .map(PathBuf::from),
    );
    paths.into_iter()
}
pub(crate) fn translation_package() -> Option<PathBuf> {
    packages().find(|p| p.join("tv_center/translation_worker.py").is_file())
}
pub(crate) fn package() -> Option<PathBuf> {
    packages().find(|p| {
        p.join("tv_center/cuda_faster_whisper.py").is_file()
            && p.join("textcenter/compute.py").is_file()
    })
}
fn cuda_command(model: &Path) -> Result<Command> {
    let (h, _) = profiles()
        .into_iter()
        .find(|(h, cfg)| turbo(cfg) == model && cuda_ready(h))
        .context("No installed CUDA runtime for this model profile")?;
    let p = package().context(
        "Set TIHULU_MEDIA_PACKAGE to the trusted folder containing tv_center and textcenter.",
    )?;
    let rt = cuda_root(&h);
    let mut libs = vec![];
    for dir in fs::read_dir(rt.join("lib"))?.flatten() {
        for lib in ["cudnn", "cublas"] {
            let path = dir
                .path()
                .join("site-packages/nvidia")
                .join(lib)
                .join("lib");
            if path.is_dir() {
                libs.push(path)
            }
        }
    }
    if let Some(paths) = env::var_os("LD_LIBRARY_PATH") {
        libs.extend(env::split_paths(&paths));
    }
    let mut c = Command::new(rt.join("bin/python3"));
    c.current_dir(&p)
        .args(["-u", "-m", "tv_center.cuda_faster_whisper"])
        .env("HOME", &h)
        .env("TIHULU_ASSET_HOME", &h)
        .env("XDG_CONFIG_HOME", h.join(".config"))
        .env("XDG_DATA_HOME", h.join(".local/share"))
        .env("PYTHONPATH", p)
        .env("LD_LIBRARY_PATH", env::join_paths(libs)?)
        .env("HF_HUB_OFFLINE", "1")
        .env("TRANSFORMERS_OFFLINE", "1")
        .env_remove("HEX_HELPER_MODEL_KEY")
        .env("PYTHONDONTWRITEBYTECODE", "1");
    Ok(c)
}
fn ggml(path: &Path) -> bool {
    if path.extension().is_none_or(|e| e != "bin")
        || path.file_name().is_some_and(|n| n == "model.bin")
        || !path
            .metadata()
            .is_ok_and(|m| m.is_file() && m.len() > 1_048_576)
    {
        return false;
    }
    let mut h = [0; 4];
    File::open(path)
        .and_then(|mut f| f.read_exact(&mut h))
        .is_ok()
        && h == *b"lmgg"
}
fn scan(p: &Path, depth: u8, files: &mut Vec<PathBuf>, budget: &mut usize) {
    if !p.is_dir() || depth == 0 {
        return;
    }
    if let Ok(ls) = fs::read_dir(p) {
        for e in ls.flatten() {
            if *budget == 0 {
                return;
            }
            *budget -= 1;
            let file = e.path();
            if file.is_symlink() {
                if file.is_file() && ggml(&file) && !files.contains(&file) {
                    files.push(file)
                }
                continue;
            }
            if file.is_dir() {
                scan(&file, depth - 1, files, budget)
            } else if ggml(&file) && !files.contains(&file) {
                files.push(file)
            }
        }
    }
}
pub fn inventory() -> V {
    let profiles = profiles();
    let dir = PathBuf::from(profiles[0].1.s("model_dir"));
    let mut files = vec![];
    let mut fast = vec![];
    let mut cuda = false;
    let mut dirs = vec![];
    if let Some(d) = env::var_os("HEX_HELPER_MODELS") {
        dirs.extend(env::split_paths(&d));
    }
    for (h, cfg) in &profiles {
        let selected = PathBuf::from(cfg.s("model_path"));
        if selected.is_absolute() && ggml(&selected) {
            files.push(selected)
        }
        dirs.push(PathBuf::from(cfg.s("model_dir")));
        dirs.push(h.join(".local/share/TIHULU/tihulu-media-center/models"));
        dirs.push(h.join(".local/share/tihulu-tv-center/models"));
        let faster = turbo(cfg);
        let ready = [
            ".tihulu-verified-faster-whisper-turbo",
            "model.bin",
            "config.json",
            "tokenizer.json",
        ]
        .iter()
        .all(|n| faster.join(n).is_file());
        let installed = cuda_ready(h);
        cuda |= installed;
        if ready && !fast.iter().any(|(p, _)| *p == faster) {
            fast.push((faster, installed))
        }
    }
    dirs.extend([
        home().join(".cache/whisper.cpp"),
        home().join(".local/share/whisper.cpp/models"),
        home().join(".cache/whisper"),
        share().join("whisper/models"),
        home().join(".cache/huggingface/hub/models--ggerganov--whisper.cpp/snapshots"),
    ]);
    dirs.extend(accelerator::model_dirs());
    let mut visited = std::collections::HashSet::new();
    for d in dirs {
        if d.is_absolute()
            && d.parent().is_some()
            && d != home()
            && d != root()
            && visited.insert(d.clone())
        {
            scan(&d, 4, &mut files, &mut 4096)
        }
    }
    // Prefer a real model filename over a second alias of that same file.
    // HF snapshot paths are retained if their linked blobs have no .bin name.
    files.sort_by_key(|file| file.is_symlink());
    let mut seen = std::collections::HashSet::new();
    files.retain(|f| seen.insert(f.canonicalize().unwrap_or_else(|_| f.clone())));
    let engines = accelerator::candidates();
    let options = accelerator::description(&engines);
    let cpu = engines.iter().any(|e| e.force_cpu);
    let gpu = !options.is_empty();
    let mut models = vec![];
    for (faster, available) in fast {
        models.push(json!({"id":faster,"name":"Faster-Whisper Large v3 Turbo · CUDA","cpu":false,"gpu":available,"kind":"ct2"}))
    }
    for path in files {
        let name = path.file_name().unwrap().to_string_lossy().to_lowercase();
        let english = !(name.contains(".en.") || name.contains(".en-") || name.contains("turbo"));
        models.push(json!({"id":path,"english":english,"name":path.file_name().unwrap().to_string_lossy(),"cpu":cpu,"gpu":gpu,"kind":"ggml"}))
    }
    for m in &mut models {
        m["key"] = json!(model_key(m.s("id")));
        m["size"] = json!(fs::metadata(Path::new(m.s("id")))
            .map(|p| p.len())
            .unwrap_or_default());
    }
    let mut translation = crate::subtitles::installed(&dir);
    translation["whisperEnglish"] = json!((cpu || gpu) && models.iter().any(|m| m.yes("english")));
    let market = crate::market::catalog(&models, &translation);
    json!({"market":market,"models":models,"root":dir,"whisperCPU":cpu,"whisperCUDA":options.contains(&"CUDA"),"accelerators":options,"platform":env::consts::OS,"arch":env::consts::ARCH,"cudaWorker":cuda,"package":package(),"translation":translation})
}
struct Worker {
    process: Option<LineWorker>,
    model: PathBuf,
}
impl Worker {
    fn decode(&mut self, pcm: &[u8], language: &str, cancel: Option<&AtomicBool>) -> Result<V> {
        // Start on first audio, on the decoder thread. A desktop HTTP request
        // thread only creates the session and exits immediately after start.
        if self.process.is_none() {
            self.process = Some(LineWorker::spawn(
                cuda_command(&self.model)?.arg("--serve"),
            )?);
        }
        // The Media Center --serve protocol accepts 32 kHz mono s16le and
        // averages each pair into one 16 kHz sample before transcription.
        // Match that conversion exactly, preserving duration and amplitudes.
        ensure!(pcm.len() <= 2_000_000, "CUDA speech window is too long");
        let mut wire = Vec::with_capacity(pcm.len() * 2);
        for sample in pcm.chunks_exact(2) {
            wire.extend_from_slice(sample);
            wire.extend_from_slice(sample);
        }
        let input = json!({"model":self.model,"audio":STANDARD.encode(&wire),
            "language":language,"music_mode":false,"speech_priority":true});
        let v = self
            .process
            .as_mut()
            .unwrap()
            .request(input, cancel, 90)
            .context("Media Center CUDA worker stopped or timed out")?;
        ensure!(v["error"].is_null(), "CUDA: {}", plain(v.s("error"), 260));
        v["text"].as_str().context("Invalid CUDA reply")?;
        Ok(v)
    }
}
enum Runner {
    Hex,
    Whisper(WhisperCli),
    Cuda(Worker),
}
pub struct Decoder {
    runner: Runner,
    cfg: V,
    pub name: String,
    pub detected: Option<String>,
    pub timing: V,
    pub direct_english: bool,
}
struct Temp(PathBuf);
impl Drop for Temp {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}
pub(crate) fn selected_model<'a>(cfg: &V, inv: &'a V) -> Option<&'a V> {
    let pick = cfg.s("mediaModel");
    let pref = cfg.s("compute");
    let allowed = |m: &&V| {
        (pick.is_empty() || m["id"] == pick)
            && match pref {
                "cpu" => m.yes("cpu"),
                "gpu" => m.yes("gpu"),
                _ => m.yes("cpu") || m.yes("gpu"),
            }
    };
    let ms = inv["models"].rows();
    if cfg.yes("preferEnglish") && pick.is_empty() {
        if let Some(model) = ms
            .iter()
            .filter(allowed)
            .find(|m| m.yes("english") && m.yes("gpu") && pref != "cpu")
            .or_else(|| ms.iter().filter(allowed).find(|m| m.yes("english")))
        {
            return Some(model);
        }
    }
    ms.iter()
        .filter(allowed)
        .find(|m| m.yes("gpu") && pref != "cpu")
        .or_else(|| ms.iter().find(allowed))
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Options {
    Standard,
    Legacy,
    NoFlash,
}
#[derive(Clone)]
struct Selection {
    index: usize,
    label: String,
    mode: Options,
}

#[derive(Clone)]
pub(crate) struct WhisperCli {
    engines: Vec<accelerator::Candidate>,
    selected: Arc<Mutex<Option<Selection>>>,
    strict: bool,
    model: PathBuf,
    english: bool,
}
impl WhisperCli {
    fn run(
        &self,
        pcm: &[u8],
        lang: &str,
        translate: bool,
        cancel: Option<&AtomicBool>,
    ) -> Result<(String, String, V)> {
        let cached = self.selected.lock().unwrap().clone();
        let start = cached.as_ref().map(|x| x.index).unwrap_or_default();
        let mut failures = vec![];
        let mut unconfirmed = None;
        let mut attempts = 0;
        for (i, candidate) in self.engines.iter().enumerate().skip(start) {
            ensure!(!cancel.is_some_and(|c| c.load(SeqCst)), "Stopped");
            if candidate.force_cpu && !self.strict {
                if let Some((id, mode, answer)) = unconfirmed.take() {
                    // A combined CLI can return text on CPU. Keep that cue,
                    // but do not claim a GPU or repeat the failed probe.
                    let id: usize = id;
                    let cpu = self
                        .engines
                        .iter()
                        .position(|c| c.force_cpu && c.path == self.engines[id].path)
                        .unwrap_or(i);
                    let label = format!("CPU · {}", plain(&failures.join(" / "), 165));
                    *self.selected.lock().unwrap() = Some(Selection {
                        index: cpu,
                        label,
                        mode,
                    });
                    return Ok(answer);
                }
            }
            if !candidate.force_cpu && attempts >= 12 {
                continue;
            }
            attempts += 1;
            let previous = cached.as_ref().filter(|s| s.index == i);
            let mut mode = previous.map(|s| s.mode).unwrap_or(Options::Standard);
            let mut result = self.invoke(candidate, pcm, lang, translate, cancel, mode);
            if let Err(ref err) = result {
                ensure!(!cancel.is_some_and(|c| c.load(SeqCst)), "Stopped");
                let msg = err.to_string();
                // Older CLIs may print usage and exit 0 for an unknown flag.
                // Keep model, requested device, language and --translate.
                let retry = if mode == Options::Standard
                    && cancel.is_some()
                    && pcm.len() <= 4 * 32000
                    && matches!(
                        msg.as_str(),
                        "unsupported CLI option" | "no transcript file"
                    ) {
                    Some(Options::Legacy)
                } else if mode == Options::Standard
                    && !candidate.force_cpu
                    && matches!(
                        msg.as_str(),
                        "flash attention failed" | "GPU compute failed" | "process terminated"
                    )
                {
                    Some(Options::NoFlash)
                } else {
                    None
                };
                if let Some(next) = retry {
                    mode = next;
                    result = self.invoke(candidate, pcm, lang, translate, cancel, mode);
                    if result
                        .as_ref()
                        .is_err_and(|e| e.to_string() == "unsupported CLI option")
                        && next == Options::NoFlash
                    {
                        result = Err(anyhow!(msg))
                    }
                }
            }
            ensure!(!cancel.is_some_and(|c| c.load(SeqCst)), "Stopped");
            let reason = match result {
                Ok(answer) => {
                    if candidate.force_cpu {
                        let label = previous.map(|s| s.label.clone()).unwrap_or_else(|| {
                            if failures.is_empty() {
                                "CPU".into()
                            } else {
                                format!("CPU · {}", plain(&failures.join(" / "), 165))
                            }
                        });
                        *self.selected.lock().unwrap() = Some(Selection {
                            index: i,
                            label,
                            mode,
                        });
                        return Ok(answer);
                    }
                    if let Some(kind) = accelerator::device(&answer.1) {
                        *self.selected.lock().unwrap() = Some(Selection {
                            index: i,
                            label: format!("GPU · {kind}"),
                            mode,
                        });
                        return Ok(answer);
                    }
                    let lower = answer.1.to_ascii_lowercase();
                    let reason = if lower.contains("no gpu found") {
                        "no GPU backend"
                    } else if lower.contains("failed to initialize")
                        || lower.contains("failed to initialise")
                    {
                        "initialization failed"
                    } else if ["llvmpipe", "lavapipe", "swiftshader", "software rasterizer"]
                        .iter()
                        .any(|k| lower.contains(k))
                    {
                        "software renderer"
                    } else {
                        "GPU unverified"
                    };
                    if !self.strict && unconfirmed.is_none() {
                        unconfirmed = Some((i, mode, answer))
                    }
                    reason.to_string()
                }
                Err(e) => e.to_string(),
            };
            // Failure messages are fixed, redacted categories from invoke().
            let report = format!("{} · {reason}", accelerator::label(candidate));
            if failures.len() < 8 && !failures.contains(&report) {
                failures.push(report)
            }
        }
        let details = plain(&failures.join(" / "), 360);
        if self.strict {
            bail!("GPU required. No verified GPU backend. {details}")
        }
        bail!("Whisper could not decode audio. {details}")
    }
    fn label(&self) -> String {
        let status = self
            .selected
            .lock()
            .unwrap()
            .as_ref()
            .map(|p| p.label.clone())
            .unwrap_or_else(|| {
                if self.engines.first().is_some_and(|e| e.force_cpu) {
                    "CPU".to_string()
                } else {
                    "Checking GPU".to_string()
                }
            });
        let file = self.model.file_name().unwrap_or_default().to_string_lossy();
        let owner = if self.model.components().any(|c| {
            matches!(
                c.as_os_str().to_str(),
                Some("tihulu-tv-center" | "tihulu-media-center")
            )
        }) {
            "Media Center"
        } else {
            "Whisper"
        };
        format!("{owner} · {file} · {status}")
    }
    fn invoke(
        &self,
        candidate: &accelerator::Candidate,
        pcm: &[u8],
        lang: &str,
        translate: bool,
        cancel: Option<&AtomicBool>,
        mode: Options,
    ) -> Result<(String, String, V)> {
        let dir = Temp::audio(pcm).map_err(|_| anyhow!("temporary audio unavailable"))?;
        let mut c = Command::new(&candidate.path);
        accelerator::configure(&mut c, candidate);
        c.arg("-m")
            .arg(&self.model)
            .arg("-f")
            .arg(dir.0.join("mic.wav"))
            .args(["-l", lang, "-otxt", "-of"])
            .arg(dir.0.join("out"));
        // Browser captions arrive in short independent windows. Keep the
        // encoder context comfortably above four seconds, with a bounded
        // search and timestamps. Leave long desktop/file jobs unchanged.
        let short = cancel.is_some() && pcm.len() <= 4 * 32000;
        if short && mode != Options::Legacy {
            c.args([
                "-ac", "320", "-bs", "3", "-bo", "3", "-nf", "-t", "3", "-ojf",
            ]);
        } else {
            c.arg("-nt");
        }
        if mode == Options::NoFlash {
            c.arg("-nfa");
        }
        if candidate.force_cpu {
            c.arg("-ng");
        }
        if translate {
            ensure!(
                self.english,
                "Use a multilingual Whisper model for translation"
            );
            c.arg("--translate");
        }
        let (code, _, err) = command(&mut c, if candidate.force_cpu { 120 } else { 60 }, cancel)
            .map_err(|e| {
                let reason = if e.to_string().contains("timed out") {
                    "timeout"
                } else if let Some(io) = e.downcast_ref::<io::Error>() {
                    match io.kind() {
                        io::ErrorKind::PermissionDenied => "permission denied",
                        io::ErrorKind::NotFound => "executable or loader missing",
                        _ => "could not launch CLI",
                    }
                } else {
                    "CLI interrupted"
                };
                anyhow!(reason)
            })?;
        let transcript = dir.0.join("out.txt");
        if code != 0 || !transcript.is_file() {
            bail!("{}", accelerator::failure(&err, code));
        }
        let mut timing = V::Null;
        if short && mode != Options::Legacy {
            let path = dir.0.join("out.json");
            if path.metadata().is_ok_and(|m| m.len() <= 1024 * 1024) {
                if let Ok(result) = read_json(&path) {
                    timing = token_timing(&result, pcm.len() / 32);
                }
            }
        }
        Ok((
            fs::read_to_string(transcript)
                .map_err(|_| anyhow!("unreadable transcript"))?
                .trim()
                .to_owned(),
            err,
            timing,
        ))
    }
    pub(crate) fn to_english(&self, pcm: &[u8], lang: &str, cancel: &AtomicBool) -> Result<String> {
        let (text, err, _) = self.run(pcm, lang, true, Some(cancel))?;
        ensure!(
            !text.is_empty() && !err.contains("not multilingual"),
            "English translation unavailable"
        );
        Ok(plain(&text, 1200))
    }
}
impl Temp {
    fn audio(pcm: &[u8]) -> Result<Self> {
        let base = if cfg!(target_os = "linux") && Path::new("/dev/shm").is_dir() {
            PathBuf::from("/dev/shm")
        } else {
            private(run())?
        };
        let path = base.join(format!("hex-helper-{}", hex_id(16)));
        // Only register for cleanup after creating a fresh, private directory.
        #[cfg(unix)]
        {
            use std::os::unix::fs::DirBuilderExt;
            fs::DirBuilder::new().mode(0o700).create(&path)?;
        }
        #[cfg(windows)]
        fs::create_dir(&path)?;
        let dir = Self(path);
        wav(File::create(dir.0.join("mic.wav"))?, pcm)?;
        Ok(dir)
    }
}
impl Decoder {
    pub(crate) fn english_pass(&self) -> Option<&WhisperCli> {
        match &self.runner {
            Runner::Whisper(cli) if cli.english => Some(cli),
            _ => None,
        }
    }
    // A previous Media Center installation may still contain the CUDA worker
    // on a computer that now needs Vulkan, Metal or CPU. Never change a
    // user-selected model or relax a forced device preference.
    fn after_cuda_failure(cfg: &V, error: anyhow::Error) -> Result<Self> {
        if cfg.s("compute") != "auto" || !cfg.s("mediaModel").is_empty() {
            return Err(error);
        }
        let inv = inventory();
        let Some(next) = inv["models"]
            .rows()
            .iter()
            .find(|m| m["kind"] == "ggml" && (m.yes("cpu") || m.yes("gpu")))
        else {
            return Err(error);
        };
        let mut retry = cfg.clone();
        retry["mediaModel"] = next["id"].clone();
        Self::new(&retry)
    }
    pub fn new(cfg: &V) -> Result<Self> {
        if cfg["speech"] != "media" {
            require_hex()?;
            return Ok(Self {
                runner: Runner::Hex,
                cfg: cfg.clone(),
                detected: None,
                timing: V::Null,
                direct_english: false,
                name: format!(
                    "Hex CLI · {} · {}",
                    cfg.req("stt").unwrap_or("default"),
                    cfg.req("language").unwrap_or("auto")
                ),
            });
        }
        let inv = inventory();
        let pref = cfg.s("compute");
        let m = selected_model(cfg, &inv).context(
            "No compatible speech runtime and model. Check AI Market, GPU/CPU choice and model folders.",
        )?;

        let path = PathBuf::from(m.req("id")?);
        let runner = if m["kind"] == "ct2" {
            Runner::Cuda(Worker {
                process: None,
                model: path,
            })
        } else {
            Runner::Whisper(WhisperCli {
                engines: accelerator::candidates()
                    .into_iter()
                    .filter(|e| match pref {
                        "gpu" => !e.force_cpu,
                        "cpu" => e.force_cpu,
                        _ => true,
                    })
                    .collect(),
                selected: Arc::new(Mutex::new(None)),
                strict: pref == "gpu",
                model: path,
                english: m.yes("english"),
            })
        };
        let name = match &runner {
            Runner::Whisper(cli) => cli.label(),
            _ => format!("Media Center · {} · Checking GPU", m.s("name")),
        };
        Ok(Self {
            runner,
            cfg: cfg.clone(),
            detected: None,
            timing: V::Null,
            direct_english: false,
            name,
        })
    }
    pub fn decode(&mut self, pcm: &[u8]) -> Result<String> {
        self.decode_with_cancel(pcm, None)
    }
    pub fn decode_with_cancel(
        &mut self,
        pcm: &[u8],
        cancel: Option<&AtomicBool>,
    ) -> Result<String> {
        ensure!(!cancel.is_some_and(|x| x.load(SeqCst)), "Session stopped");
        ensure!(
            pcm.len() <= 4_000_000 && pcm.len() % 2 == 0,
            "Invalid PCM size"
        );
        self.detected = None;
        self.timing = V::Null;
        self.direct_english = false;
        if !pcm.iter().any(|b| *b != 0) {
            return Ok(String::new());
        }
        let lang = self.cfg.req("language").unwrap_or("auto");
        if let Runner::Cuda(w) = &mut self.runner {
            let answer = match w.decode(pcm, lang, cancel) {
                Ok(result) => result,
                Err(e) => {
                    w.process.take();
                    ensure!(!cancel.is_some_and(|x| x.load(SeqCst)), "Session stopped");
                    *self = Self::after_cuda_failure(&self.cfg, e)?;
                    return self.decode_with_cancel(pcm, cancel);
                }
            };
            self.name = "Media Center · Faster-Whisper Turbo · GPU · CUDA".to_string();
            if answer["language_probability"].as_f64().unwrap_or(1.) >= 0.45 {
                self.detected = answer.req("language").ok().map(str::to_string)
            }
            self.timing = word_timing(answer["words"].rows(), pcm.len() / 32);
            return Ok(answer.s("text").to_owned());
        }
        match &self.runner {
            Runner::Hex => {
                let dir = Temp::audio(pcm)?;
                transcribe_with_timeout(&dir.0.join("mic.wav"), &self.cfg, cancel, 120)
            }
            Runner::Whisper(cli) => {
                let direct = self.cfg.yes("directEnglish") && cli.english && lang != "en";
                let (text, err, timing) = cli.run(pcm, lang, direct, cancel)?;
                if direct {
                    ensure!(
                        !err.contains("not multilingual"),
                        "This Whisper model cannot translate"
                    );
                    self.direct_english = true;
                }
                self.timing = if timing.is_null() {
                    speech_edges(pcm)
                } else {
                    timing
                };
                self.name = cli.label();
                if lang == "auto" {
                    self.detected = regex::Regex::new(
                        r"(?i)auto[- ]detected language\s*[:=]\s*([a-z]{2,3})\b",
                    )?
                    .captures(&err)
                    .map(|c| c[1].to_lowercase());
                }
                Ok(text)
            }
            _ => unreachable!(),
        }
    }
}
pub fn test_gpu(cfg: &V, english: bool) -> Result<V> {
    let mut cfg = cfg.clone();
    cfg["compute"] = json!("gpu");
    cfg["speech"] = json!("media");
    if english {
        cfg["preferEnglish"] = json!(true);
        cfg["directEnglish"] = json!(true);
        cfg["language"] = json!("tr");
        if !cfg.s("englishModel").is_empty() {
            cfg["mediaModel"] = cfg["englishModel"].clone()
        }
        let inv = inventory();
        let m = selected_model(&cfg, &inv).context(
            "No GPU candidate for English captions. Install CUDA or Vulkan in AI Market.",
        )?;
        ensure!(
            m.yes("english"),
            "Choose multilingual Whisper (for example Small) for English captions."
        );
    }
    let mut dec = Decoder::new(&cfg)?;
    if let Runner::Cuda(worker) = &dec.runner {
        let result: V = serde_json::from_str(&output(
            cuda_command(&worker.model)?.arg("--selftest"),
            180,
        )?)?;
        ensure!(
            result.yes("cuda_tested"),
            "The CUDA runtime did not confirm a test decode"
        );
        return Ok(result);
    }
    let samples = if english { 3 * 16000 } else { 16000 };
    let audio: Vec<u8> = (0..samples)
        .flat_map(|i| (((i as f32 * 0.152).sin() * 2600.) as i16).to_le_bytes())
        .collect();
    // Match the short browser command line, including --translate for
    // Turkish-to-English captions. Never open a microphone or a recording.
    dec.decode_with_cancel(&audio, Some(&AtomicBool::new(false)))?;
    ensure!(
        !english || dec.direct_english,
        "English caption decode was not verified"
    );
    ensure!(
        dec.name.contains(" · GPU · "),
        "GPU decode was not verified"
    );
    let backend = dec.name.rsplit(" · ").next().unwrap_or("");
    Ok(
        json!({"backend":dec.name,"decoded":true,"gpu_verified":true,"accelerator":backend,"cuda_tested":backend=="CUDA"}),
    )
}

// The Media Center CUDA worker supplies seconds relative to the submitted PCM.
// Reject out-of-range or reversed timestamps before they can affect the player.
fn word_timing(words: &[V], duration: usize) -> V {
    let mut first = None;
    let mut last = 0;
    for word in words.iter().take(240) {
        let (Some(a), Some(b)) = (word["start"].as_f64(), word["end"].as_f64()) else {
            return V::Null;
        };
        if a < 0. || b <= a || b * 1000. > duration as f64 + 150. {
            return V::Null;
        }
        let (a, b) = ((a * 1000.).round() as usize, (b * 1000.).round() as usize);
        if b < last {
            return V::Null;
        }
        first.get_or_insert(a);
        last = b.min(duration)
    }
    if let Some(start) = first.filter(|a| *a < last) {
        return json!({"from":start,"to":last,"source":"words"});
    }
    V::Null
}
// whisper.cpp reports relative milliseconds. Ignore special tokens and
// reject unusable bounds, particularly on very short translated segments.
fn token_timing(result: &V, duration: usize) -> V {
    let mut first = None;
    let mut last = 0;
    for segment in result["transcription"].rows().iter().take(32) {
        for token in segment["tokens"].rows().iter().take(384) {
            let text = token.s("text").trim();
            if text.starts_with("[_") || !text.chars().any(char::is_alphanumeric) {
                continue;
            }
            let offsets = &token["offsets"];
            let (Some(a), Some(b)) = (offsets["from"].as_u64(), offsets["to"].as_u64()) else {
                return V::Null;
            };
            if b < a || b < last || b > duration as u64 + 150 {
                return V::Null;
            }
            first.get_or_insert(a);
            last = b;
        }
    }
    let end = last.min(duration as u64);
    if let Some(start) = first.filter(|t| t + 200 <= end) {
        return json!({"from":start,"to":end,"source":"tokens"});
    }
    V::Null
}
// Untimed CLI output: trim only confidently quiet 20 ms frames, preserving
// 80 ms at the boundaries. Do not equate this estimate with word timestamps.
fn speech_edges(pcm: &[u8]) -> V {
    if pcm.len() < 6400 {
        return V::Null;
    }
    let energy: Vec<f32> = pcm
        .chunks(640)
        .map(|frame| {
            let power = frame
                .chunks_exact(2)
                .map(|p| {
                    let v = i16::from_le_bytes([p[0], p[1]]) as f32;
                    v * v
                })
                .sum::<f32>();
            (power / (frame.len() / 2) as f32).sqrt()
        })
        .collect();
    let threshold = (energy.iter().copied().fold(0., f32::max) * 0.05).clamp(55., 420.);
    let voiced = |v: &[f32]| v.iter().all(|x| *x >= threshold);
    if let (Some(a), Some(b)) = (
        energy.windows(3).position(voiced),
        energy.windows(3).rposition(voiced),
    ) {
        let from = a.saturating_sub(4) * 20;
        let to = ((b + 7) * 20).min(pcm.len() / 32);
        if from > 0 || to < pcm.len() / 32 {
            return json!({"from":from,"to":to,"source":"energy"});
        }
    }
    V::Null
}
