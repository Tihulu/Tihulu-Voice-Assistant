// SPDX-License-Identifier: AGPL-3.0-only
//! Register only this user's managed native host. Never change sandbox permissions.
use crate::common::*;
use std::collections::BTreeSet;

pub const HOST: &str = "io.github.tihulu.hex_helper";
pub const BRAVE: &str = "bccidkieaiejhikfjhdgonejgnbldjbp";
pub const FIREFOX: &str = "hex-helper@tihulu.local";
const DESCRIPTION: &str = "Jarvis Hex Helper captions";
const WRAPPER: &str = r#"#!/usr/bin/env bash
# Managed by Jarvis Hex Helper
export PATH="$HOME/.local/bin:$PATH"
exec "$(dirname -- "$0")/current/hex-helper" native
"#;

fn brave_id() -> Result<String> {
    use base64::engine::general_purpose::STANDARD;
    let v = read_json(&data().join("browser/brave/manifest.json"))?;
    let key = STANDARD.decode(v.req("key")?)?;
    let digest = ring::digest::digest(&ring::digest::SHA256, &key);
    Ok(digest.as_ref()[..16]
        .iter()
        .flat_map(|b| [char::from(b'a' + (b >> 4)), char::from(b'a' + (b & 15))])
        .collect())
}

fn config_dirs(profile: Option<&str>) -> Result<BTreeSet<PathBuf>> {
    let mut dirs = BTreeSet::new();
    let mut roots = BTreeSet::new();
    let config = env::var_os("XDG_CONFIG_HOME")
        .map(PathBuf::from)
        .filter(|p| p.is_absolute())
        .unwrap_or_else(|| home().join(".config"));
    roots.insert(config.clone());
    if home().join(".config/BraveSoftware").is_dir() {
        roots.insert(home().join(".config"));
    }
    for name in ["CHROME_CONFIG_HOME", "BRAVE_CONFIG_HOME"] {
        if let Some(value) = env::var_os(name)
            .map(PathBuf::from)
            .filter(|p| p.is_absolute() && p.is_dir())
        {
            roots.insert(value);
        }
    }
    dirs.insert(config.join("chromium/NativeMessagingHosts"));
    dirs.insert(home().join(".mozilla/native-messaging-hosts"));
    for root in roots {
        for channel in [
            "Brave-Browser",
            "Brave-Browser-Beta",
            "Brave-Browser-Nightly",
            "Brave-Browser-Dev",
            "Brave-Origin",
            "Brave-Origin-Beta",
            "Brave-Origin-Nightly",
        ] {
            let parent = root.join("BraveSoftware").join(channel);
            if parent.is_dir() || channel == "Brave-Browser" && root == config {
                dirs.insert(parent.join("NativeMessagingHosts"));
            }
        }
        for name in [
            "google-chrome",
            "google-chrome-beta",
            "google-chrome-unstable",
            "chromium",
        ] {
            let path = root.join(name);
            if path.is_dir() {
                dirs.insert(path.join("NativeMessagingHosts"));
            }
        }
    }
    if let Some(profile) = profile {
        let path = expand(profile);
        ensure!(
            path.is_absolute() && path.is_dir(),
            "Use the full existing Profile Path from brave://version"
        );
        let p = path.canonicalize()?;
        if p.starts_with(flatpak_base()) {
            return Ok(dirs);
        }
        let root = p.parent().context("Missing browser profile root")?;
        ensure!(
            root.join("Local State").is_file() || p.join("Preferences").is_file(),
            "Expected a browser profile, such as .../Brave-Browser/Default"
        );
        ensure!(
            root.metadata()?.uid() == unsafe { libc::getuid() },
            "Use your own browser profile"
        );
        dirs.insert(root.join("NativeMessagingHosts"));
    }
    Ok(dirs)
}

