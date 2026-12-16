// SPDX-License-Identifier: AGPL-3.0-only
//! Enumerate FFmpeg inputs. A loopback device must be explicitly present.
use crate::common::*;
fn parse(raw: &str, mac: bool) -> (Vec<V>, Vec<V>) {
    let mut mics = vec![];
    let mut monitors = vec![];
    let av = regex::Regex::new(r"\[(\d+)\]\s+(.+)$").unwrap();
    let ds = regex::Regex::new(r#""([^"]+)"\s+\(audio\)"#).unwrap();
    let mut sound = false;
    for line in raw.lines() {
        let (id, name) = if mac {
            if line.contains("AVFoundation audio devices:") {
                sound = true;
                continue;
            }
            if line.contains("AVFoundation video devices:") {
                sound = false;
                continue;
            }
            if !sound {
                continue;
            }
            let Some(cap) = av.captures(line) else {
                continue;
            };
            (format!("av:{}", &cap[1]), cap[2].trim().to_owned())
        } else {
            let Some(cap) = ds.captures(line) else {
                continue;
            };
            (format!("ds:{}", &cap[1]), cap[1].to_owned())
        };
        let lower = name.to_lowercase();
        let entry = json!({"id":id,"name":name});
        if [
            "stereo mix",
            "stereomix",
            "blackhole",
            "loopback",
            "cable output",
            "what u hear",
            "soundflower",
            "monitor of",
            "stereo karışımı",
        ]
        .iter()
        .any(|tag| lower.contains(tag))
        {
            monitors.push(entry)
        } else {
            mics.push(entry)
        }
    }
    (mics, monitors)
}
#[cfg(not(target_os = "linux"))]
pub fn devices() -> V {
    let mac = cfg!(target_os = "macos");
    let source = if mac { "avfoundation" } else { "dshow" };
    let log = exe("ffmpeg")
        .and_then(|path| {
            let mut cmd = Command::new(path);
            cmd.args([
                "-nostdin",
                "-hide_banner",
                "-f",
                source,
                "-list_devices",
                "true",
                "-i",
                if mac { "" } else { "dummy" },
            ]);
            command(&mut cmd, 8, None).ok().map(|(_, _, err)| err)
        })
        .unwrap_or_default();
    let (mics, monitors) = parse(&log, mac);
    let default = mics.first().map(|v| v.s("id")).unwrap_or_default();
    let monitor = monitors.first().map(|v| v.s("id")).unwrap_or_default();
    let error = if mics.is_empty() && monitors.is_empty() {
        "Install FFmpeg and allow microphone access. Browser video captions work independently."
    } else {
        ""
    };
    json!({"devices":mics,"monitors":monitors,"default":default,"monitor":monitor,"error":error,"cli":crate::media::hex().is_some(),"api":crate::media::api().exists()})
}
#[cfg(not(target_os = "linux"))]
pub fn input(id: &str) -> Result<Command> {
    let mut c = Command::new(exe("ffmpeg").context("Install FFmpeg")?);
    c.args(["-nostdin", "-hide_banner", "-loglevel", "error"]);
    if let Some(index) = id.strip_prefix("av:") {
        c.args(["-f", "avfoundation", "-i", &format!(":{index}")]);
    } else {
        let name = id.strip_prefix("ds:").context("Select a microphone")?;
        c.args(["-f", "dshow", "-i", &format!("audio={name}")]);
    }
    c.args(["-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "pipe:1"]);
    Ok(c)
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn capture_sources() {
        let (audio,mix)=parse("AVFoundation video devices:\n[0] Camera\nAVFoundation audio devices:\n[1] USB mic\n[2] BlackHole 2ch",true);
        assert_eq!(audio.len(), 1);
        assert_eq!(audio[0]["id"], "av:1");
        assert_eq!(mix.len(), 1);
        let (audio,mix)=parse("[dshow] \"HD video\" (video)\n[dshow] \"Capture\" (audio)\n[dshow] \"Stereo Mix\" (audio)",false);
        assert_eq!(audio.len(), 1);
        assert_eq!(audio[0]["id"], "ds:Capture");
        assert_eq!(mix.len(), 1);
    }
}
