// SPDX-License-Identifier: AGPL-3.0-only
pub use anyhow::{anyhow, bail, ensure, Context, Result};
pub use base64::{engine::general_purpose::URL_SAFE_NO_PAD as B64, Engine as _};
use ring::rand::{SecureRandom, SystemRandom};
pub use serde_json::{json, Value as V};
#[cfg(unix)]
pub use std::os::unix::{
    fs::{MetadataExt, OpenOptionsExt, PermissionsExt},
    process::CommandExt,
};
pub use std::{
    env,
    fs::{self, File, OpenOptions},
    io::{self, BufRead, BufReader, Read, Write},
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
    #[cfg(windows)]
    let key = "USERPROFILE";
    #[cfg(not(windows))]
    let key = "HOME";
    PathBuf::from(env::var_os(key).expect("A user profile is required"))
}
fn xdg(key: &str, otherwise: PathBuf) -> PathBuf {
    env::var_os(key)
        .map(PathBuf::from)
        .filter(|p| p.is_absolute())
        .unwrap_or(otherwise)
}
pub fn share() -> PathBuf {
    #[cfg(windows)]
    {
        xdg("LOCALAPPDATA", home().join("AppData/Local"))
    }
    #[cfg(target_os = "macos")]
    {
        home().join("Library/Application Support")
    }
    #[cfg(not(any(windows, target_os = "macos")))]
    {
        xdg("XDG_DATA_HOME", home().join(".local/share"))
    }
}
pub fn data() -> PathBuf {
    share().join("jarvis/hex-helper")
}
pub fn run() -> PathBuf {
    #[cfg(windows)]
    let base = data();
    #[cfg(not(windows))]
    let base = xdg("XDG_RUNTIME_DIR", data());
    base.join("hex-helper-run")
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
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        ensure!(
            m.is_dir() && m.file_attributes() & 0x400 == 0,
            "Unsafe application directory"
        );
    }
    #[cfg(unix)]
    // SAFETY: getuid has no arguments or preconditions.
    ensure!(
        m.is_dir() && m.uid() == unsafe { libc::getuid() },
        "Unsafe application directory"
    );
    #[cfg(unix)]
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
pub fn binary(path: PathBuf) -> PathBuf {
    if cfg!(windows) && path.extension().is_none() {
        path.with_extension("exe")
    } else {
        path
    }
}
pub fn exe(name: &str) -> Option<PathBuf> {
    let path = env::var_os("PATH").unwrap_or_default();
    let mut dirs: Vec<_> = env::split_paths(&path)
        .filter(|p| p.is_absolute())
        .collect();
    if cfg!(target_os = "macos") {
        dirs.extend([
            PathBuf::from("/opt/homebrew/bin"),
            PathBuf::from("/usr/local/bin"),
        ]);
    }
    dirs.into_iter()
        .map(|p| binary(p.join(name)))
        .find(|p| executable(p))
}
pub fn executable(p: &Path) -> bool {
    #[cfg(windows)]
    {
        p.is_file()
            && p.extension()
                .and_then(|v| v.to_str())
                .is_some_and(|s| s.eq_ignore_ascii_case("exe"))
    }
    #[cfg(unix)]
    p.metadata()
        .is_ok_and(|m| m.is_file() && m.mode() & 0o111 != 0)
}
pub fn detached(c: &mut Command) -> &mut Command {
    c.stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .env_remove("HEX_HELPER_MODEL_KEY");
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        c.creation_flags(0x08000000 | 0x00000200)
    }
    #[cfg(unix)]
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
        #[cfg(unix)]
        {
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
// Use only for private children owned for their entire lifetime by the
// spawning thread. The desktop service and shared servers must stay independent.
pub fn owned_child(c: &mut Command) -> &mut Command {
    c.process_group(0);
    #[cfg(target_os = "linux")]
    {
        let parent = std::process::id() as libc::pid_t;
        // SAFETY: only async-signal-safe syscalls between fork and exec.
        // If a browser forcibly terminates its native host, do not orphan a GPU worker.
        unsafe {
            c.pre_exec(move || {
                if libc::prctl(libc::PR_SET_PDEATHSIG, libc::SIGKILL, 0, 0, 0) != 0 {
                    return Err(io::Error::last_os_error());
                }
                if libc::getppid() != parent {
                    return Err(io::Error::from_raw_os_error(libc::ECANCELED));
                }
                Ok(())
            });
        }
    }
    c
}

// Serialize on a separate thread. A cold CUDA process can stop reading its
// input before the first 128 kB PCM request fits into the pipe. Keep the child
// handle on the session thread so cancellation can always close both pipes.
pub struct LineWorker {
    _child: Managed,
    input: std::sync::mpsc::SyncSender<V>,
    output: std::sync::mpsc::Receiver<String>,
}
impl LineWorker {
    pub fn spawn(cmd: &mut Command) -> Result<Self> {
        use std::sync::mpsc;
        let mut child = Managed(
            owned_child(cmd)
                .stdin(Stdio::piped())
                .stdout(Stdio::piped())
                .stderr(Stdio::null())
                .env_remove("HEX_HELPER_MODEL_KEY")
                .spawn()?,
        );
        let mut stdin = child.0.stdin.take().context("Missing worker input")?;
        let stdout = child.0.stdout.take().context("Missing worker output")?;
        let (input, requests) = mpsc::sync_channel::<V>(1);
        let (replies, output) = mpsc::sync_channel(2);
        thread::spawn(move || {
            for request in requests {
                if writeln!(stdin, "{request}").and_then(|_| stdin.flush()).is_err() {
                    break;
                }
            }
        });
        thread::spawn(move || {
            for line in BufReader::new(stdout).lines().map_while(Result::ok) {
                if line.len() > 100_000 || replies.send(line).is_err() {
                    break;
                }
            }
        });
        Ok(Self { _child: child, input, output })
    }

    pub fn request(&mut self, data: V, cancel: Option<&AtomicBool>, timeout: u64) -> Result<V> {
        use std::sync::mpsc::RecvTimeoutError;
        let stopped = || cancel.is_some_and(|flag| flag.load(SeqCst));
        ensure!(!stopped(), "Session stopped");
        self.input.try_send(data).map_err(|_| anyhow!("Worker input closed"))?;
        let deadline = Instant::now() + Duration::from_secs(timeout);
        loop {
            ensure!(!stopped(), "Session stopped");
            ensure!(Instant::now() < deadline, "Worker timed out");
            match self.output.recv_timeout(Duration::from_millis(35)) {
                Ok(line) => {
                    ensure!(!stopped(), "Session stopped");
                    return Ok(serde_json::from_str(&line)?);
                }
                Err(RecvTimeoutError::Timeout) => (),
                Err(RecvTimeoutError::Disconnected) => bail!("Worker exited"),
            }
        }
    }
}

pub fn command(
    c: &mut Command,
    timeout: u64,
    cancel: Option<&AtomicBool>,
) -> Result<(i32, String, String)> {
    ensure!(!cancel.is_some_and(|x| x.load(SeqCst)), "Command cancelled");
    let mut proc = Managed(
        owned_child(c)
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

// Windows creates private files with the user's inherited profile ACL.
#[cfg(windows)]
pub trait PrivateMode {
    fn mode(&mut self, mode: u32) -> &mut Self;
}
#[cfg(windows)]
impl PrivateMode for OpenOptions {
    fn mode(&mut self, _: u32) -> &mut Self {
        self
    }
}
#[cfg(windows)]
pub trait ChildGroup {
    fn process_group(&mut self, id: i32) -> &mut Self;
}
#[cfg(windows)]
impl ChildGroup for Command {
    fn process_group(&mut self, _: i32) -> &mut Self {
        use std::os::windows::process::CommandExt;
        self.creation_flags(0x08000000 | 0x00000200)
    }
}
pub fn open_default(value: impl AsRef<std::ffi::OsStr>) -> Result<()> {
    #[cfg(windows)]
    {
        use std::os::windows::ffi::OsStrExt;
        #[link(name = "shell32")]
        extern "system" {
            fn ShellExecuteW(
                hwnd: usize,
                op: *const u16,
                file: *const u16,
                args: *const u16,
                dir: *const u16,
                show: i32,
            ) -> isize;
        }
        let wide: Vec<u16> = value.as_ref().encode_wide().chain([0]).collect();
        let null = std::ptr::null();
        // SAFETY: wide is NUL terminated and remains alive throughout the call.
        ensure!(
            unsafe { ShellExecuteW(0, null, wide.as_ptr(), null, null, 1) } > 32,
            "No default application"
        );
        Ok(())
    }
    #[cfg(unix)]
    {
        spawn_background(
            Command::new(if cfg!(target_os = "macos") {
                "/usr/bin/open"
            } else {
                "xdg-open"
            })
            .arg(value),
        )
    }
}
