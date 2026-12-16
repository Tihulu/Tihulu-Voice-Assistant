// SPDX-License-Identifier: AGPL-3.0-only
//! Desktop-only, opt-in installation. The extension sees opaque model keys.
//! Never accept filenames, arbitrary download URLs or shell commands from a client.
use crate::{common::*, media};
use ring::digest::{Context as Hash, SHA256};
use std::collections::BTreeMap;
use std::sync::atomic::AtomicBool;

static INSTALLING: AtomicBool = AtomicBool::new(false);
pub fn busy() -> bool {
    INSTALLING.load(SeqCst)
}

struct Item {
    id: &'static str,
    file: &'static str,
    title: &'static str,
    mb: u32,
    sha: &'static str,
}
impl Item {
    fn speech(&self) -> bool {
        self.file.ends_with(".bin")
    }
    fn url(&self) -> String {
        if self.speech() {
            format!(
                "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/{}",
                self.file
            )
        } else {
            format!("https://argos-net.com/v1/{}", self.file)
        }
    }
}
const ITEMS: &[Item] = &[
    Item {
        id: "tiny-q5",
        file: "ggml-tiny-q5_1.bin",
        title: "Whisper Tiny · Q5",
        mb: 32,
        sha: "818710568da3ca15689e31a743197b520007872ff9576237bda97bd1b469c3d7",
    },
    Item {
        id: "tiny",
        file: "ggml-tiny.bin",
        title: "Whisper Tiny",
        mb: 78,
        sha: "be07e048e1e599ad46341c8d2a135645097a538221678b7acdd1b1919c6e1b21",
    },
    Item {
        id: "small",
        file: "ggml-small.bin",
        title: "Whisper Small",
        mb: 488,
        sha: "1be3a9b2063867b937e64e2ec7483364a79917e157fa98c5d94b5c1fffea987b",
    },
    Item {
        id: "tr-en",
        file: "translate-tr_en-1_5.argosmodel",
        title: "Argos · TR → EN",
        mb: 121,
        sha: "15217905586561fac843efb5730aabff9a1534d5a9aa3f6ebcc0f9641394ac2d",
    },
    Item {
        id: "en-tr",
        file: "translate-en_tr-1_5.argosmodel",
        title: "Argos · EN → TR",
        mb: 125,
        sha: "2d553a00880a0c21dea5b1c375535659e6bf18c9bf2ce9847c2a2fd2ff50316a",
    },
    Item {
        id: "de-en",
        file: "translate-de_en-1_3.argosmodel",
        title: "Argos · DE → EN",
        mb: 151,
        sha: "becc2b0011f8249fcb89be9ecb75ba0d876b1fab93c28ee6ff0420936897d637",
    },
    Item {
        id: "en-de",
        file: "translate-en_de-1_3.argosmodel",
        title: "Argos · EN → DE",
        mb: 151,
        sha: "6cd847f0c06c9c66013e6b0932e07fd54a6d90894659c02bf6c5247b72fb25b1",
    },
];
fn interpreter(venv: &Path) -> PathBuf {
    venv.join(if cfg!(windows) {
        "Scripts/python.exe"
    } else {
        "bin/python3"
    })
}
pub fn python() -> Option<PathBuf> {
    let dir = data().join("translation-runtime-v1");
    if dir.join(".hex-ready").is_file() && executable(&interpreter(&dir)) {
        return Some(interpreter(&dir));
    }
    None
}
pub type Pairs = BTreeMap<String, PathBuf>;
pub fn pairs() -> Pairs {
    let mut found = Pairs::new();
    let mut roots = vec![
        data().join("translation-pairs"),
        share().join("argos-translate/packages"),
    ];
    if let Some(d) = env::var_os("ARGOS_PACKAGES_DIR")
        .map(PathBuf::from)
        .filter(|p| p.is_absolute())
    {
        roots.push(d)
    }
    for (h, _) in media::profiles() {
        roots.push(h.join(".local/share/argos-translate/packages"))
    }
    for r in roots {
        for entry in fs::read_dir(r).into_iter().flatten().flatten().take(512) {
            let p = entry.path();
            let meta = p.join("metadata.json");
            if !meta
                .metadata()
                .is_ok_and(|m| m.is_file() && m.len() < 200_000)
                || !p.join("model/model.bin").is_file()
                || !p.join("sentencepiece.model").is_file()
            {
                continue;
            }
            if let Ok(v) = read_json(&meta) {
                let (a, b) = (v.s("from_code"), v.s("to_code"));
                let code = |s: &str| {
                    (2..=3).contains(&s.len()) && s.bytes().all(|c| c.is_ascii_lowercase())
                };
                if code(a) && code(b) {
                    found.entry(format!("{a}-{b}")).or_insert(p);
                }
            }
        }
    }
    found
}
pub fn pair_matches(pairs: &Pairs, from: &str, to: &str) -> bool {
    let has = |a: &str, b: &str| pairs.contains_key(&format!("{a}-{b}"));
    has(from, to) || (has(from, "en") && has("en", to))
}
pub fn worker(pairs: &Pairs) -> Result<LineWorker> {
    let python = python().context("Enable local translation in AI Market")?;
    let mut cmd = Command::new(python);
    cmd.args(["-I", "-u", "-c", include_str!("translate.py")])
        .arg(serde_json::to_string(pairs)?)
        .env("OMP_NUM_THREADS", "2")
        .env("UCX_VFS_ENABLE", "n");
    LineWorker::spawn(&mut cmd)
}
pub fn catalog(models: &[V], translation: &V) -> V {
    let pairs = pairs();
    let runtime = python().is_some();
    let mut entries = vec![];
    for item in ITEMS {
        let matching = models
            .iter()
            .find(|m| m.s("name").eq_ignore_ascii_case(item.file));
        let local_pair = pairs.contains_key(item.id);
        let installed = matching.is_some()
            || local_pair
            || (translation.yes("argos")
                && translation["pairs"].rows().iter().any(|p| p == item.id));
        let ready = if item.speech() {
            matching.is_some_and(|m| m.yes("gpu") || m.yes("cpu"))
        } else {
            (local_pair && runtime)
                || translation["pairs"].rows().iter().any(|p| p == item.id)
                    && translation.yes("argos")
        };
        entries.push(
            json!({"id":item.id,"title":item.title,"mb":item.mb,"speech":item.speech(),
            "ready":ready,"installed":installed,"key":matching.map(|m|m.s("key"))}),
        );
    }
    json!({"items":entries,"localTranslation":runtime,"files":pairs,"busy":busy(),
           "gpuBuild":cfg!(all(target_os="linux",target_arch="x86_64"))})
}
struct Stage(PathBuf);
impl Drop for Stage {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}
fn digest(p: &Path) -> Result<String> {
    let mut hash = Hash::new(&SHA256);
    let mut file = File::open(p)?;
    let mut bytes = [0u8; 65536];
    loop {
        let n = file.read(&mut bytes)?;
        if n == 0 {
            break;
        }
        hash.update(&bytes[..n]);
    }
    Ok(hash
        .finish()
        .as_ref()
        .iter()
        .map(|b| format!("{b:02x}"))
        .collect())
}
fn fetch(item: &Item, to: &Path) -> Result<()> {
    let url = item.url();
    let (rc, _, _) = command(
        Command::new("curl")
            .args([
                "--disable",
                "--proto",
                "=https",
                "--proto-redir",
                "=https",
                "-fsSL",
                "--retry",
                "1",
                "--connect-timeout",
                "20",
                "--max-time",
                "900",
                "--max-filesize",
                "540000000",
            ])
            .arg(url)
            .arg("-o")
            .arg(to),
        1900,
        None,
    )?;
    ensure!(
        rc == 0,
        "Model download failed. Check the connection and available space."
    );
    ensure!(
        digest(to)? == item.sha,
        "Model checksum mismatch. The download has been discarded."
    );
    Ok(())
}
fn setup_python(stage: &Path) -> Result<()> {
    if python().is_some() {
        return Ok(());
    }
    let path = stage.join("venv");
    let (rc, _, err) = command(
        Command::new("python3")
            .args(["-I", "-c", include_str!("prepare_translation.py")])
            .arg(&path),
        1200,
        None,
    )?;
    ensure!(
        rc == 0,
        "Translation runtime setup failed. Install python3-venv or python3-pip. {}",
        plain(err.lines().last().unwrap_or(""), 180)
    );
    fs::write(path.join(".hex-ready"), b"1")?;
    fs::rename(path, data().join("translation-runtime-v1"))?;
    Ok(())
}
pub fn install(v: &V) -> Result<V> {
    let id = v.req("id")?;
    ensure!(
        !INSTALLING.swap(true, SeqCst),
        "Another AI Market installation is running"
    );
    struct Guard;
    impl Drop for Guard {
        fn drop(&mut self) {
            INSTALLING.store(false, SeqCst)
        }
    }
    let _guard = Guard;
    let inv = media::inventory();
    let stage = Stage(private(data().join(format!(".market-{}", hex_id(12))))?);
    if id == "gpu-runtime" {
        ensure!(
            cfg!(all(target_os = "linux", target_arch = "x86_64")),
            "GPU builder requires Linux x86_64"
        );
        let (rc, _, err) = command(
            Command::new("bash")
                .arg("-c")
                .arg(include_str!("../gpu-build.sh"))
                .arg("hex-gpu")
                .arg(&stage.0)
                .arg(data()),
            2400,
            None,
        )?;
        ensure!(
            rc == 0,
            "GPU build failed. {}",
            plain(err.lines().last().unwrap_or_default(), 200)
        );
        return Ok(json!({"built":true}));
    }
    if id == "translation-runtime" {
        setup_python(&stage.0)?;
        return Ok(json!({"ready":true}));
    }
    let item = ITEMS
        .iter()
        .find(|item| item.id == id)
        .context("Unknown AI Market item")?;
    let entry = inv["market"]["items"]
        .rows()
        .iter()
        .find(|e| e["id"] == id)
        .context("Item missing")?;
    if entry.yes("installed") {
        if !item.speech() && !entry.yes("ready") {
            setup_python(&stage.0)?
        }
        return Ok(json!({"reused":true}));
    }
    // A user may rename a model. Hash only matching size classes on an
    // explicit install request, never while enumerating models for every cue.
    if item.speech() {
        for m in inv["models"].rows().iter().filter(|m| m["kind"] == "ggml") {
            let mb = m.n("size") / 1_000_000;
            if (mb - item.mb as i64).abs() <= 3
                && digest(Path::new(m.s("id"))).is_ok_and(|d| d == item.sha)
            {
                return Ok(json!({"reused":true}));
            }
        }
    }
    let dest = private(data().join(if item.speech() {
        "models"
    } else {
        "translation-pairs"
    }))?
    .join(if item.speech() { item.file } else { item.id });
    ensure!(
        !dest.try_exists()? && !dest.is_symlink(),
        "A local item with that name already exists. Check its files."
    );
    let download = stage.0.join("download");
    if !item.speech() {
        setup_python(&stage.0)?
    }
    fetch(item, &download)?;
    if item.speech() {
        fs::hard_link(&download, dest)?;
    } else {
        let folder = stage.0.join("pair");
        let (rc, _, _) = command(
            Command::new(python().context("Missing translation runtime")?)
                .args(["-I", "-c", include_str!("extract_pair.py")])
                .arg(download)
                .arg(&folder)
                .arg(id),
            120,
            None,
        )?;
        ensure!(rc == 0, "Invalid language package");
        fs::rename(folder, dest)?;
    }
    Ok(json!({"installed":true}))
}