fn owned_file(path: &Path) -> bool {
    path.symlink_metadata()
        .is_ok_and(|m| m.is_file() && m.uid() == unsafe { libc::getuid() })
}
fn register(dir: &Path, content: &V, repair: bool) -> Result<bool> {
    let file = dir.join(format!("{HOST}.json"));
    ensure!(
        !dir.is_symlink() && !file.is_symlink(),
        "Skipped symbolic link at {}",
        dir.display()
    );
    if file.exists() {
        ensure!(
            owned_file(&file),
            "Not a user-owned host file at {}",
            file.display()
        );
        let current = read_json(&file).unwrap_or_default();
        if current == *content {
            return Ok(true);
        }
        if repair {
            ensure!(
                current.s("description") == DESCRIPTION
                    || fs::read_to_string(&file)
                        .unwrap_or_default()
                        .contains(DESCRIPTION),
                "Keeping an unrelated file at {}",
                file.display()
            )
        }
    }
    if !repair {
        return Ok(false);
    }
    fs::create_dir_all(dir)?;
    ensure!(
        dir.metadata()?.uid() == unsafe { libc::getuid() },
        "Host directory is not user-owned"
    );
    atomic(&file, &serde_json::to_vec_pretty(content)?)?;
    Ok(read_json(&file)? == *content)
}

pub fn inspect(profile: Option<&str>, repair: bool) -> Result<V> {
    let root = data();
    let browser = root.join("browser");
    let host = root.join("native-host");
    let dirs = config_dirs(profile)?;
    let id = brave_id().unwrap_or_default();
    let mut registered = vec![];
    let mut missing = vec![];
    let mut warnings = vec![];
    if id != BRAVE {
        warnings.push("Extension ID mismatch. Reload the installed Brave folder.".to_owned());
    }
    if repair {
        ensure!(
            owned_file(&browser.join(".hex-helper"))
                && !browser.is_symlink()
                && executable(&root.join("current/hex-helper")),
            "Install Hex Helper before repairing browser records."
        );
        ensure!(
            !host.is_symlink()
                && (!host.exists()
                    || owned_file(&host)
                        && fs::read_to_string(&host)?.contains("# Managed by Jarvis Hex Helper")),
            "Unmanaged host launcher. Left untouched."
        );
        atomic(&host, WRAPPER.as_bytes())?;
        fs::set_permissions(&host, fs::Permissions::from_mode(0o700))?;
        let marker = browser.join(".desktop-link");
        ensure!(!marker.is_symlink(), "Unsafe link marker");
        if !marker.exists() {
            atomic(&marker, b"")?
        }
    }
    for dir in dirs {
        let mut v = json!({"name":HOST,"description":DESCRIPTION,"path":host,"type":"stdio"});
        if dir.ends_with("native-messaging-hosts") {
            v["allowed_extensions"] = json!([FIREFOX]);
        } else {
            v["allowed_origins"] = json!([format!("chrome-extension://{BRAVE}/")]);
        }
        match register(&dir, &v, repair) {
            Ok(true) => registered.push(dir),
            Ok(false) => missing.push(dir),
            Err(e) => warnings.push(e.to_string()),
        }
    }
    let flatpak = flatpak_base().is_dir();
    if repair && flatpak {
        if let Err(e) = install_flatpak() {
            warnings.push(format!("Flatpak add-on installation failed. {e}"))
        }
    }
    let snap = home().join("snap/brave").is_dir();
    if flatpak || snap {
        warnings.push(
            "Sandboxed Brave installation detected. Keep Hex Helper open for the desktop link."
                .into(),
        )
    }
    let boot = read_json(&crate::server::discovery()).unwrap_or_default();
    let link = read_json(&browser.join("brave/desktop.json")).unwrap_or_default();
    let engine = crate::call("status", json!({})).unwrap_or_default();
    if !engine.s("version").is_empty() && engine["version"] != VERSION {
        warnings.push(format!("Running engine {} differs from installed {VERSION}. Save, quit the engine and reconnect.",engine.s("version")));
    }
    let desktop =
        link.n("port") > 0 && link.n("port") == boot.n("port") && engine["version"] == VERSION;
    let flat_link = read_json(&flatpak_dir().join("desktop.json")).unwrap_or_default();
    let flat_ready = flatpak_installed()
        && flat_link.n("port") > 0
        && flat_link.n("port") == boot.n("port")
        && engine["version"] == VERSION;
    Ok(
        json!({"engineVersion":engine["version"],"flatpakBrave":if flatpak_installed(){json!(flatpak_dir())}else{V::Null},"flatpakLinkReady":flat_ready,"version":VERSION,"nativeLauncher":executable(&host)&&executable(&root.join("current/hex-helper")),"extensionId":id,
        "idMatches":id==BRAVE,"braveFolder":browser.join("brave"),"flatpakData":flatpak,"snapData":snap,"desktopLinkReady":desktop,
        "registered":registered,"missingOrDifferent":missing,"warnings":warnings}),
    )
}

