// SPDX-License-Identifier: AGPL-3.0-only
//! macOS and Windows use the authenticated desktop link without registry edits.
use crate::common::*;
pub const BRAVE: &str = "bccidkieaiejhikfjhdgonejgnbldjbp";
pub const FIREFOX: &str = "hex-helper@tihulu.local";
pub fn flatpak_installed() -> bool {
    false
}
pub fn flatpak_dir() -> PathBuf {
    data().join("unused-flatpak")
}
pub fn manifest(firefox: bool) -> Result<V> {
    let mut m: V = serde_json::from_str(if firefox {
        include_str!("../extension/firefox.json")
    } else {
        include_str!("../extension/brave.json")
    })?;
    m["permissions"] = json!(["activeTab", "scripting"]);
    Ok(m)
}
pub fn prepare() -> Result<()> {
    private(data())?;
    let browser = private(data().join("browser"))?;
    let marker = browser.join(".hex-helper");
    ensure!(
        marker.is_file() || fs::read_dir(&browser)?.next().is_none(),
        "Unmanaged browser directory. Left untouched."
    );
    for name in [".hex-helper", ".desktop-link"] {
        atomic(&browser.join(name), b"Jarvis Hex Helper\n")?;
    }
    for family in ["brave", "firefox"] {
        let dir = private(browser.join(family))?;
        for (f, bytes) in [
            (
                "transport.js",
                include_bytes!("../extension/transport.js").as_slice(),
            ),
            (
                "bridge.js",
                include_bytes!("../extension/bridge.js").as_slice(),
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
            if fs::read(dir.join(f)).ok().as_deref() != Some(bytes) {
                atomic(&dir.join(f), bytes)?;
            }
        }
        let m = manifest(family == "firefox")?;
        if read_json(&dir.join("manifest.json")).ok().as_ref() != Some(&m) {
            atomic(&dir.join("manifest.json"), &serde_json::to_vec_pretty(&m)?)?;
        }
    }
    Ok(())
}
pub fn inspect(_profile: Option<&str>, repair: bool) -> Result<V> {
    if repair {
        prepare()?;
    }
    let link = read_json(&data().join("browser/brave/desktop.json")).unwrap_or_default();
    let boot = read_json(&crate::server::discovery()).unwrap_or_default();
    let engine = crate::call("status", json!({})).unwrap_or_default();
    let ready =
        boot.n("port") > 0 && link.n("port") == boot.n("port") && engine["version"] == VERSION;
    Ok(
        json!({"version":VERSION,"engineVersion":engine["version"],"nativeLauncher":false,
       "desktopLinkReady":ready,"locations":crate::browser::locations(),"extensionId":BRAVE,
       "registered":[],"warnings":["Keep Hex Helper open for the desktop link."]}),
    )
}
