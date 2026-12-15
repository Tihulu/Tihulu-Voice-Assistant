# SPDX-License-Identifier: AGPL-3.0-only
"""Model adapters for one-off document generation. Live assistance stays local."""
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess as sp
import threading

from . import models
from .accounts import Accounts, clean_token, CLI
from .transport import https

CLOUD = {"openai","chatgpt","gemini","google-account","claude","claude-account",
         "deepseek","router","router-account"}
LOCAL = {"local","managed"}
KINDS = {"ollama":"ollama","gguf":"llama-server"}


class Runtime:
    def __init__(self):
        self.lock = threading.RLock()
        self.process = None
        self.port = 0
        self.kind = ""

    def info(self):
        with self.lock:
            alive = self.process is not None and self.process.poll() is None
            return dict(running=alive,kind=self.kind if alive else "",port=self.port if alive else 0,
                        installed={k:bool(shutil.which(exe)) for k,exe in KINDS.items()})

    def start(self,kind,path=None):
        with self.lock:
            if self.info()["running"]:
                raise ValueError("Stop the managed model first")
            if kind not in KINDS:
                raise ValueError("Choose Ollama or llama.cpp")
            exe = shutil.which(KINDS[kind])
            if not exe:
                raise ValueError("Missing "+KINDS[kind]+". Install it or connect an existing local server.")
            with socket.socket() as sock:
                sock.bind(("127.0.0.1",0))
                port = sock.getsockname()[1]
            env = dict(os.environ)
            if kind=="ollama":
                args = [exe,"serve"]
                env.update(OLLAMA_HOST=f"127.0.0.1:{port}",OLLAMA_NO_CLOUD="1")
                env.pop("OLLAMA_ORIGINS",None)
            else:
                file = Path(path or "").expanduser().resolve(strict=True)
                if file.suffix.lower()!=".gguf" or not file.is_file():
                    raise ValueError("Select a trusted GGUF model file")
                with file.open("rb") as f:
                    if f.read(4)!=b"GGUF":
                        raise ValueError("Invalid GGUF file")
                args = [exe,"-m",str(file),"--host","127.0.0.1","--port",str(port),
                        "--alias","hex-helper","-c","16384"]
            self.process = sp.Popen(args,stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL,
                                    env=env,start_new_session=True)
            self.port,self.kind=port,kind
            return self.info()

    def stop(self):
        with self.lock:
            if self.info()["running"]:
                self.process.terminate()
                try:
                    self.process.wait(timeout=8)
                except sp.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=3)
            self.process=None
            return self.info()

    def running_port(self,expected):
        state=self.info()
        if not state["running"] or state["port"]!=expected:
            raise ValueError("Managed model changed or exited. Start it again.")
        return state["port"]


def text_result(value):
    if not isinstance(value,str) or not value.strip():
        raise ValueError("The model returned no text. Try another chat model.")
    return value.strip()


def catalog(items):
    return [{"id":x,"label":label or x} for x,label in items if isinstance(x,str) and x][:2500]


