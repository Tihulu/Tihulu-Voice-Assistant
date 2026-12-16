// SPDX-License-Identifier: AGPL-3.0-only
use crate::{
    accounts::{encode, fetch, https, Accounts},
    common::*,
};
#[derive(Default)]
pub struct Runtime {
    proc: Option<Managed>,
    port: u16,
    kind: String,
}
impl Runtime {
    pub fn info(&mut self) -> V {
        let running = self
            .proc
            .as_mut()
            .is_some_and(|p| matches!(p.0.try_wait(), Ok(None)));
        if !running {
            self.proc = None;
            self.kind.clear();
            self.port = 0
        }
        json!({"running":running,"kind":self.kind,"port":self.port,"installed":{"ollama":exe("ollama").is_some(),"gguf":exe("llama-server").is_some()}})
    }
    pub fn start(&mut self, a: &V) -> Result<V> {
        ensure!(!self.info().yes("running"), "Stop the active model first");
        let port = std::net::TcpListener::bind("127.0.0.1:0")?
            .local_addr()?
            .port();
        let kind = a.req("kind")?;
        let mut c = match kind {
            "ollama" => {
                let mut cmd = Command::new("ollama");
                cmd.arg("serve")
                    .env("OLLAMA_HOST", format!("127.0.0.1:{port}"))
                    .env("OLLAMA_NO_CLOUD", "1")
                    .env_remove("OLLAMA_ORIGINS");
                if a["compute"] == "cpu" {
                    cmd.env("CUDA_VISIBLE_DEVICES", "-1");
                }
                cmd
            }
            "gguf" => {
                let mut cmd = Command::new("llama-server");
                let path = expand(a.s("path")).canonicalize()?;
                ensure!(
                    path.is_file()
                        && path
                            .extension()
                            .is_some_and(|s| s.eq_ignore_ascii_case("gguf")),
                    "Select a GGUF file"
                );
                let mut h = [0; 4];
                File::open(&path)?.read_exact(&mut h)?;
                ensure!(h == *b"GGUF", "Invalid GGUF model");
                cmd.arg("-m").arg(path).args([
                    "--host",
                    "127.0.0.1",
                    "--port",
                    &port.to_string(),
                    "--alias",
                    "hex-helper",
                    "-c",
                    "16384",
                ]);
                match a.s("compute") {
                    "cpu" => {
                        cmd.args(["-ngl", "0"]);
                    }
                    "gpu" => {
                        cmd.args(["-ngl", "999"]);
                    }
                    _ => {}
                }
                cmd
            }
            _ => bail!("Choose Ollama or llama.cpp"),
        };
        self.proc = Some(Managed(detached(&mut c).spawn()?));
        self.kind = kind.into();
        self.port = port;
        Ok(self.info())
    }
    pub fn stop(&mut self) -> V {
        self.proc = None;
        self.info()
    }
}
pub fn local(a: &V, route: &str, payload: Option<&V>) -> Result<V> {
    let port = port(a)?;
    let mut r = agent(if payload.is_some() { 240 } else { 10 }).request(
        if payload.is_some() { "POST" } else { "GET" },
        &format!("http://127.0.0.1:{port}/v1/{route}"),
    );
    if let Ok(key) = a.req("key") {
        r = r.set("Authorization", &format!("Bearer {}", check_key(key)?))
    }
    let result = if let Some(v) = payload {
        r.set("Content-Type", "application/json")
            .send_string(&v.to_string())
    } else {
        r.call()
    };
    match result {
        Ok(res) if res.status() == 200 => read_response(res),
        Err(ureq::Error::Status(n, _)) => bail!("Local model HTTP {n}. Check model and key."),
        _ => bail!("Start the local server on 127.0.0.1:{port}"),
    }
}
pub fn is_local(p: &str) -> bool {
    matches!(p, "local" | "managed")
}
pub fn cloud(p: &str) -> bool {
    matches!(
        p,
        "openai"
            | "chatgpt"
            | "gemini"
            | "google-account"
            | "claude"
            | "claude-account"
            | "router"
            | "router-account"
            | "deepseek"
    )
}
pub struct Hub {
    pub accounts: Arc<Mutex<Accounts>>,
    pub runtime: Mutex<Runtime>,
}
impl Hub {
    pub fn new(origin: String) -> Result<Self> {
        Ok(Self {
            accounts: Arc::new(Mutex::new(Accounts::init(origin)?)),
            runtime: Mutex::default(),
        })
    }
    pub fn info(&self) -> V {
        json!({"accounts":self.accounts.lock().unwrap().info(),"runtime":self.runtime.lock().unwrap().info()})
    }
    fn check(&self, a: &V) -> Result<()> {
        if a["provider"] == "managed" {
            let rt = self.runtime.lock().unwrap().info();
            ensure!(
                rt.yes("running") && rt["port"] == a["port"],
                "Restart the managed local model"
            )
        }
        Ok(())
    }
    pub fn catalog(&self, a: &V) -> Result<V> {
        let p = a.s("provider");
        self.check(a)?;
        let v = if is_local(p) {
            local(a, "models", None)?
        } else {
            ensure!(
                cloud(p) && p != "google-account",
                "Enter a supported model ID"
            );
            let key = self.accounts.lock().unwrap().key(a)?;
            let bearer = format!("Bearer {key}");
            let h = [("Authorization", bearer.as_str())];
            match p {
                "chatgpt" | "openai" => fetch("https://api.openai.com/v1/models", &h, None)?,
                "gemini" => fetch(
                    "https://generativelanguage.googleapis.com/v1beta/models?pageSize=500",
                    &[("x-goog-api-key", &key)],
                    None,
                )?,
                "claude" | "claude-account" => fetch(
                    "https://api.anthropic.com/v1/models?limit=100",
                    &anthropic(p, &key, &bearer),
                    None,
                )?,
                "deepseek" => fetch("https://api.deepseek.com/models", &h, None)?,
                _ => fetch("https://openrouter.ai/api/v1/models", &h, None)?,
            }
        };
        let entries = if v["models"].is_array() {
            v["models"].rows()
        } else {
            v["data"].rows()
        };
        let mut out = vec![];
        for m in entries.iter().take(2500) {
            if p == "gemini"
                && !m["supportedGenerationMethods"]
                    .rows()
                    .iter()
                    .any(|v| v == "generateContent")
            {
                continue;
            }
            if p == "chatgpt" && m["visibility"].is_string() && m["visibility"] != "list" {
                continue;
            }
            let id = if p == "gemini" {
                m.s("name").trim_start_matches("models/")
            } else {
                m.req("slug").unwrap_or(m.s("id"))
            };
            if id.is_empty() {
                continue;
            }
            let label = m
                .req("display_name")
                .or_else(|_| m.req("displayName"))
                .or_else(|_| m.req("name"))
                .unwrap_or(id);
            out.push(json!({"id":id,"label":label}));
        }
        Ok(V::Array(out))
    }
    pub fn complete(&self, a: &V, system: &str, user: &str) -> Result<String> {
        let model = a.req("model")?.trim();
        ensure!(
            !model.is_empty() && model.len() < 300,
            "Select a text model"
        );
        let p = a.s("provider");
        let message = json!({"role":"user","content":user});
        let mut payload = json!({"model":model,"messages":[{"role":"system","content":system},message],"stream":false});
        let text = if is_local(p) {
            self.check(a)?;
            local(a, "chat/completions", Some(&payload))?["choices"][0]["message"]
                .s("content")
                .to_owned()
        } else {
            ensure!(
                cloud(p) && a.yes("allowCloud"),
                "Approve the cloud destination first"
            );
            let key = self.accounts.lock().unwrap().key(a)?;
            let bearer = format!("Bearer {key}");
            let h = [("Authorization", bearer.as_str())];
            match p {
                "chatgpt" | "openai" => {
                    let bytes = https(
                        "https://api.openai.com/v1/responses",
                        &h,
                        Some(
                            &json!({"model":model,"input":[message],"instructions":system,"stream":true,"store":false}),
                        ),
                        false,
                    )?;
                    sse(&bytes)?
                }
                "claude" | "claude-account" => {
                    let res = fetch(
                        "https://api.anthropic.com/v1/messages",
                        &anthropic(p, &key, &bearer),
                        Some(
                            &json!({"model":model,"max_tokens":6400,"system":system,"messages":[message]}),
                        ),
                    )?;
                    res["content"]
                        .rows()
                        .iter()
                        .filter(|r| r["type"] == "text")
                        .map(|r| r.s("text"))
                        .collect()
                }
                "google-account" | "gemini" => {
                    let model = model.trim_start_matches("models/");
                    ensure!(
                        regex::Regex::new(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,139}$")?.is_match(model),
                        "Invalid model ID"
                    );
                    let body = json!({"systemInstruction":{"parts":[{"text":system}]},"contents":[{"role":"user","parts":[{"text":user}]}]});
                    let res = if p == "gemini" {
                        fetch(&format!("https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"),&[("x-goog-api-key",&key)],Some(&body))?
                    } else {
                        let project = a.s("project");
                        ensure!(
                            regex::Regex::new(r"^[a-z0-9][a-z0-9-]{4,60}$")?.is_match(project),
                            "Enter Google Cloud project ID"
                        );
                        fetch(&format!("https://aiplatform.googleapis.com/v1/projects/{project}/locations/global/publishers/google/models/{model}:generateContent"),&[h[0],("x-goog-user-project",project)],Some(&body))?
                    };
                    res["candidates"][0]["content"]["parts"]
                        .rows()
                        .iter()
                        .filter(|x| !x.yes("thought"))
                        .map(|x| x.s("text"))
                        .collect()
                }
                _ => {
                    let url = if p == "deepseek" {
                        payload["thinking"] = json!({"type":"disabled"});
                        "https://api.deepseek.com/chat/completions"
                    } else {
                        "https://openrouter.ai/api/v1/chat/completions"
                    };
                    fetch(url, &h, Some(&payload))?["choices"][0]["message"]
                        .s("content")
                        .to_owned()
                }
            }
        };
        ensure!(
            !text.trim().is_empty(),
            "No text returned. Check model and size."
        );
        Ok(text.trim().to_owned())
    }
}
fn anthropic<'a>(p: &str, key: &'a str, bearer: &'a str) -> [(&'a str, &'a str); 2] {
    [
        if p == "claude" {
            ("x-api-key", key)
        } else {
            ("Authorization", bearer)
        },
        ("anthropic-version", "2026-10-21"),
    ]
}
fn sse(bytes: &[u8]) -> Result<String> {
    let mut text = String::new();
    for l in std::str::from_utf8(bytes)?.lines() {
        let Some(line) = l.strip_prefix("data:") else {
            continue;
        };
        if line.trim() == "[DONE]" {
            break;
        }
        let ev: V = serde_json::from_str(line)?;
        match ev.s("type") {
            "response.output_text.delta" => text.push_str(ev.s("delta")),
            "response.completed"
                if ev["response"].req("status").unwrap_or("completed") == "completed" =>
            {
                return Ok(text)
            }
            "error" | "response.incomplete" | "response.failed" => {
                bail!("The model could not finish. Check context, plan and quota.")
            }
            _ => {}
        }
    }
    bail!("Incomplete response")
}
pub fn valid_url(url: &str) -> bool {
    url.len() <= 2048
        && url.starts_with("https://")
        && !url.contains(['\\', '"', '<', '>', '\n', '\r', ' '])
        && url[8..]
            .split('/')
            .next()
            .is_some_and(|h| h.contains('.') && !h.contains('@'))
}
fn citation(title: &str, url: &str, extract: &str) -> V {
    let t = plain(title, 160);
    let body = plain(extract, 1300);
    json!({"title":t,"url":url,"text":body})
}
pub fn research(a: &V) -> Result<V> {
    ensure!(a.yes("allowSearch"), "Confirm the search query first");
    let query = plain(a.req("query")?, 350);
    ensure!(!query.is_empty(), "Enter a search term");
    let lang = match a.s("lang") {
        "tr" | "de" | "es" | "fr" => a.s("lang"),
        _ => "en",
    };
    let mut hits = vec![];
    match a.s("engine") {
        "wiki" => {
            let qs = encode(
                &json!({"action":"query","format":"json","formatversion":"2","generator":"search","gsrsearch":query,"gsrlimit":"5","prop":"extracts|info","exintro":"1","explaintext":"1","inprop":"url","exchars":"1150","exlimit":"5"}),
            );
            let v = fetch(
                &format!("https://{lang}.wikipedia.org/w/api.php?{qs}"),
                &[],
                None,
            )?;
            for page in v["query"]["pages"].rows() {
                hits.push(citation(
                    page.s("title"),
                    page.s("fullurl"),
                    page.s("extract"),
                ))
            }
        }
        "crossref" => {
            let qs = encode(
                &json!({"query.bibliographic":query,"rows":"6","select":"DOI,title,abstract,published,container-title"}),
            );
            let v = fetch(&format!("https://api.crossref.org/works?{qs}"), &[], None)?;
            let tags = regex::Regex::new("<[^>]+>")?;
            for w in v["message"]["items"].rows() {
                let title = w["title"][0].as_str().unwrap_or_default();
                let meta = format!(
                    "{} · {}. {}",
                    w["container-title"][0].as_str().unwrap_or("Crossref"),
                    w["published"]["date-parts"][0][0],
                    tags.replace_all(w.s("abstract"), "")
                );
                hits.push(citation(
                    title,
                    &format!("https://doi.org/{}", w.s("DOI")),
                    &meta,
                ));
            }
        }
        "openai" => {
            ensure!(
                a.s("provider") == "openai",
                "Choose OpenAI API and a web search model"
            );
            let key = check_key(a.req("key")?)?;
            let v = fetch(
                "https://api.openai.com/v1/responses",
                &[("Authorization", &format!("Bearer {key}"))],
                Some(
                    &json!({"model":a.req("model")?,"store":false,"tools":[{"type":"web_search"}],"tool_choice":"required","instructions":"Research the query. Use reliable sources. Return short factual sentences with inline source citations in the query language.","input":query}),
                ),
            )?;
            for out in v["output"].rows() {
                for part in out["content"].rows() {
                    let text = part.s("text");
                    for ann in part["annotations"]
                        .rows()
                        .iter()
                        .filter(|i| i["type"] == "url_citation")
                    {
                        let before = cut(text, (ann.n("start_index").max(0) as usize).min(100_000));
                        let context = before.trim().rsplit('\n').next().unwrap_or("");
                        let excerpt = if context.is_empty() { text } else { context };
                        hits.push(citation(ann.s("title"), ann.s("url"), excerpt))
                    }
                }
            }
        }
        _ => bail!("Unknown search provider"),
    }
    let mut seen = std::collections::HashSet::new();
    hits.retain(|v| {
        valid_url(v.s("url"))
            && !v.s("title").is_empty()
            && !v.s("text").is_empty()
            && seen.insert(v.s("url").to_owned())
    });
    hits.truncate(8);
    ensure!(
        !hits.is_empty(),
        "No usable citations. Try a more specific query or another source."
    );
    Ok(json!({"items":hits}))
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn sse_requires_end() {
        let data = b"data: {\"type\":\"response.output_text.delta\",\"delta\":\"OK\"}\n";
        assert!(sse(data).is_err());
        assert_eq!(
            sse(&[&data[..], b"data: {\"type\":\"response.completed\"}\n"].concat()).unwrap(),
            "OK"
        )
    }
    #[test]
    fn unsafe_url() {
        for u in [
            "javascript:alert(0)",
            "https://u@a.com/",
            "file:///tmp/x",
            "https://a.com/\"><p>",
        ] {
            assert!(!valid_url(u))
        }
    }
}