/// A browser inside Flatpak cannot normally start the host's Linux executable.
/// Give it its own unpacked build with no nativeMessaging permission.
pub fn flatpak_base() -> PathBuf {
    home().join(".var/app/com.brave.Browser")
}
pub fn flatpak_dir() -> PathBuf {
    flatpak_base().join("data/hex-helper/brave")
}
pub fn flatpak_manifest() -> Result<V> {
    let mut m: V = serde_json::from_str(include_str!("../extension/brave.json"))?;
    m["name"] = json!("Hex Helper · Video captions (Flatpak)");
    m["permissions"] = json!(["activeTab", "scripting"]);
    Ok(m)
}
fn safe_flatpak_path() -> Result<()> {
    let base = flatpak_base();
    for dir in [
        base.clone(),
        base.join("data"),
        base.join("data/hex-helper"),
        flatpak_dir(),
    ] {
        ensure!(
            !dir.is_symlink()
                && (!dir.exists()
                    || (dir.is_dir() && dir.metadata()?.uid() == unsafe { libc::getuid() })),
            "Unsafe Flatpak extension directory"
        );
    }
    Ok(())
}
pub fn flatpak_installed() -> bool {
    safe_flatpak_path().is_ok()
        && owned_file(&flatpak_base().join("data/hex-helper/.hex-helper"))
        && flatpak_dir().join("manifest.json").is_file()
}
fn install_flatpak() -> Result<()> {
    safe_flatpak_path()?;
    let dest = flatpak_dir();
    let marker = flatpak_base().join("data/hex-helper/.hex-helper");
    ensure!(
        !dest.exists() || owned_file(&marker) || fs::read_dir(&dest)?.next().is_none(),
        "Keeping an unrelated Flatpak extension directory"
    );
    private(dest.clone())?;
    if !marker.exists() {
        atomic(&marker, b"Jarvis Hex Helper")?;
    }
    ensure!(owned_file(&marker), "Invalid Flatpak extension marker");
    for (name, bytes) in [
        (
            "bridge.js",
            include_bytes!("../extension/bridge.js").as_slice(),
        ),
        (
            "transport.js",
            include_bytes!("../extension/transport.js").as_slice(),
        ),
        (
            "popup.js",
            include_bytes!("../extension/popup.js").as_slice(),
        ),
        (
            "popup.html",
            include_bytes!("../extension/popup.html").as_slice(),
        ),
        (
            "video.js",
            include_bytes!("../extension/video.js").as_slice(),
        ),
        ("appearance.js", include_bytes!("../extension/appearance.js").as_slice()),
        ("appearance.css", include_bytes!("../extension/appearance.css").as_slice()),
        ("icon.svg", include_bytes!("../ui/icon.svg").as_slice()),
    ] {
        atomic(&dest.join(name), bytes)?;
    }
    atomic(
        &dest.join("manifest.json"),
        &serde_json::to_vec_pretty(&flatpak_manifest()?)?,
    )
}