class Providers:
    def __init__(self,origin):
        self.accounts=Accounts(origin)
        self.runtime=Runtime()

    def info(self):
        return dict(accounts=self.accounts.info(),runtime=self.runtime.info())

    def credentials(self,args):
        name=args.get("provider")
        if name not in CLOUD:
            raise ValueError("Unknown provider")
        if name in (*CLI,"router-account","chatgpt"):
            return self.accounts.token(name,args.get("profile",""))
        return clean_token(args.get("key","").strip())

    def local(self,args):
        if args["provider"]=="managed":
            return self.runtime.running_port(args.get("port")),""
        return args["port"],args.get("key","")

    def list_models(self,args):
        name=args["provider"]
        if name in LOCAL:
            port,key=self.local(args)
            return catalog((m,m) for m in models.request(port,key))
        if name=="google-account":
            raise ValueError("Enter a Gemini model ID available in your Google Cloud project.")
        token=self.credentials(args)
        headers={"Authorization":"Bearer "+token}
        try:
            if name in ("openai","chatgpt"):
                result=https("api.openai.com","/v1/models",headers,timeout=18)
                if name=="chatgpt":
                    return catalog((m["slug"],m.get("display_name")) for m in result["models"]
                                   if m.get("visibility")=="list")
            elif name=="gemini":
                result=https("generativelanguage.googleapis.com","/v1beta/models?pageSize=500",
                             {"x-goog-api-key":token},timeout=18)
                return catalog((m["name"].removeprefix("models/"),m.get("displayName")) for m in result["models"]
                               if "generateContent" in m.get("supportedGenerationMethods",[]))
            elif name in ("claude","claude-account"):
                headers["anthropic-version"]="2026-10-21"
                result=https("api.anthropic.com","/v1/models?limit=100",headers,timeout=18)
            elif name=="deepseek":
                result=https("api.deepseek.com","/models",headers,timeout=18)
            else:
                result=https("openrouter.ai","/api/v1/models",headers,timeout=24)
            return catalog((m["id"],m.get("display_name") or m.get("name")) for m in result["data"])
        except (KeyError,AttributeError,TypeError):
            raise ValueError("Model list unavailable. Enter a model ID manually.") from None

    def complete(self,args,system,user):
        name=args["provider"]
        model=args.get("model","").strip()
        if not model or len(model)>250:
            raise ValueError("Select a chat model")
        messages=[{"role":"system","content":system},{"role":"user","content":user}]
        if name in LOCAL:
            port,key=self.local(args)
            return models.request(port,key,dict(model=model,messages=messages,stream=False))
        if name not in CLOUD or args.get("allowCloud") is not True:
            raise ValueError("Approve this external request first")
        key=self.credentials(args)
        headers={"Authorization":"Bearer "+key}
        try:
            if name in ("openai","chatgpt"):
                result=https("api.openai.com","/v1/responses",headers,stream=True,
                             body=dict(model=model,instructions=system,input=[messages[1]],stream=True,store=False))
            elif name in ("claude","claude-account"):
                headers["anthropic-version"]="2026-10-21"
                result=https("api.anthropic.com","/v1/messages",headers,
                             body=dict(model=model,system=system,max_tokens=6400,messages=[messages[1]]))
                result="".join(p["text"] for p in result["content"] if p.get("type")=="text")
            elif name in ("google-account","gemini"):
                model=model.removeprefix("models/")
                if not re.fullmatch(r"[a-zA-Z0-9._-]{1,140}",model) or model.startswith("."):
                    raise ValueError("Invalid Gemini model ID")
                if name=="gemini":
                    host="generativelanguage.googleapis.com"
                    path="/v1beta/models/"
                    headers={"x-goog-api-key":key}
                else:
                    project=args.get("project","").strip()
                    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{4,60}",project):
                        raise ValueError("Enter a Google Cloud project ID")
                    host="aiplatform.googleapis.com"
                    path=f"/v1/projects/{project}/locations/global/publishers/google/models/"
                    headers["x-goog-user-project"]=project
                body={"systemInstruction":{"parts":[{"text":system}]},
                      "contents":[{"role":"user","parts":[{"text":user}]}]}
                res=https(host,path+model+":generateContent",headers,body=body)
                result="".join(p.get("text","") for p in res["candidates"][0]["content"]["parts"]
                               if not p.get("thought"))
            else:
                host,path=(("api.deepseek.com","/chat/completions") if name=="deepseek" else
                           ("openrouter.ai","/api/v1/chat/completions"))
                payload=dict(model=model,messages=messages,stream=False)
                if name=="deepseek":
                    payload["thinking"]={"type":"disabled"}
                res=https(host,path,headers,body=payload)
                result=res["choices"][0]["message"]["content"]
            return text_result(result)
        except (KeyError,IndexError,AttributeError,TypeError):
            raise ValueError("No complete text was returned. Check model support and context size.") from None
