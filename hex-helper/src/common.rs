// SPDX-License-Identifier: AGPL-3.0-only
pub use anyhow::{anyhow, bail, ensure, Context, Result};
pub use base64::{engine::general_purpose::URL_SAFE_NO_PAD as B64, Engine as _};
use ring::rand::{SecureRandom, SystemRandom};
pub use serde_json::{json, Value as V};
pub use std::{
    env,
    fs::{self, File, OpenOptions},
    io::{self, BufRead, BufReader, Read, Write},
    os::unix::{
        fs::{MetadataExt, OpenOptionsExt, PermissionsExt},
        process::CommandExt,
    },
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    sync::{
        atomic::{AtomicBool, Ordering::SeqCst},
        Arc, Mutex,
    },
    thread,
    time::{Duration, Instant},
};
pub const VERSION: &str = env!("CARGO_PKG_VERSION");
pub trait Fields {
    fn s(&self, k: &str) -> &str;
    fn n(&self, k: &str) -> i64;
    fn yes(&self, k: &str) -> bool;
    fn rows(&self) -> &[V];
    fn req(&self, k: &str) -> Result<&str>;
}
impl Fields for V {
    fn s(&self, k: &str) -> &str {
        self[k].as_str().unwrap_or_default()
    }
    fn n(&self, k: &str) -> i64 {
        self[k].as_i64().unwrap_or_default()
    }
    fn yes(&self, k: &str) -> bool {
        self[k].as_bool() == Some(true)
    }
    fn rows(&self) -> &[V] {
        self.as_array().map(|x| x.as_slice()).unwrap_or_default()
    }
    fn req(&self, k: &str) -> Result<&str> {
        self[k]
            .as_str()
            .filter(|x| !x.is_empty())
            .with_context(|| format!("Missing {k}"))
    }
}
pub fn cut(s: &str, n: usize) -> String {
    s.chars().take(n).collect()
}
pub fn plain(s: &str, n: usize) -> String {
    cut(
        &s.replace('\0', "")
            .split_whitespace()
            .collect::<Vec<_>>()
            .join(" "),
        n,
    )
}
pub fn fold(s: &str) -> String {
    s.to_lowercase().replace("i\u{307}", "i").replace('ß', "ss")
}
pub fn now() -> i64 {
    chrono::Utc::now().timestamp_millis()
}
pub fn clock(ms: i64) -> String {
    format!(
        "{:02}:{:02}:{:02}",
        ms / 3600000,
        ms / 60000 % 60,
        ms / 1000 % 60
    )
}
pub fn rand_bytes(n: usize) -> Vec<u8> {
    let mut b = vec![0; n];
    SystemRandom::new().fill(&mut b).expect("system entropy");
    b
}
pub fn token() -> String {
    B64.encode(rand_bytes(32))
}
pub fn hex_id(n: usize) -> String {
    rand_bytes(n).iter().map(|b| format!("{b:02x}")).collect()
}
pub fn home() -> PathBuf {
    PathBuf::from(env::var_os("HOME").expect("Set HOME"))
}
fn xdg(key: &str, otherwise: PathBuf) -> PathBuf {
    env::var_os(key)
        .map(PathBuf::from)
        .filter(|p| p.is_absolute())
        .unwrap_or(otherwise)
}
pub fn share() -> PathBuf {
    xdg("XDG_DATA_HOME", home().join(".local/share"))
}
pub fn data() -> PathBuf {
    share().join("jarvis/hex-helper")
}
pub fn run() -> PathBuf {
    xdg("XDG_RUNTIME_DIR", data()).join("hex-helper-run")
}
pub fn expand(name: &str) -> PathBuf {
    if name == "~" {
        home()
    } else if let Some(t) = name.strip_prefix("~/") {
        home().join(t)
    } else {
        PathBuf::from(name)
    }
}
pub fn folder(name: &str, create: bool) -> Result<PathBuf> {
    let path = expand(name);
    ensure!(path.is_absolute(), "Choose an absolute folder or use ~/");
    if create {
        fs::create_dir_all(&path)?;
    }
    ensure!(path.is_dir(), "Choose a folder");
    Ok(path.canonicalize()?)
}
pub fn private(dir: PathBuf) -> Result<PathBuf> {
    fs::create_dir_all(&dir)?;
    let m = fs::symlink_metadata(&dir)?;
    // SAFETY: getuid has no arguments or preconditions.
    ensure!(
        m.is_dir() && m.uid() == unsafe { libc::getuid() },
        "Unsafe application directory"
    );
    fs::set_permissions(&dir, fs::Permissions::from_mode(0o700))?;
    Ok(dir)
}
pub fn atomic(p: &Path, b: &[u8]) -> Result<()> {
    let t = p.with_extension(format!("{}.tmp", hex_id(8)));
    let mut f = OpenOptions::new()
        .write(true)
        .create_new(true)
        .mode(0o600)
        .open(&t)?;
    let r = f
        .write_all(b)
        .and_then(|_| f.sync_all())
        .and_then(|_| fs::rename(&t, p));
    if r.is_err() {
        let _ = fs::remove_file(t);
    }
    Ok(r?)
}
pub fn new_file(dir: &Path, stem: &str, fmt: &str) -> Result<(File, PathBuf)> {
    ensure!(
        matches!(
            fmt,
            "txt" | "md" | "srt" | "json" | "wav" | "docx" | "pptx" | "html"
        ),
        "Unknown format"
    );
    let name = regex::Regex::new(r"[^\w .()-]+")?.replace_all(stem, "-");
    let mut base = name.trim_matches([' ', '.', '-']).to_owned();
    while base.len() > 170 {
        base.pop();
    }
    if base.is_empty() {
        base = "Transcript".into()
    }
    for n in 0..1000 {
        let suffix = if n == 0 {
            String::new()
        } else {
            format!(" ({n})")
        };
        let path = dir.join(format!("{base}{suffix}.{fmt}"));
        match OpenOptions::new()
            .create_new(true)
            .write(true)
            .mode(0o600)
            .open(&path)
        {
            Ok(f) => return Ok((f, path)),
            Err(e) if e.kind() == io::ErrorKind::AlreadyExists => continue,
            Err(e) => return Err(e.into()),
        }
    }
    bail!("Choose a different file name")
}
pub fn exe(name: &str) -> Option<PathBuf> {
    env::split_paths(&env::var_os("PATH")?)
        .map(|p| p.join(name))
        .find(|p| executable(p))
}
pub fn executable(p: &Path) -> bool {
    p.metadata()
        .is_ok_and(|m| m.is_file() && m.mode() & 0o111 != 0)
}
pub fn detached(c: &mut Command) -> &mut Command {
    c.stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .env_remove("HEX_HELPER_MODEL_KEY");
    // SAFETY: setsid is async-signal safe, with no captures or shared memory.
    unsafe {
        c.pre_exec(|| {
            if libc::setsid() == -1 {
                Err(io::Error::last_os_error())
            } else {
                Ok(())
            }
        })
    }
}
pub fn spawn_background(c: &mut Command) -> Result<()> {
    let mut p = detached(c).spawn()?;
    thread::spawn(move || {
        let _ = p.wait();
    });
    Ok(())
}
pub struct Managed(pub Child);
impl Managed {
    pub fn stop(&mut self) {
        if matches!(self.0.try_wait(), Ok(Some(_))) {
            return;
        }
        // SAFETY: the live child was started in its own process group.
        unsafe {
            libc::kill(-(self.0.id() as i32), libc::SIGTERM);
        }
        for _ in 0..50 {
            if matches!(self.0.try_wait(), Ok(Some(_))) {
                return;
            }
            thread::sleep(Duration::from_millis(20));
        }
        unsafe {
            libc::kill(-(self.0.id() as i32), libc::SIGKILL);
        }
        let _ = self.0.kill();
        let _ = self.0.wait();
    }
}
impl Drop for Managed {
    fn drop(&mut self) {
        self.stop();
    }
}
pub fn command(
    c: &mut Command,
    timeout: u64,
    cancel: Option<&AtomicBool>,
) -> Result<(i32, String, String)> {
    let mut proc = Managed(
        c.process_group(0)
            .stdin(Stdio::null())
            .env_remove("HEX_HELPER_MODEL_KEY")
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()?,
    );
    fn drain(
        mut pipe: impl Read + Send + 'static,
        limit: usize,
    ) -> thread::JoinHandle<Result<String>> {
        thread::spawn(move || {
            let mut buf = Vec::new();
            pipe.by_ref().take(limit as u64).read_to_end(&mut buf)?;
            io::copy(&mut pipe, &mut io::sink())?;
            ensure!(buf.len() < limit, "Output too large");
            Ok(String::from_utf8_lossy(&buf).trim().to_owned())
        })
    }
    let stdout = drain(proc.0.stdout.take().unwrap(), 32 << 20);
    let stderr = drain(proc.0.stderr.take().unwrap(), 1 << 20);
    let start = Instant::now();
    let code = loop {
        if let Some(status) = proc.0.try_wait()? {
            break status.code().unwrap_or(-1);
        }
        ensure!(!cancel.is_some_and(|x| x.load(SeqCst)), "Import cancelled");
        ensure!(start.elapsed().as_secs() < timeout, "Command timed out");
        thread::sleep(Duration::from_millis(20));
    };
    Ok((
        code,
        stdout
            .join()
            .map_err(|_| anyhow!("Command read failed"))??,
        stderr
            .join()
            .map_err(|_| anyhow!("Command read failed"))??,
    ))
}
pub fn output(c: &mut Command, timeout: u64) -> Result<String> {
    let (code, s, _) = command(c, timeout, None)?;
    ensure!(code == 0, "Command failed");
    Ok(s)
}
pub fn read_json(p: &Path) -> Result<V> {
    Ok(serde_json::from_slice(&fs::read(p)?)?)
}
pub fn port(v: &V) -> Result<u16> {
    let x = v.n("port");
    ensure!((1..=65535).contains(&x), "Invalid port");
    Ok(x as u16)
}
pub fn agent(seconds: u64) -> ureq::Agent {
    ureq::AgentBuilder::new()
        .redirects(0)
        .timeout_connect(Duration::from_secs(8))
        .timeout_read(Duration::from_secs(seconds))
        .timeout_write(Duration::from_secs(seconds))
        .build()
}
pub fn body(res: ureq::Response, limit: u64) -> Result<Vec<u8>> {
    let mut b = vec![];
    res.into_reader().take(limit + 1).read_to_end(&mut b)?;
    ensure!(b.len() as u64 <= limit, "Reply too large");
    Ok(b)
}
pub fn read_response(res: ureq::Response) -> Result<V> {
    let b = body(res, 16 << 20)?;
    Ok(if b.is_empty() {
        json!({})
    } else {
        serde_json::from_slice(&b)?
    })
}
pub fn check_key(key: &str) -> Result<&str> {
    ensure!(
        !key.is_empty() && key.len() < 30000 && key.bytes().all(|b| b.is_ascii_graphic()),
        "Invalid credential"
    );
    Ok(key)
}
pub fn lang(code: &str) -> Result<&'static str> {
    Ok(match code {
        "tr" => "Turkish",
        "en" => "English",
        "de" => "German",
        "fr" => "French",
        "es" => "Spanish",
        "auto" => "the transcript language",
        _ => bail!("Invalid language"),
    })
}
