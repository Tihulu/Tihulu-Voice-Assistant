// SPDX-License-Identifier: AGPL-3.0-only
mod accelerator;
mod accounts;
mod audio;
mod browser;
mod browser_link;
mod common;
mod documents;
mod layout;
mod market;
mod mcp;
mod media;
mod memory;
mod monitor;
#[cfg(any(test, not(target_os = "linux")))]
mod portable_audio;
mod providers;
#[cfg(target_os = "linux")]
mod registration;
#[cfg(not(target_os = "linux"))]
#[path = "portable.rs"]
mod registration;
mod server;
mod store;
mod studio;
mod subtitles;

use clap::{Args, Parser, Subcommand};
use common::*;

#[derive(Parser)]
#[command(
    name = "hex-helper",
    about = "Jarvis · Hex Helper • Rust desktop transcription, captions and documents",
    disable_version_flag = true
)]
struct Cli {
    #[arg(long, short = 'V')]
    version: bool,
    #[command(subcommand)]
    cmd: Option<Action>,
}
#[derive(Subcommand)]
enum Action {
    /// Open the desktop
    Gui,
    /// Run headlessly until shutdown
    Engine {
        #[arg(long, hide = true)]
        desktop: bool,
    },
    /// Read explicitly shared sessions using MCP stdio
    Mcp,
    Opencode {
        #[arg(long)]
        v1: bool,
    },
    /// Print the configured local browser extension paths
    Browsers,
    /// Inspect local browser registrations and desktop link availability (never prints keys)
    BrowserCheck {
        /// Full Profile Path shown by brave://version
        #[arg(long)]
        profile_path: Option<String>,
    },
    /// Repair managed browser records and open the local caption service
    BrowserRepair {
        #[arg(long)]
        profile_path: Option<String>,
        #[arg(long)]
        no_start: bool,
    },
    #[command(hide = true)]
    Native,
    #[command(hide = true)]
    CaptionTranslator,
    Connections,
    Doctor,
    Devices,
    Status,
    Toggle,
    Pause,
    Resume,
    Stop,
    Shutdown,
    /// Used only by the per-user installer, before activating a staged version
    #[command(hide = true)]
    PrepareUpgrade,
    /// Inspect installed Media Center engines and GPU
    Media,
    /// Inspect local speech resources without launching the desktop or loading a model
    SpeechInventory,
    /// Run the selected local GPU backend with synthetic audio
    TestGpu,
    /// Verify a local GPU with synthetic caption audio, without opening a browser
    GpuCheck {
        /// Reproduce the Turkish to English Whisper caption path
        #[arg(long)]
        english: bool,
    },
    Watch {
        #[arg(long)]
        text: bool,
    },
    Clip {
        seconds: u32,
    },
    Excerpt {
        seconds: u32,
        #[arg(long)]
        id: Option<String>,
        #[arg(long)]
        save: bool,
    },
    Mark {
        #[arg(default_value = "Bookmark")]
        label: String,
    },
    List {
        #[arg(default_value = "")]
        query: String,
    },
    Read {
        id: String,
        #[arg(long, default_value_t = 0)]
        after: u64,
    },
    /// Start recording a mic, PC output or both
    Start {
        #[arg(long)]
        folder: Option<String>,
        #[arg(long)]
        title: Option<String>,
        #[arg(long)]
        language: Option<String>,
        #[arg(long)]
        stt: Option<String>,
        #[arg(long)]
        device: Option<String>,
        /// An output monitor ID from the devices command
        #[arg(long)]
        monitor: Option<String>,
        #[arg(long)]
        file: Option<String>,
        #[arg(long, default_value_t = 0)]
        buffer: u32,
        #[arg(long)]
        format: Option<String>,
        #[arg(long)]
        mode: Option<String>,
        #[arg(long,default_value="mic",value_parser=["mic","system","mix"])]
        input: Option<String>,
        #[arg(long,value_parser=["hex","media"])]
        speech: Option<String>,
        #[arg(long)]
        media_model: Option<String>,
        #[arg(long,value_parser=["auto","cpu","gpu"])]
        compute: Option<String>,
        #[arg(long)]
        chunk: Option<u32>,
        #[arg(long)]
        delay: Option<u32>,
    },
    /// Produce a report, slides, interactive website or a reusable draft
    Compose(Box<Compose>),
}
#[derive(Args)]
#[group(required = true, multiple = true)]
struct Compose {
    #[arg(long, required_unless_present = "input", conflicts_with = "input")]
    id: Option<String>,
    #[arg(long, required_unless_present = "id", conflicts_with = "id")]
    input: Option<String>,
    #[arg(long, default_value = "offline")]
    provider: String,
    #[arg(long, default_value = "general")]
    mode: String,
    #[arg(long, default_value = "en")]
    lang: String,
    #[arg(long, default_value = "ink")]
    theme: String,
    #[arg(long, default_value_t = 5)]
    size: usize,
    #[arg(long,value_parser=["report","slides","draft","markdown","handoff","brief","web"])]
    format: Vec<String>,
    #[arg(long, default_value_t = 1337)]
    port: u16,
    #[arg(long, default_value = "")]
    model: String,
    #[arg(long)]
    title: Option<String>,
    #[arg(long, default_value = "")]
    instructions: String,
    #[arg(long, default_value = "")]
    project: String,
    #[arg(long, default_value = "")]
    profile: String,
    #[arg(long)]
    folder: Option<String>,
    #[arg(long)]
    evidence: bool,
    #[arg(long)]
    allow_cloud: bool,
    #[arg(long)]
    mask: bool,
    /// Search only this explicit query. Requires --allow-search
    #[arg(long, requires = "allow_search")]
    research: Option<String>,
    #[arg(long,value_parser=["wiki","crossref","openai"],default_value="wiki")]
    search_engine: String,
    #[arg(long)]
    allow_search: bool,
}
fn call(op: &str, a: V) -> Result<V> {
    let info = read_json(&server::discovery()).context("Engine offline. Open Hex Helper first.")?;
    let seconds = match op {
        "status" => 2,
        "test-gpu" => 240,
        _ => 40,
    };
    let req = agent(seconds)
        .post(&format!("http://127.0.0.1:{}/api/{op}", port(&info)?))
        .set("Content-Type", "application/json")
        .set(
            "Authorization",
            &format!("Bearer {}", check_key(info.req("token")?)?),
        );
    match req.send_string(&a.to_string()) {
        Ok(response) => read_response(response),
        Err(ureq::Error::Status(_, r)) => bail!("{}", read_response(r)?.s("error")),
        _ => bail!("Cannot reach Hex Helper engine"),
    }
}
fn launch(desktop: bool) -> Result<()> {
    if call("status", json!({})).is_ok() {
        return Ok(());
    }
    private(data())?;
    private(run())?;
    let mut opts = OpenOptions::new();
    #[cfg(unix)]
    opts.custom_flags(libc::O_NOFOLLOW);
    let path = run().join("engine.log");
    ensure!(!path.is_symlink(), "Unsafe log path");
    let log = opts.append(true).create(true).open(path)?;
    let mut c = Command::new(env::current_exe()?);
    c.arg("engine");
    if desktop {
        c.arg("--desktop");
    }
    let mut child = detached(&mut c)
        .stdout(log.try_clone()?)
        .stderr(log)
        .spawn()?;
    for _ in 0..100 {
        thread::sleep(Duration::from_millis(50));
        if call("status", json!({})).is_ok() {
            thread::spawn(move || {
                let _ = child.wait();
            });
            return Ok(());
        }
        if child.try_wait()?.is_some() {
            break;
        }
    }
    bail!("Engine did not start. See {}/engine.log", run().display())
}
fn gui() -> Result<()> {
    launch(true)?;
    let info = read_json(&server::discovery())?;
    let file = run().join("open.html");
    let url = format!("http://127.0.0.1:{}/#{}", port(&info)?, info.req("token")?);
    atomic(&file,format!(r#"<!doctype html><meta charset="utf-8"><meta name="referrer" content="no-referrer"><meta http-equiv="refresh" content="0;url={url}"><title>Hex Helper</title>"#).as_bytes())?;
    #[cfg(not(target_os = "linux"))]
    {
        open_default(&file)
    }
    #[cfg(target_os = "linux")]
    {
        let link = format!(
            "file://{}",
            file.to_string_lossy()
                .replace('%', "%25")
                .replace('#', "%23")
                .replace(' ', "%20")
                .replace('?', "%3F")
        );
        if env::var("HEX_HELPER_BROWSER").unwrap_or_default() != "default" {
            if let Some(app) = [
                "brave-browser",
                "brave-browser-stable",
                "google-chrome",
                "google-chrome-stable",
                "chromium",
                "chromium-browser",
            ]
            .iter()
            .find_map(|s| exe(s))
            {
                return spawn_background(Command::new(app).args([
                    "--class=HexHelper",
                    &format!("--app={link}"),
                    "--window-size=1280,840",
                ]));
            }
        }
        open_default(link)
    }
}
fn absolute(s: &str) -> Result<PathBuf> {
    Ok(env::current_dir()?.join(expand(s)))
}
fn produce(mut a: Compose) -> Result<()> {
    let external = providers::cloud(&a.provider);
    ensure!(
        !external || a.allow_cloud,
        "This sends text externally. Pass --allow-cloud to proceed."
    );
    ensure!(
        a.provider == "offline" || !a.model.trim().is_empty(),
        "Choose --model ID"
    );
    launch(false)?;
    let mut dest = env::current_dir()?;
    let text = if let Some(id) = a.id {
        let item = store::all(&id)?;
        let s = &item["session"];
        dest = PathBuf::from(s.s("path"))
            .parent()
            .context("Missing folder")?
            .into();
        a.title.get_or_insert(s.s("title").into());
        item["rows"]
            .rows()
            .iter()
            .map(|r| {
                if s["source"] == "file" {
                    r.s("text").into()
                } else {
                    format!("[{}] {}", clock(r.n("start")), r.s("text"))
                }
            })
            .collect::<Vec<_>>()
            .join("\n")
    } else {
        let mut s = String::new();
        let path = a.input.context("Choose --input")?;
        if path == "-" {
            io::stdin().take(400_000).read_to_string(&mut s)?;
        } else {
            let path = expand(&path);
            a.title.get_or_insert(
                path.file_stem()
                    .unwrap_or_default()
                    .to_string_lossy()
                    .to_string(),
            );
            File::open(path)?.take(400_000).read_to_string(&mut s)?;
        }
        s
    };
    if let Some(f) = a.folder {
        dest = absolute(&f)?
    }
    let mut args = json!({"source":text,"title":a.title.unwrap_or_default(),"guidance":a.instructions,"provider":a.provider,"model":a.model,"mode":a.mode,"size":a.size,"lang":a.lang,"project":a.project,"profile":a.profile,"port":a.port,"allowCloud":a.allow_cloud,"mask":a.mask});
    if matches!(
        a.provider.as_str(),
        "openai" | "deepseek" | "router" | "claude" | "gemini" | "local"
    ) {
        args["key"] = json!(env::var("HEX_HELPER_MODEL_KEY").unwrap_or_default())
    }
    if a.provider == "managed" {
        args["port"] = call("connections", json!({}))?["runtime"]["port"].clone()
    }
    if let Some(q) = a.research {
        args["web"]=providers::research(&json!({"query":q,"engine":a.search_engine,"lang":a.lang,"allowSearch":a.allow_search,"provider":a.provider,"key":args["key"],"model":a.model}))?["items"].clone();
    }
    let cancelled = Arc::new(AtomicBool::new(false));
    signal_hook::flag::register(libc::SIGINT, cancelled.clone())?;
    let mut ticket = call("compose", args)?;
    let result = loop {
        if cancelled.load(SeqCst) {
            ticket["cancel"] = json!(true)
        }
        let s = call("production", ticket.clone())?;
        if s["state"] != "running" {
            break s;
        }
        thread::sleep(Duration::from_millis(200))
    };
    ensure!(
        result["state"] == "ready",
        "{}",
        result.req("message").unwrap_or("Cancelled")
    );
    ensure!(
        result["draft"].is_object(),
        "Unstructured reply. Try the desktop editor."
    );
    if a.format.is_empty() {
        a.format.push("report".into())
    }
    let mut seen = std::collections::HashSet::new();
    for kind in a.format {
        if seen.insert(kind.clone()) {
            println!(
                "{}",
                call(
                    "publish-file",
                    json!({"draft":result["draft"],"folder":dest,"format":kind,"theme":a.theme,"evidence":a.evidence})
                )?
            )
        }
    }
    Ok(())
}
fn watch(text: bool) -> Result<()> {
    let mut id = String::new();
    let mut seq = 0;
    let mut prev = V::Null;
    loop {
        let mut job = call("status", json!({}))?;
        if job.s("id") != id {
            id = job.s("id").into();
            seq = 0
        }
        if !id.is_empty() {
            let page = call("read", json!({"id":id,"after":seq}))?;
            for row in page["rows"].rows() {
                seq = row.n("seq");
                if text {
                    println!("[{}] {}", clock(row.n("start")), row.s("text"))
                } else {
                    let mut v = row.clone();
                    v["id"] = json!(id);
                    v["type"] = json!("entry");
                    println!("{v}")
                }
            }
            if page.yes("more") {
                continue;
            }
        }
        let key = json!([id, job["state"], job["draft"]]);
        if !text && prev != key {
            job["type"] = json!("status");
            println!("{job}");
            prev = key
        }
        io::stdout().flush()?;
        thread::sleep(Duration::from_millis(400));
    }
}
fn main() -> Result<()> {
    #[cfg(unix)]
    // SAFETY: set the local file mode before starting any thread.
    unsafe {
        libc::umask(0o077);
    }
    let args = Cli::parse();
    if args.version {
        println!("{VERSION}");
        return Ok(());
    }
    let empty = json!({});
    let (op, body) = match args.cmd.unwrap_or(Action::Gui) {
        Action::Gui => return gui(),
        Action::Engine { desktop } => return server::serve(desktop),
        Action::Mcp => return mcp::serve(),
        Action::Opencode { v1 } => {
            println!("{}", serde_json::to_string_pretty(&mcp::config(v1))?);
            return Ok(());
        }
        Action::Watch { text } => return watch(text),
        Action::Compose(a) => return produce(*a),
        Action::Native => return browser::host(),
        Action::CaptionTranslator => return subtitles::local_worker(),
        Action::Browsers => {
            println!("{}", browser::locations());
            return Ok(());
        }
        Action::BrowserCheck { profile_path } => {
            println!(
                "{}",
                serde_json::to_string_pretty(&registration::inspect(
                    profile_path.as_deref(),
                    false
                )?)?
            );
            return Ok(());
        }
        Action::BrowserRepair {
            profile_path,
            no_start,
        } => {
            let info = registration::inspect(profile_path.as_deref(), true)?;
            if no_start {
                #[cfg(not(target_os = "linux"))]
                println!("{}", browser::locations());
                #[cfg(target_os = "linux")]
                println!(
                    "Registered {} browser hosts. Run hex-helper browser-check for details.",
                    info["registered"].rows().len()
                );
                if let Ok(folder) = info.req("flatpakBrave") {
                    println!("Brave Flatpak → Load unpacked → {folder}");
                }
                for warning in info["warnings"].rows() {
                    eprintln!("{}", warning.as_str().unwrap_or_default());
                }
            } else {
                launch(false)?;
                println!(
                    "{}",
                    serde_json::to_string_pretty(&registration::inspect(
                        profile_path.as_deref(),
                        false
                    )?)?
                );
                if call("status", json!({}))?.s("version") != VERSION {
                    eprintln!("Finish any recording, quit the previous engine and run browser-repair again.");
                }
            }
            return Ok(());
        }
        Action::Doctor => {
            let mut d = audio::devices();
            d["version"] = json!(VERSION);
            d["hex"] = json!(media::hex());
            d["opencode"] = json!(exe("opencode"));
            d["browser"] = if cfg!(target_os = "linux") {
                json!(exe("xdg-open"))
            } else {
                json!("system")
            };
            d["gpu"] = media::gpu();
            d["media"] = media::inventory();
            println!("{d}");
            return Ok(());
        }
        Action::Connections => {
            launch(false)?;
            ("connections", empty)
        }
        Action::SpeechInventory => {
            println!("{}", media::inventory());
            return Ok(());
        }
        Action::Media => {
            launch(false)?;
            ("media", empty)
        }
        Action::TestGpu => {
            launch(false)?;
            ("test-gpu", empty)
        }
        Action::GpuCheck { english } => {
            let hw = media::gpu();
            let names = hw.s("description");
            let inv = media::inventory();
            let kinds = inv["accelerators"]
                .rows()
                .iter()
                .filter_map(|v| v.as_str())
                .map(|s| if s == "Auto" { "Whisper CLI" } else { s })
                .collect::<Vec<_>>();
            println!(
                "Hex Helper {VERSION} · {}",
                if names.is_empty() {
                    "No GPU name reported"
                } else {
                    names
                }
            );
            println!(
                "Whisper backends · {}",
                if kinds.is_empty() {
                    String::from("none")
                } else {
                    kinds.join(" / ")
                }
            );
            // An installer can run this probe before the first engine start.
            // Initializing the journal here would interrupt active sessions.
            let cfg = if store::db_path().try_exists()?
                && store::db(true)?.table_exists(None, "preferences")?
            {
                store::prefs(&json!({}), false)?
            } else {
                json!({})
            };
            let check = media::test_gpu(&cfg, english)?;
            let name = if check.s("backend").is_empty() {
                "GPU · CUDA"
            } else {
                check.s("backend")
            };
            println!(
                "PASS · {name} · {}",
                if english {
                    "Whisper TR → EN"
                } else {
                    "Speech recognition"
                }
            );
            return Ok(());
        }
        Action::PrepareUpgrade => {
            let Ok(status) = call("status", json!({})) else {
                return Ok(());
            };
            // 0.7.x reports the recording state but not background caption jobs.
            ensure!(
                matches!(status.s("state"), "idle" | "done" | "error") && status["busy"] != true,
                "Hex Helper is busy. Finish the current session, then run the installer again."
            );
            if status.s("version") == VERSION {
                return Ok(());
            }
            ensure!(
                !status.s("version").is_empty(),
                "Quit the old engine before upgrading."
            );
            call("shutdown", json!({"ifIdle":true}))?;
            for _ in 0..100 {
                thread::sleep(Duration::from_millis(60));
                if !server::discovery().exists() {
                    println!("Stopped the idle Hex Helper engine.");
                    return Ok(());
                }
            }
            bail!("The previous engine is still closing. Retry the installer shortly.")
        }
        Action::Status => ("status", empty),
        Action::Stop => ("stop", empty),
        Action::Devices => ("devices", empty),
        Action::Pause => ("pause", empty),
        Action::Resume => ("resume", empty),
        Action::Shutdown => ("shutdown", empty),
        Action::Toggle => {
            launch(false)?;
            ("toggle", empty)
        }
        Action::List { query } => ("list", json!({"query":query})),
        Action::Read { id, after } => ("read", json!({"id":id,"after":after})),
        Action::Clip { seconds } => ("clip", json!({"seconds":seconds})),
        Action::Excerpt { seconds, id, save } => {
            ("excerpt", json!({"seconds":seconds,"id":id,"save":save}))
        }
        Action::Mark { label } => ("mark", json!({"label":label})),
        Action::Start {
            folder,
            title,
            language,
            stt,
            device,
            monitor,
            file,
            format,
            mode,
            buffer,
            input,
            speech,
            compute,
            chunk,
            delay,
            media_model,
        } => {
            let mut settings = json!({"folder":folder.as_deref().map(absolute).transpose()?,"title":title,"language":language,"stt":stt,"device":device,"monitor":monitor,"fmt":format,"mode":mode,"input":input,"speech":speech,"compute":compute,"chunk":chunk,"delay":delay,"mediaModel":media_model});
            settings
                .as_object_mut()
                .unwrap()
                .retain(|_, v| !v.is_null());
            launch(false)?;
            (
                "start",
                json!({"settings":settings,"buffer":buffer,"file":file.as_deref().map(absolute).transpose()?}),
            )
        }
    };
    let value = call(op, body)?;
    println!("{value}");
    if op == "toggle" && exe("notify-send").is_some() {
        let _ = spawn_background(Command::new("notify-send").args([
            "Hex Helper",
            if value["state"] == "finishing" {
                "Saving transcript"
            } else {
                "Recording started"
            },
        ]));
    }
    Ok(())
}
