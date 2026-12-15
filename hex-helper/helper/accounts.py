# SPDX-License-Identifier: AGPL-3.0-only
"""Desktop OAuth. Browser callbacks are single use. Only public status reaches the UI."""
from base64 import urlsafe_b64decode, urlsafe_b64encode
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess as sp
import tempfile
import threading
import time
from urllib.parse import parse_qs, urlencode, urlsplit
import uuid

from .storage import DATA, private
from .transport import https

AUTH = "auth.openai.com"
RESOURCE = "https://api.openai.com/v1"
GRANT = "chatgpt.tokens.use.direct"
STORE = DATA/"connections"
CLI = {"google-account":("gcloud","CLOUDSDK_CONFIG"),"claude-account":("ant","ANTHROPIC_CONFIG_DIR")}
CALLBACKS = {"/auth/callback":"chatgpt","/router/callback":"router-account"}
TOKEN = "/api/accounts/oauth/token"
DYNAMIC = "dynamic_agent_client"


def b64(s):
    return urlsafe_b64decode(s + "=" * (-len(s) % 4))


def check_identity(token, client, nonce, keys):
    """RS256 only. No token-supplied key locations."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding, rsa
    try:
        header, payload, sig = token.split(".")
        h = json.loads(b64(header))
        if h["alg"] != "RS256" or not h.get("kid") or "crit" in h:
            raise ValueError()
        key, = [k for k in keys["keys"] if k["kid"] == h["kid"] and k["kty"] == "RSA"
                and k.get("use","sig") == "sig" and k.get("alg","RS256") == "RS256"]
        public = rsa.RSAPublicNumbers(int.from_bytes(b64(key["e"]),"big"),
                                      int.from_bytes(b64(key["n"]),"big")).public_key()
        if public.key_size < 2048:
            raise ValueError()
        public.verify(b64(sig), (header+"."+payload).encode(), padding.PKCS1v15(), hashes.SHA256())
        claims = json.loads(b64(payload))
        aud = claims["aud"]
        audiences = aud if isinstance(aud,list) else [aud]
        now = time.time()
        if (claims["iss"] != "https://"+AUTH or client not in audiences
                or (len(audiences)>1 and claims.get("azp") != client)
                or claims.get("azp",client) != client or not claims["sub"]
                or not isinstance(claims["sub"],str) or not 0 < float(claims["exp"])-now < 86400*370
                or float(claims.get("nbf",0)) > now+45 or float(claims.get("iat",0)) > now+45
                or (nonce is not None and not hmac.compare_digest(claims["nonce"], nonce))):
            raise ValueError()
        return claims
    except Exception:
        raise ValueError("ID token validation failed") from None


def atomic(path, value):
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(value,f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def clean_token(value):
    if not isinstance(value,str) or not value or not value.isascii() or not value.isprintable() or " " in value:
        raise ValueError("Missing or invalid credential")
    return value


def cli_command(provider, action):
    binary, config = CLI[provider]
    exe = shutil.which(binary)
    if not exe:
        raise ValueError("Install "+binary+" first, or select the API key option.")
    root = private(STORE/provider)
    env = {k:v for k,v in os.environ.items() if not k.startswith(("ANTHROPIC_","CLOUDSDK_","GOOGLE_APPLICATION_CREDENTIALS"))}
    env[config] = str(root)
    commands = {
        "google-account":{"login":["auth","login","--quiet"], "token":["auth","print-access-token","--quiet"],
                          "logout":["auth","revoke","--all","--quiet"]},
        "claude-account":{"login":["auth","login"], "token":["auth","print-credentials","--access-token"],
                          "logout":["auth","logout"]}}
    try:
        result = sp.run([exe,*commands[provider][action]], env=env, cwd=root,
                        stdin=sp.DEVNULL, stdout=sp.PIPE if action=="token" else sp.DEVNULL,
                        stderr=sp.DEVNULL,timeout=240 if action=="login" else 30,check=True)
    except (OSError,sp.SubprocessError):
        raise ValueError(f"{binary} {action} failed. Check the CLI and sign in again.") from None
    if action=="token":
        return clean_token(result.stdout.decode("ascii",errors="replace").strip())


class Accounts:
    def __init__(self, origin):
        self.origin = origin
        self.lock = threading.RLock()
        self.pending = {}
        self.errors = {}
        self.root = private(STORE)
        self.path = self.root/"accounts.json"
        if self.path.is_symlink():
            raise ValueError("Unsafe account storage")
        if self.path.exists():
            self.data = json.loads(self.path.read_text())
        else:
            self.data = {"host":uuid.uuid4().urn,"profiles":{},"cli":[]}
        self.profiles = self.data["profiles"]

    def save(self):
        atomic(self.path,self.data)

    def info(self):
        with self.lock:
            for name,p in list(self.pending.items()):
                if p["deadline"] < time.monotonic():
                    del self.pending[name]
                    self.errors[name] = "Sign-in timed out. Please try again."
            users = [{"id":k,"label":p["label"], "active":bool(p.get("access_token")),
                      "plan":GRANT in p.get("scopes",[])} for k,p in self.profiles.items()]
            return dict(profiles=users, router=bool(self.data.get("router")), cli=self.data["cli"][:],
                        tools={k:bool(shutil.which(exe)) for k,(exe,_) in CLI.items()},
                        pending=list(self.pending), errors=self.errors.copy())

    def link(self, provider, profile=""):
        with self.lock:
            if provider not in (*CLI,*CALLBACKS.values()):
                raise ValueError("No account connection for this provider")
            if provider in self.info()["pending"]:
                raise ValueError("Sign-in already pending")
            if provider == "chatgpt":
                try:
                    import cryptography.hazmat.primitives.asymmetric.rsa  # noqa
                except ImportError:
                    raise ValueError("Install python3-cryptography for ChatGPT sign-in") from None
                if profile and profile not in self.profiles:
                    raise ValueError("Select an existing profile or add a new account")
            self.errors.pop(provider,None)
            p = dict(deadline=time.monotonic()+300, profile=profile)
            self.pending[provider] = p
            if provider in CLI:
                threading.Thread(target=self.cli_login,args=(provider,p),daemon=True).start()
                return {"pending":True}
            try:
                self.save()
                p.update(state=secrets.token_urlsafe(32),nonce=secrets.token_urlsafe(32),
                         verifier=secrets.token_urlsafe(48))
                path = next(k for k,v in CALLBACKS.items() if v==provider)
                p["uri"] = self.origin+path
                challenge = urlsafe_b64encode(hashlib.sha256(p["verifier"].encode()).digest()).decode().rstrip("=")
                params = dict(state=p["state"],code_challenge=challenge,code_challenge_method="S256")
                if provider == "chatgpt":
                    old = self.profiles.get(profile,{})
                    endpoint = "https://"+AUTH+"/api/accounts/authorize"
                    params.update(response_type="code",client_id=old.get("client_id",DYNAMIC),
                                  redirect_uri=p["uri"],resource=RESOURCE,ext_agent_host_id=self.data["host"],
                                  nonce=p["nonce"],scope="openid profile email offline_access resource.invoke "+GRANT)
                    if not old:
                        params["agent_name_hint"]="Hex Helper"
                else:
                    endpoint = "https://openrouter.ai/auth"
                    params.update(callback_url=p["uri"], expiration="30-days")
                # A browser launch is the only external action on an explicit Connect click.
                sp.Popen(["xdg-open",endpoint+"?"+urlencode(params)],start_new_session=True,
                         stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
            except Exception:
                self.pending.pop(provider,None)
                raise
            return {"pending":True}

    def cli_login(self, provider, p):
        try:
            cli_command(provider,"login")
            cli_command(provider,"token")
            with self.lock:
                if self.pending.get(provider) is p:
                    if provider not in self.data["cli"]:
                        self.data["cli"].append(provider)
                    self.save()
        except Exception:
            exe=CLI[provider][0]
            self.errors[provider] = f"Sign-in failed. Check {exe} and the selected workspace."
        finally:
            with self.lock:
                if self.pending.get(provider) is p:
                    self.pending.pop(provider)

    def callback(self, path, query):
        provider = CALLBACKS[path]
        args = parse_qs(query, keep_blank_values=True, max_num_fields=20)
        def one(k):
            values = args.get(k,[])
            return values[0] if len(values)==1 else ""
        with self.lock:
            p = self.pending.get(provider)
            if (not p or time.monotonic()>p["deadline"] or not one("state").isascii()
                    or not hmac.compare_digest(one("state"),p["state"])):
                raise ValueError("Wrong or expired state")
            del self.pending[provider]
            try:
                if "error" in args or not one("code"):
                    raise ValueError("Authorization cancelled")
                form = dict(code=one("code"), code_verifier=p["verifier"])
                if provider == "router-account":
                    result = https("openrouter.ai","/api/v1/auth/keys",timeout=22,
                                   body=dict(form,code_challenge_method="S256"))
                    self.data["router"] = clean_token(result["key"])
                else:
                    old = self.profiles.get(p["profile"],{})
                    client = one("client_id") if "client_id" in args else old.get("client_id","")
                    if (not re.fullmatch(r"[a-zA-Z0-9._-]{3,250}",client) or client==DYNAMIC
                            or (old and old["client_id"] != client)):
                        raise ValueError("Registration mismatch")
                    result = https(AUTH,TOKEN,timeout=25,form=dict(form,client_id=client,
                                   grant_type="authorization_code",redirect_uri=p["uri"],resource=RESOURCE))
                    item = self.registration(client,result,old,p["nonce"])
                    profile = p["profile"] or hashlib.sha256((client+"\n"+item["sub"]).encode()).hexdigest()[:20]
                    self.profiles[profile] = item
                self.save()
            except Exception:
                self.errors[provider]="Authorization failed or was declined. Check the browser and retry."
                raise ValueError("Sign-in failed") from None

    def registration(self,client,result,old,nonce=None):
        if result.get("token_type","Bearer").lower() != "bearer":
            raise ValueError("Unsupported grant")
        entry = dict(old,client_id=client)
        if nonce is not None or result.get("id_token"):
            identity = check_identity(result["id_token"],client,nonce,
                                      https(AUTH,"/.well-known/jwks.json",timeout=20))
            subject = identity["sub"]
            if old and old["sub"] != subject:
                raise ValueError("Unexpected account")
            entry.update(sub=subject,label=str(identity.get("email") or "ChatGPT")[:100]+" · "+client[-5:],
                         id_token=result["id_token"])
        scopes = result["scope"].split() if "scope" in result else (old.get("scopes",[]) if nonce is None else [])
        entry.update(scopes=scopes,expires=time.time()+int(result.get("expires_in",1800)),
                     access_token=clean_token(result["access_token"]))
        if result.get("refresh_token"):
            entry["refresh_token"] = clean_token(result["refresh_token"])
        elif nonce is not None:
            entry.pop("refresh_token",None)
        return entry

    def token(self,provider,profile=""):
        with self.lock:
            if provider in CLI and provider in self.data["cli"]:
                return cli_command(provider,"token")
            if provider=="router-account" and self.data.get("router"):
                return clean_token(self.data["router"])
            if provider=="chatgpt" and profile in self.profiles:
                user = self.profiles[profile]
                if not user.get("access_token"):
                    raise ValueError("Sign in again")
                if GRANT not in user.get("scopes",[]):
                    raise ValueError("Enable ChatGPT plan usage or choose API key billing")
                if user["expires"] < time.time()+75:
                    if not user.get("refresh_token"):
                        raise ValueError("Sign in again")
                    form = dict(grant_type="refresh_token",client_id=user["client_id"],
                                refresh_token=user["refresh_token"],resource=RESOURCE)
                    result = https(AUTH,TOKEN,form=form,timeout=25)
                    user = self.registration(user["client_id"],result,user)
                    self.profiles[profile] = user
                    self.save()
                if GRANT not in user["scopes"]:
                    raise ValueError("Grant ChatGPT plan permission first")
                return user["access_token"]
        raise ValueError("Connect the account first")

    def unlink(self,provider,profile=""):
        with self.lock:
            if provider in self.pending and provider in CLI:
                raise ValueError("Finish the sign-in flow first")
            self.pending.pop(provider,None)
            self.errors.pop(provider,None)
            revoked = True
            if provider=="chatgpt" and profile in self.profiles:
                user=self.profiles[profile]
                if user.get("refresh_token"):
                    try:
                        doc=https(AUTH,"/.well-known/openid-configuration",timeout=12)
                        endpoint=urlsplit(doc["revocation_endpoint"])
                        if endpoint.scheme!="https" or endpoint.netloc!=AUTH:
                            raise ValueError()
                        https(AUTH,endpoint.path,timeout=12,form=dict(token=user["refresh_token"],
                                token_type_hint="refresh_token",client_id=user["client_id"]))
                    except Exception:
                        revoked=False
                self.profiles[profile]={k:user[k] for k in ("label","sub","client_id")}
            elif provider=="router-account":
                self.data.pop("router",None)
                revoked=False
            elif provider in CLI and provider in self.data["cli"]:
                try:
                    cli_command(provider,"logout")
                except ValueError:
                    revoked=False
                self.data["cli"].remove(provider)
            self.save()
            return {"revoked":revoked}
