// SPDX-License-Identifier: AGPL-3.0-only
//! Only audio from an explicitly enabled tab and an optional user-requested save.
//! The extension gets neither the engine token nor access to the transcript database.
use crate::{call, common::*, launch, store, subtitles};
use base64::engine::general_purpose::STANDARD;
pub fn locations() -> V {
    let path = data().join("browser");
    json!({"brave":path.join("brave"),"firefox":path.join("firefox/manifest.json")})
}
fn handle(v: &V, decoder: &mut Option<subtitles::Session>) -> Result<V> {
    match v.s("op") {
        "hello" => {
            if !store::db_path().exists() {
                launch(false)?
            }
            let cfg = store::prefs(&json!({}), false)?;
            Ok(subtitles::capabilities(&cfg))
        }
        "start" => {
            if !store::db_path().exists() {
                launch(false)?
            }
            *decoder = None;
            let session = subtitles::Session::start(v)?;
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
                *decoder = Some(subtitles::Session::start(v)?);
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
pub(crate) fn send(reply: &V) -> Result<()> {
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
        let mut reply =
            handle(&v, &mut decoder).unwrap_or_else(|e| json!({"error":plain(&e.to_string(),350)}));
        reply["id"] = json!(v.n("id"));
        send(&reply)?;
        if let Some(session) = &decoder {
            session.enqueue(&reply)?
        }
    }
}
