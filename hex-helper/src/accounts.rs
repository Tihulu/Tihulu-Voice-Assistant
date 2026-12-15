// SPDX-License-Identifier: AGPL-3.0-only
use crate::common::*;
use ring::{digest, signature};
const HOST: &str = "https://auth.openai.com";
const TOKEN: &str = "https://auth.openai.com/api/accounts/oauth/token";
const RESOURCE: &str = "https://api.openai.com/v1";
const DYNAMIC: &str = "dynamic_agent_client";
const GRANT: &str = "chatgpt.tokens.use.direct";
pub fn encode(v: &V) -> String {
    let mut form = form_urlencoded::Serializer::new(String::new());
    for (k, s) in v.as_object().unwrap() {
        form.append_pair(k, s.as_str().unwrap_or_default());
    }
    form.finish()
}
pub fn https(
    url: &str,
    headers: &[(&str, &str)],
    payload: Option<&V>,
    form: bool,
) -> Result<Vec<u8>> {
    let host = url
        .strip_prefix("https://")
        .and_then(|u| u.split_once('/'))
        .context("Invalid HTTPS target")?
        .0;
    ensure!(
        matches!(
            host,
            "api.openai.com"
                | "auth.openai.com"
                | "api.anthropic.com"
                | "api.deepseek.com"
                | "generativelanguage.googleapis.com"
                | "aiplatform.googleapis.com"
                | "openrouter.ai"
                | "api.crossref.org"
                | "en.wikipedia.org"
                | "de.wikipedia.org"
                | "tr.wikipedia.org"
                | "fr.wikipedia.org"
                | "es.wikipedia.org"
        ),
        "Invalid endpoint"
    );
    let mut req = agent(if form { 25 } else { 170 })
        .request(if payload.is_some() { "POST" } else { "GET" }, url)
        .set(
            "User-Agent",
            "TIHULU-HexHelper/0.4 (https://github.com/Tihulu/Tihulu-Voice-Assistant)",
        );
    for (k, v) in headers {
        req = req.set(k, v)
    }
    let result = if let Some(obj) = payload {
        if form {
            req.set("Content-Type", "application/x-www-form-urlencoded")
                .send_string(&encode(obj))
        } else {
            req.set("Content-Type", "application/json")
                .send_string(&obj.to_string())
        }
    } else {
        req.call()
    };
    match result {
        Ok(r) if (200..300).contains(&r.status()) => body(r, 8 << 20),
        Err(ureq::Error::Status(n, _)) => bail!(
            "{host} HTTP {n}. {}",
            match n {
                401 => "Check your API key or sign in again.",
                403 => "Check project access and permissions.",
                429 => "Check rate limits and quota.",
                _ => "Check model support, access and billing.",
            }
        ),
        _ => bail!("Cannot reach {host}. Check TLS and the network."),
    }
}
pub fn fetch(url: &str, headers: &[(&str, &str)], payload: Option<&V>) -> Result<V> {
    let b = https(url, headers, payload, false)?;
    Ok(if b.is_empty() {
        json!({})
    } else {
        serde_json::from_slice(&b)?
    })
}
fn exchange(a: V) -> Result<V> {
    Ok(serde_json::from_slice(&https(TOKEN, &[], Some(&a), true)?)?)
}
fn digest64(t: &str) -> String {
    B64.encode(digest::digest(&digest::SHA256, t.as_bytes()))
}
fn verify(jwt: &str, client: &str, nonce: Option<&str>, keys: &V) -> Result<V> {
    let parts = jwt.split('.').collect::<Vec<_>>();
    ensure!(parts.len() == 3, "Invalid ID token");
    let h: V = serde_json::from_slice(&B64.decode(parts[0])?)?;
    ensure!(
        h["alg"] == "RS256" && h.get("crit").is_none(),
        "Invalid algorithm"
    );
    let kid = h.req("kid")?;
    let key = keys["keys"]
        .rows()
        .iter()
        .find(|k| {
            k["kid"] == kid
                && k["kty"] == "RSA"
                && k.req("use").unwrap_or("sig") == "sig"
                && k.req("alg").unwrap_or("RS256") == "RS256"
        })
        .context("Missing signing key")?;
    let rsa = signature::RsaPublicKeyComponents {
        n: B64.decode(key.req("n")?)?,
        e: B64.decode(key.req("e")?)?,
    };
    rsa.verify(
        &signature::RSA_PKCS1_2048_8192_SHA256,
        format!("{}.{}", parts[0], parts[1]).as_bytes(),
        &B64.decode(parts[2])?,
    )
    .map_err(|_| anyhow!("Bad signature"))?;
    let c: V = serde_json::from_slice(&B64.decode(parts[1])?)?;
    let t = now() / 1000;
    let aud = &c["aud"];
    ensure!(
        c["iss"] == HOST
            && (aud == client || aud.rows().iter().any(|id| id == client))
            && (aud.rows().len() <= 1 || c["azp"] == client)
            && (c["azp"].is_null() || c["azp"] == client)
            && c.n("exp") > t
            && c.n("nbf") <= t + 45
            && c.n("iat") <= t + 45
            && nonce.is_none_or(|n| c["nonce"] == n),
        "Invalid identity"
    );
    c.req("sub")?;
    Ok(c)
}
fn registration(client: &str, old: &V, res: V, nonce: Option<&str>) -> Result<V> {
    ensure!(
        res.req("token_type")
            .unwrap_or("Bearer")
            .eq_ignore_ascii_case("bearer"),
        "Unexpected token type"
    );
    let mut item = if old.is_object() {
        old.clone()
    } else {
        json!({})
    };
    item["client_id"] = json!(client);
    if nonce.is_some() || res["id_token"].is_string() {
        let c = verify(
            res.req("id_token")?,
            client,
            nonce,
            &fetch("https://auth.openai.com/.well-known/jwks.json", &[], None)?,
        )?;
        ensure!(
            old["sub"].is_null() || old["sub"] == c["sub"],
            "Account mismatch"
        );
        item["sub"] = c["sub"].clone();
        item["label"] = json!(format!(
            "{} · {}",
            cut(c.req("email").unwrap_or("ChatGPT"), 100),
            &client[client.len().saturating_sub(5)..]
        ));
        item["id_token"] = res["id_token"].clone();
    }
    if nonce.is_some() || res["scope"].is_string() {
        item["scopes"] = json!(res.s("scope").split_whitespace().collect::<Vec<_>>())
    }
    item["expires"] = json!(
        now() / 1000
            + res["expires_in"]
                .as_i64()
                .unwrap_or(1800)
                .clamp(0, 31536000)
    );
    item["access_token"] = json!(check_key(res.req("access_token")?)?);
    if let Ok(k) = res.req("refresh_token") {
        item["refresh_token"] = json!(check_key(k)?)
    } else if nonce.is_some() {
        item.as_object_mut().unwrap().remove("refresh_token");
    }
    Ok(item)
}
fn cli(p: &str, action: &str) -> Result<String> {
    let (bin, key, login, read, logout) = match p {
        "google-account" => (
            "gcloud",
            "CLOUDSDK_CONFIG",
            vec!["auth", "login", "--quiet"],
            vec!["auth", "print-access-token", "--quiet"],
            vec!["auth", "revoke", "--all", "--quiet"],
        ),
        "claude-account" => (
            "ant",
            "ANTHROPIC_CONFIG_DIR",
            vec!["auth", "login"],
            vec!["auth", "print-credentials", "--access-token"],
            vec!["auth", "logout"],
        ),
        _ => bail!("Unsupported provider"),
    };
    let dir = private(data().join("connections").join(p))?;
    let mut c = Command::new(bin);
    for (k, _) in env::vars_os() {
        if ["ANTHROPIC_", "GOOGLE_APPLICATION_CREDENTIALS", "CLOUDSDK_"]
            .iter()
            .any(|s| k.to_string_lossy().starts_with(s))
        {
            c.env_remove(k);
        }
    }
    c.env(key, &dir).current_dir(&dir).args(match action {
        "login" => login,
        "read" => read,
        _ => logout,
    });
    let text = output(&mut c, if action == "login" { 240 } else { 35 })
        .map_err(|_| anyhow!("{bin} sign-in failed. Check the installed CLI and account."))?;
    if action == "read" {
        check_key(&text)?;
    }
    Ok(text)
}
pub struct Accounts {
    pub origin: String,
    data: V,
    path: PathBuf,
    pending: V,
    errors: V,
}
impl Accounts {
    pub fn init(origin: String) -> Result<Self> {
        let path = private(data().join("connections"))?.join("accounts.json");
        ensure!(!path.is_symlink(), "Unsafe account path");
        let data = if path.exists() {
            read_json(&path)?
        } else {
            let mut bytes = rand_bytes(16);
            bytes[6] = bytes[6] & 15 | 64;
            bytes[8] = bytes[8] & 63 | 128;
            let h: String = bytes.iter().map(|b| format!("{b:02x}")).collect();
            let host = format!(
                "urn:uuid:{}-{}-{}-{}-{}",
                &h[..8],
                &h[8..12],
                &h[12..16],
                &h[16..20],
                &h[20..]
            );
            json!({"host":host,"profiles":{},"cli":[]})
        };
        ensure!(
            data["cli"].is_array() && data["profiles"].is_object(),
            "Invalid account store"
        );
        Ok(Self {
            origin,
            data,
            path,
            pending: json!({}),
            errors: json!({}),
        })
    }
    fn save(&self) -> Result<()> {
        atomic(&self.path, &serde_json::to_vec(&self.data)?)
    }
    pub fn info(&mut self) -> V {
        self.pending
            .as_object_mut()
            .unwrap()
            .retain(|_, v| v.n("deadline") > now());
        let list=self.data["profiles"].as_object().unwrap().iter().map(|(id,p)|json!({"id":id,"label":p["label"],"active":p["access_token"].is_string(),"plan":has_plan(p)})).collect::<Vec<_>>();
        json!({"profiles":list,"cli":self.data["cli"],"router":self.data["router"].is_string(),"tools":{"google-account":exe("gcloud").is_some(),"claude-account":exe("ant").is_some()},"pending":self.pending.as_object().unwrap().keys().collect::<Vec<_>>(),"errors":self.errors})
    }
    pub fn sign_in(this: Arc<Mutex<Self>>, a: &V) -> Result<V> {
        let p = a.req("provider")?;
        let profile = a.s("profile");
        let mut me = this.lock().unwrap();
        me.info();
        ensure!(me.pending[p].is_null(), "Login already open");
        me.errors.as_object_mut().unwrap().remove(p);
        let mut q = json!({"deadline":now()+300000,"state":token(),"profile":profile});
        if matches!(p, "google-account" | "claude-account") {
            me.pending[p] = q.clone();
            let kind = p.to_string();
            drop(me);
            thread::spawn(move || {
                let result = cli(&kind, "login").and_then(|_| cli(&kind, "read"));
                let mut lock = this.lock().unwrap();
                if lock.pending[&kind] != q {
                    return;
                }
                lock.pending.as_object_mut().unwrap().remove(&kind);
                if result.is_ok() {
                    if !lock.data["cli"].rows().iter().any(|v| v == &kind) {
                        lock.data["cli"].as_array_mut().unwrap().push(json!(kind))
                    }
                    if lock.save().is_err() {
                        lock.errors[&kind] = json!("Could not save credentials")
                    }
                } else {
                    lock.errors[&kind] = json!("Sign-in failed. Check CLI and workspace.")
                }
            });
        } else {
            ensure!(
                matches!(p, "chatgpt" | "router-account"),
                "Choose an OAuth provider"
            );
            let chat = p == "chatgpt";
            let old = &me.data["profiles"][profile];
            ensure!(
                !chat || profile.is_empty() || old.is_object(),
                "Unknown account"
            );
            q["verifier"] = json!(B64.encode(rand_bytes(48)));
            q["nonce"] = json!(token());
            q["uri"] = json!(format!(
                "{}{}",
                me.origin,
                if chat {
                    "/auth/callback"
                } else {
                    "/router/callback"
                }
            ));
            let mut params = json!({"code_challenge":digest64(q.s("verifier")),"code_challenge_method":"S256","state":q["state"]});
            let endpoint = if chat {
                let client = old.req("client_id").unwrap_or(DYNAMIC);
                params.as_object_mut().unwrap().extend(json!({"response_type":"code","client_id":client,"redirect_uri":q["uri"],"resource":RESOURCE,"ext_agent_host_id":me.data["host"],"nonce":q["nonce"],"scope":format!("openid profile email offline_access resource.invoke {GRANT}")}).as_object().unwrap().clone());
                if client == DYNAMIC {
                    params["agent_name_hint"] = json!("Hex Helper")
                }
                "https://auth.openai.com/api/accounts/authorize"
            } else {
                params["callback_url"] = q["uri"].clone();
                params["expiration"] = json!("30-days");
                "https://openrouter.ai/auth"
            };
            me.save()?;
            spawn_background(
                Command::new("xdg-open").arg(format!("{endpoint}?{}", encode(&params))),
            )?;
            me.pending[p] = q;
        }
        Ok(json!({"pending":true}))
    }
    pub fn callback(&mut self, path: &str, query: &str) -> Result<()> {
        let p = match path {
            "/auth/callback" => "chatgpt",
            "/router/callback" => "router-account",
            _ => bail!("Unknown callback"),
        };
        let mut a = json!({});
        ensure!(query.len() < 16000, "Callback too long");
        for (k, v) in form_urlencoded::parse(query.as_bytes()) {
            ensure!(a.get(k.as_ref()).is_none(), "Duplicate parameter");
            a[k.as_ref()] = json!(v)
        }
        ensure!(
            self.pending[p].n("deadline") > now()
                && self.pending[p].req("state")? == a.req("state")?,
            "Invalid state"
        );
        let q = self.pending.as_object_mut().unwrap().remove(p).unwrap();
        self.errors[p] = json!("Authorization failed. Try connecting again.");
        let code = a.req("code")?;
        ensure!(a["error"].is_null(), "Authorization declined");
        if p == "router-account" {
            let result = fetch(
                "https://openrouter.ai/api/v1/auth/keys",
                &[],
                Some(
                    &json!({"code":code,"code_verifier":q["verifier"],"code_challenge_method":"S256"}),
                ),
            )?;
            self.data["router"] = json!(check_key(result.req("key")?)?);
        } else {
            let old = &self.data["profiles"][q.s("profile")];
            let client = a.req("client_id").unwrap_or(old.s("client_id"));
            ensure!(
                regex::Regex::new(r"^[A-Za-z0-9._-]{3,250}$")?.is_match(client)
                    && client != DYNAMIC
                    && (old.is_null() || old["client_id"] == client),
                "Unexpected registration"
            );
            let res = exchange(
                json!({"code":code,"code_verifier":q["verifier"],"client_id":client,"grant_type":"authorization_code","redirect_uri":q["uri"],"resource":RESOURCE}),
            )?;
            let user = registration(client, old, res, Some(q.req("nonce")?))?;
            let id = q
                .req("profile")
                .map(String::from)
                .unwrap_or_else(|_| hex_id(10));
            self.data["profiles"][&id] = user;
        }
        self.save()?;
        self.errors.as_object_mut().unwrap().remove(p);
        Ok(())
    }
    pub fn key(&mut self, a: &V) -> Result<String> {
        let p = a.s("provider");
        let profile = a.s("profile");
        match p {
            "chatgpt" => {
                let user = &self.data["profiles"][profile];
                ensure!(
                    has_plan(user),
                    "Connect ChatGPT and enable plan usage first"
                );
                let expires = user["expires"].as_f64().unwrap_or(0.);
                if expires < (now() / 1000 + 75) as f64 {
                    let client = user.req("client_id")?;
                    let res = exchange(
                        json!({"grant_type":"refresh_token","refresh_token":user.req("refresh_token").context("Reconnect ChatGPT")?,"client_id":client,"resource":RESOURCE}),
                    )?;
                    let next = registration(client, user, res, None)?;
                    self.data["profiles"][profile] = next;
                    self.save()?;
                }
                let u = &self.data["profiles"][profile];
                ensure!(has_plan(u), "Grant plan access");
                Ok(check_key(u.req("access_token")?)?.into())
            }
            "router-account" => Ok(check_key(self.data.req("router")?)?.into()),
            "google-account" | "claude-account" => {
                ensure!(
                    self.data["cli"].rows().iter().any(|k| k == p),
                    "Connect account first"
                );
                cli(p, "read")
            }
            _ => Ok(check_key(a.s("key").trim())?.into()),
        }
    }
    pub fn unlink(&mut self, a: &V) -> Result<V> {
        let p = a.req("provider")?;
        let id = a.s("profile");
        let mut revoked = false;
        if matches!(p, "google-account" | "claude-account") {
            ensure!(self.pending[p].is_null(), "Sign-in pending");
            revoked = cli(p, "logout").is_ok();
            self.data["cli"].as_array_mut().unwrap().retain(|v| v != p)
        }
        self.pending.as_object_mut().unwrap().remove(p);
        self.errors.as_object_mut().unwrap().remove(p);
        if p == "chatgpt" && self.data["profiles"][id].is_object() {
            let u = &mut self.data["profiles"][id];
            if u["refresh_token"].is_string() {
                if let Ok(conf) = fetch(
                    "https://auth.openai.com/.well-known/openid-configuration",
                    &[],
                    None,
                ) {
                    let url = conf.s("revocation_endpoint");
                    if url.starts_with("https://auth.openai.com/") {
                        revoked=https(url,&[],Some(&json!({"token":u["refresh_token"],"token_type_hint":"refresh_token","client_id":u["client_id"]})),true).is_ok();
                    }
                }
            }
            u.as_object_mut()
                .unwrap()
                .retain(|k, _| matches!(k.as_str(), "client_id" | "label" | "sub"));
        }
        if p == "router-account" {
            self.data.as_object_mut().unwrap().remove("router");
        }
        self.save()?;
        Ok(json!({"revoked":revoked}))
    }
}
fn has_plan(p: &V) -> bool {
    p["scopes"].rows().iter().any(|s| s == GRANT)
}
