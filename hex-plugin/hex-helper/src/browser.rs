// SPDX-License-Identifier: AGPL-3.0-only
//! Tab PCM, timed text and optional save. Only the authenticated desktop link can start loopback.
//! The extension gets neither the engine token nor access to the transcript database.
use crate::{call, common::*, launch, store, subtitles};
use base64::engine::general_purpose::STANDARD;
pub fn locations() -> V {
    let path = data().join("browser");
    let mut out = json!({"brave":path.join("brave"),"firefox":path.join("firefox/manifest.json")});
    if crate::registration::flatpak_installed() {
        out["flatpakBrave"] = json!(crate::registration::flatpak_dir())
    }
    out
}
pub(crate) fn handle(v: &V, decoder: &mut Option<subtitles::Session>, out: &Output) -> Result<V> {
    match v.s("op") {
        "hello" => {
            if !store::db_path().exists() {
                launch(false)?
            }
            let cfg = store::prefs(&json!({}), false)?;
            Ok(subtitles::capabilities(&cfg))
        }
        "cue" => decoder
            .as_mut()
            .context("Start a timed text session first")?
            .cue(v),
        "start" => {
            ensure!(
                matches!(v.s("input"), "" | "tracks" | "video"),
                "Unknown caption input"
            );
            if !store::db_path().exists() {
                launch(false)?
            }
            *decoder = None;
            let session = subtitles::Session::start(v, out.clone())?;
            let info = json!({"backend":session.name(),"version":VERSION});
            *decoder = Some(session);
            Ok(info)
        }
        "pcm" => {
            let pcm = STANDARD.decode(v.req("data")?)?;
            ensure!(
                !pcm.is_empty() && pcm.len() % 2 == 0 && pcm.len() <= 16 * 32000,
                "Use 16 kHz PCM up to 16 seconds"
            );
            if decoder.is_none() {
                if !store::db_path().exists() {
                    launch(false)?
                }
                *decoder = Some(subtitles::Session::start(v, out.clone())?);
            }
            decoder.as_mut().unwrap().pcm(&pcm)
        }
        "save" => {
            launch(false)?;
            call(
                "archive-video",
                json!({"title":v["title"],"cues":v["cues"]}),
            )
        }
        "close" => {
            *decoder = None;
            Ok(json!({"closed":true}))
        }
        _ => bail!("Unknown extension operation"),
    }
}
#[derive(Clone)]
pub(crate) enum Output {
    Native,
    Desktop(std::sync::mpsc::SyncSender<V>),
}
impl Output {
    pub fn send(&self, reply: &V) -> Result<()> {
        match self {
            Self::Native => send(reply),
            Self::Desktop(tx) => tx
                .try_send(reply.clone())
                .map_err(|_| anyhow!("Caption channel closed or full")),
        }
    }
}
fn send(reply: &V) -> Result<()> {
    let packet = serde_json::to_vec(reply)?;
    let mut out = io::stdout().lock();
    out.write_all(&(packet.len() as u32).to_ne_bytes())?;
    out.write_all(&packet)?;
    out.flush()?;
    Ok(())
}
pub fn host() -> Result<()> {
    let mut input = io::stdin().lock();
    let mut decoder = None;
    loop {
        let mut length = [0; 4];
        match input.read_exact(&mut length) {
            Err(e) if e.kind() == io::ErrorKind::UnexpectedEof => return Ok(()),
            result => result?,
        }
        let n = u32::from_ne_bytes(length) as usize;
        ensure!((1..=1_000_000).contains(&n), "Message size out of range");
        let mut bytes = vec![0; n];
        input.read_exact(&mut bytes)?;
        let v: V = serde_json::from_slice(&bytes)?;
        let mut reply = handle(&v, &mut decoder, &Output::Native)
            .unwrap_or_else(|e| json!({"error":plain(&e.to_string(),350)}));
        reply["id"] = json!(v.n("id"));
        send(&reply)?;
        if let Some(session) = &mut decoder {
            session.enqueue(&reply)?
        }
    }
}
