// SPDX-License-Identifier: AGPL-3.0-only
//! Read-only Media Center model discovery. Never execute a path received from a web page.
use crate::{accelerator, common::*};
use base64::engine::general_purpose::STANDARD;
use std::sync::mpsc;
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
    let mut c = Command::new(require_hex()?);
    c.arg("transcribe").arg(path);
    for (flag, k) in [("--model", "stt"), ("--language", "language")] {
        if let Ok(v) = cfg.req(k) {
            c.args([flag, v]);
        }
    }
    let (code, s, e) = command(&mut c, if cancel.is_some() { 7200 } else { 120 }, cancel)?;
    if code == 4 {
        return Ok(String::new());
    }
    ensure!(code == 0, "Hex failed. {}", plain(&e, 240));
    Ok(s)
}
pub fn gpu() -> V {
    let info = output(
        Command::new("nvidia-smi").args([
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
pub(crate) fn runtime() -> PathBuf {
    root().join(".local/share/tihulu-tv-center")
}
fn cuda_root() -> PathBuf {
    runtime().join("cuda-faster-whisper")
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
fn cuda_command() -> Result<Command> {
    let p = package().context(
        "Set TIHULU_MEDIA_PACKAGE to the trusted folder containing tv_center and textcenter.",
    )?;
    let rt = cuda_root();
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
        .env("HOME", root())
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
    let cfg =
        read_json(&root().join(".config/tihulu-tv-center/ai-settings.json")).unwrap_or_default();
    let dir = cfg
        .req("model_dir")
        .map(expand)
        .ok()
        .filter(|p| p.is_absolute())
        .unwrap_or_else(runtime);
    let mut files = vec![];
    let selected = expand(cfg.s("model_path"));
    if selected.is_absolute() && ggml(&selected) {
        files.push(selected)
    }
    let mut budget = 4096;
    let mut dirs = vec![
        dir.clone(),
        root().join(".local/share/TIHULU/tihulu-media-center/models"),
        runtime().join("models"),
    ];
    if let Some(d) = env::var_os("HEX_HELPER_MODELS") {
        dirs.insert(0, d.into())
    }
    for d in dirs {
        if d.is_absolute() && d.parent().is_some() && d != home() {
            scan(&d, 4, &mut files, &mut budget)
        }
    }
    for d in accelerator::model_dirs() {
        scan(&d, 3, &mut files, &mut 1024);
    }
    let faster = dir.join("faster-whisper-models/large-v3-turbo");
    let ready = [
        ".tihulu-verified-faster-whisper-turbo",
        "model.bin",
        "config.json",
        "tokenizer.json",
    ]
    .iter()
    .all(|n| faster.join(n).is_file());
    let cuda = cuda_root()
        .join(".tihulu-owned-faster-whisper-cuda")
        .is_file()
        && executable(&cuda_root().join("bin/python3"))
        && package().is_some();
    let engines = accelerator::candidates();
    let options = accelerator::description(&engines);
    let cpu = engines.iter().any(|e| e.force_cpu);
    let gpu = !options.is_empty();
    let mut models = vec![];
    if ready {
        models.push(json!({"id":faster,"name":"Faster-Whisper Large v3 Turbo · CUDA","cpu":false,"gpu":cuda,"kind":"ct2"}))
    }
    for path in files {
        let name = path.file_name().unwrap().to_string_lossy().to_lowercase();
        let english = !(name.contains(".en.") || name.contains(".en-") || name.contains("turbo"));
        models.push(json!({"id":path,"english":english,"name":path.file_name().unwrap().to_string_lossy(),"cpu":cpu,"gpu":gpu,"kind":"ggml"}))
    }
    let mut translation = crate::subtitles::installed(&dir);
    translation["whisperEnglish"] = json!((cpu || gpu) && models.iter().any(|m| m.yes("english")));
    json!({"models":models,"root":dir,"whisperCPU":cpu,"whisperCUDA":options.contains(&"CUDA"),"accelerators":options,"platform":env::consts::OS,"arch":env::consts::ARCH,"cudaWorker":cuda,"package":package(),"translation":translation})
}
struct Worker {
    proc: Managed,
    replies: mpsc::Receiver<String>,
    model: PathBuf,
}
impl Worker {
    fn start(model: PathBuf) -> Result<Self> {
        let mut proc = Managed(
            cuda_command()?
                .arg("--serve")
                .process_group(0)
                .stdin(Stdio::piped())
                .stdout(Stdio::piped())
                .stderr(Stdio::null())
                .spawn()?,
        );
        let stdout = proc.0.stdout.take().unwrap();
        let (tx, replies) = mpsc::sync_channel(2);
        thread::spawn(move || {
            for s in BufReader::new(stdout).lines().map_while(Result::ok) {
                if s.len() > 100_000 || tx.send(s).is_err() {
                    break;
                }
            }
        });
        Ok(Self {
            proc,
            replies,
            model,
        })
    }
    fn decode(&mut self, pcm: &[u8], language: &str) -> Result<V> {
        let input = json!({"model":self.model,"audio":STANDARD.encode(pcm),"language":language,"music_mode":false,"speech_priority":true});
        let stdin = self.proc.0.stdin.as_mut().context("CUDA stopped")?;
        writeln!(stdin, "{input}")?;
        stdin.flush()?;
        let line = self
            .replies
            .recv_timeout(Duration::from_secs(90))
            .context("Media Center CUDA worker timed out or exited")?;
        let v: V = serde_json::from_str(&line)?;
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
#[derive(Clone)]
pub(crate) struct WhisperCli {
    engines: Vec<accelerator::Candidate>,
    selected: Arc<Mutex<Option<(usize, String)>>>,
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
    ) -> Result<(String, String)> {
        let cached = self.selected.lock().unwrap().clone();
        let start = cached.as_ref().map(|x| x.0).unwrap_or_default();
        let mut last = String::new();
        let mut unconfirmed: Option<(usize, String, String)> = None;
        let mut attempts = 0;
        for (i, candidate) in self.engines.iter().enumerate().skip(start) {
            if cancel.is_some_and(|c| c.load(SeqCst)) {
                bail!("Stopped")
            }
            if candidate.force_cpu && !self.strict {
                if let Some((id, text, log)) = unconfirmed.take() {
                    // A combined CLI can produce valid text on CPU. Keep the
                    // completed cue and explicitly select its CPU path next time.
                    let id: usize = id;
                    let cpu = self
                        .engines
                        .iter()
                        .position(|c| c.force_cpu && c.path == self.engines[id].path)
                        .unwrap_or(i);
                    let tag = if log.to_ascii_lowercase().contains("no gpu found") {
                        "CPU · no GPU backend"
                    } else {
                        "CPU · GPU unverified"
                    };
                    *self.selected.lock().unwrap() = Some((cpu, tag.to_owned()));
                    return Ok((text, log));
                }
            }
            if !candidate.force_cpu && attempts >= 5 {
                continue;
            }
            attempts += 1;
            match self.invoke(candidate, pcm, lang, translate, cancel) {
                Ok((text, log)) => {
                    if candidate.force_cpu {
                        let tag = if let Some((_, tag)) =
                            cached.as_ref().filter(|(index, _)| *index == i)
                        {
                            tag.clone()
                        } else if self.engines[..i].iter().any(|e| !e.force_cpu) {
                            "CPU · GPU unavailable".into()
                        } else {
                            "CPU".into()
                        };
                        *self.selected.lock().unwrap() = Some((i, tag));
                        return Ok((text, log));
                    }
                    if let Some(kind) = accelerator::device(&log) {
                        *self.selected.lock().unwrap() = Some((i, format!("GPU · {kind}")));
                        return Ok((text, log));
                    }
                    last = format!("{} did not confirm an active GPU", candidate.kind);
                    if !self.strict && unconfirmed.is_none() {
                        unconfirmed = Some((i, text, log));
                    }
                }
                Err(e) => last = format!("{} · {}", candidate.kind, plain(&e.to_string(), 180)),
            }
        }
        if self.strict {
            bail!("GPU required. No verified GPU backend. {last}")
        }
        bail!("Whisper could not decode audio. {last}")
    }
    fn label(&self) -> String {
        let status = self
            .selected
            .lock()
            .unwrap()
            .as_ref()
            .map(|p| p.1.clone())
            .unwrap_or_else(|| {
                if self.engines.first().is_some_and(|e| e.force_cpu) {
                    "CPU".to_string()
                } else {
                    "Checking GPU".to_string()
                }
            });
        let file = self.model.file_name().unwrap_or_default().to_string_lossy();
        format!("Media Center · {file} · {status}")
    }
    fn invoke(
        &self,
        candidate: &accelerator::Candidate,
        pcm: &[u8],
        lang: &str,
        translate: bool,
        cancel: Option<&AtomicBool>,
    ) -> Result<(String, String)> {
        let dir = Temp::audio(pcm)?;
        let mut c = Command::new(&candidate.path);
        c.arg("-m")
            .arg(&self.model)
            .arg("-f")
            .arg(dir.0.join("mic.wav"))
            .args(["-l", lang, "-nt", "-otxt", "-of"])
            .arg(dir.0.join("out"));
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
        let (code, _, err) = command(&mut c, if candidate.force_cpu { 120 } else { 60 }, cancel)?;
        ensure!(code == 0, "whisper.cpp failed. {}", plain(&err, 250));
        Ok((
            fs::read_to_string(dir.0.join("out.txt"))?.trim().to_owned(),
            err,
        ))
    }
    pub(crate) fn to_english(&self, pcm: &[u8], lang: &str, cancel: &AtomicBool) -> Result<String> {
        let (text, err) = self.run(pcm, lang, true, Some(cancel))?;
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
            "No compatible Media Center runtime and model. Check GPU/CPU choice and model folders.",
        )?;

        let path = PathBuf::from(m.req("id")?);
        let runner = if m["kind"] == "ct2" {
            match Worker::start(path) {
                Ok(worker) => Runner::Cuda(worker),
                Err(e) => return Self::after_cuda_failure(cfg, e),
            }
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
            name,
        })
    }
    pub fn decode(&mut self, pcm: &[u8]) -> Result<String> {
        ensure!(
            pcm.len() <= 4_000_000 && pcm.len() % 2 == 0,
            "Invalid PCM size"
        );
        self.detected = None;
        if !pcm.iter().any(|b| *b != 0) {
            return Ok(String::new());
        }
        let lang = self.cfg.req("language").unwrap_or("auto");
        if let Runner::Cuda(w) = &mut self.runner {
            let answer = match w.decode(pcm, lang) {
                Ok(result) => result,
                Err(e) => {
                    *self = Self::after_cuda_failure(&self.cfg, e)?;
                    return self.decode(pcm);
                }
            };
            self.name = "Media Center · Faster-Whisper Turbo · GPU · CUDA".to_string();
            if answer["language_probability"].as_f64().unwrap_or(1.) >= 0.45 {
                self.detected = answer.req("language").ok().map(str::to_string)
            }
            return Ok(answer.s("text").to_owned());
        }
        match &self.runner {
            Runner::Hex => {
                let dir = Temp::audio(pcm)?;
                transcribe(&dir.0.join("mic.wav"), &self.cfg, None)
            }
            Runner::Whisper(cli) => {
                let (text, err) = cli.run(pcm, lang, false, None)?;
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
pub fn test_gpu(cfg: &V) -> Result<V> {
    let mut cfg = cfg.clone();
    cfg["compute"] = json!("gpu");
    cfg["speech"] = json!("media");
    let mut dec = Decoder::new(&cfg)?;
    if matches!(dec.runner, Runner::Cuda(_)) {
        drop(dec);
        return Ok(serde_json::from_str(&output(
            cuda_command()?.arg("--selftest"),
            180,
        )?)?);
    }
    let audio: Vec<u8> = (0..16000)
        .flat_map(|i| (((i as f32 * 0.152).sin() * 2600.) as i16).to_le_bytes())
        .collect();
    dec.decode(&audio)?;
    let backend = dec.name.rsplit(" · ").next().unwrap_or("");
    Ok(
        json!({"backend":dec.name,"decoded":true,"gpu_verified":true,"accelerator":backend,"cuda_tested":backend=="CUDA"}),
    )
}
