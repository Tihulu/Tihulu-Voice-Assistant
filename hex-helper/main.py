#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
import argparse
import http.client
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import time

from helper import VERSION, mcp, server
from helper import workshop, documents, providers
from helper.storage import RUN, private, clock


def call(op,args=None,timeout=12):
    try:
        config=json.loads(server.DISCOVERY.read_text())
        c=http.client.HTTPConnection("127.0.0.1",config["port"],timeout=timeout)
        try:
            c.request("POST","/api/"+op,json.dumps(args or {}).encode(),
                      {"Content-Type":"application/json","Authorization":"Bearer "+config["token"]})
            r=c.getresponse()
            res=json.loads(r.read())
            if r.status!=200:
                raise ValueError(res["error"])
            return res
        finally:
            c.close()
    except (OSError,http.client.HTTPException):
        raise ConnectionError("Engine offline. Run hex-helper engine or open Hex Helper.") from None


def launch_engine(desktop):
    try:
        call("status",timeout=1)
        return
    except ConnectionError:
        pass
    private(RUN)
    args=[sys.executable,str(Path(__file__).resolve()),"engine"]
    if desktop:
        args.append("--desktop")
    with (RUN/"engine.log").open("w") as log:
        env=dict(os.environ)
        env.pop("HEX_HELPER_MODEL_KEY",None)
        proc=sp.Popen(args,stdin=sp.DEVNULL,stdout=log,stderr=log,start_new_session=True,env=env)
    for _ in range(100):
        time.sleep(.05)
        try:
            call("status",timeout=1)
            return
        except ConnectionError:
            if proc.poll() is not None:
                break
    raise RuntimeError(f"Engine failed. See {RUN}/engine.log")


def gui():
    launch_engine(True)
    info=json.loads(server.DISCOVERY.read_text())
    url=f'http://127.0.0.1:{info["port"]}/#{info["token"]}'
    # Keep bearer credentials out of process arguments and shell history.
    page=RUN/"open.html"
    page.write_text('<!doctype html><meta charset="utf-8"><meta name="referrer" content="no-referrer">'
                    '<meta http-equiv="refresh" content="0;url='+url+'"><title>Hex Helper</title>')
    link=page.as_uri()
    app=next((shutil.which(x) for x in ("brave-browser","brave-browser-stable","google-chrome",
             "google-chrome-stable","chromium","chromium-browser") if shutil.which(x)),None)
    if app and os.getenv("HEX_HELPER_BROWSER")!="default":
        args=[app,"--class=HexHelper","--app="+link,"--window-size=1280,840"]
    else:
        args=["xdg-open",link]
    sp.Popen(args,start_new_session=True,stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL)


def event(data):
    print(json.dumps(data,ensure_ascii=False),flush=True)


def watch(text=False):
    last=None
    seq=0
    prev=""
    while True:
        job=call("status")
        if job.get("id")!=last:
            last,seq=job.get("id"),0
        if last:
            try:
                page=call("read",dict(id=last,after=seq))
            except ValueError:
                time.sleep(.5)
                continue
            for row in page["rows"]:
                seq=row["seq"]
                if text:
                    from helper.storage import clock, plain
                    print(f'[{clock(row["start"])}] {plain(row["text"],1000000)}',flush=True)
                else:
                    event(dict(type="entry",id=last,**row))
            if page["more"]:
                continue
        key=(job.get("id"),job["state"],job.get("draft"))
        if not text and key!=prev:
            event(dict(type="status",**job))
            prev=key
        time.sleep(.45)


def produce(opts):
    """Same request format as the studio. Do not put credentials in the argument vector."""
    launch_engine(False)
    if opts["id"]:
        items=[]
        cursor=0
        while True:
            page=call("read",{"id":opts["id"],"after":cursor})
            session=page["session"]
            for entry in page["rows"]:
                cursor=entry["seq"]
                stamp="["+clock(entry["start"])+"] " if session["source"]=="mic" else ""
                items.append(stamp+entry["text"])
            if not page["more"]:
                break
        text="\n".join(items)
        default_title=session["title"]
        dest=Path(session["path"]).parent
    else:
        file=opts["input"]
        text=sys.stdin.read(90001) if file=="-" else Path(file).expanduser().read_text(encoding="utf-8")
        default_title="" if file=="-" else Path(file).stem
        dest=Path.cwd()
    kind=opts["provider"]
    if kind in providers.CLOUD and not opts["allow_cloud"]:
        raise ValueError("This sends text externally. Pass --allow-cloud to proceed.")
    if kind!="offline" and not opts["model"]:
        raise ValueError("Choose --model ID")
    args=workshop.prepare(dict(title=opts["title"] or default_title,source=text,
                               guidance=opts["instructions"],mask=opts["mask"]))
    args.update(provider=kind,model=opts["model"],mode=opts["mode"],size=opts["size"],lang=opts["lang"],
                project=opts["project"],profile=opts["profile"],port=opts["port"],allowCloud=opts["allow_cloud"])
    if kind in ("openai","deepseek","router","claude","gemini","local"):
        args["key"]=os.getenv("HEX_HELPER_MODEL_KEY","")
    if kind=="managed":
        args["port"]=call("connections")["runtime"]["port"]
    result=call("compose",args)
    try:
        while True:
            state=call("production",result)
            if state["state"]!="running":
                break
            time.sleep(.5)
    except KeyboardInterrupt:
        call("production",dict(result,cancel=True))
        raise
    if state["state"]!="ready":
        raise ValueError(state.get("message","Cancelled"))
    if "draft" not in state:
        raise ValueError("Model did not produce a structured document. Try a different model or the desktop editor.")
    folder=str(Path(opts["folder"] or dest).expanduser().resolve())
    for kind in dict.fromkeys(opts["format"] or ["report"]):
        event(call("publish-file",dict(draft=state["draft"],format=kind,theme=opts["theme"],folder=folder,
                                       evidence=opts["evidence"]),timeout=30))


def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description="Jarvis • Hex Helper")
    parser.add_argument("--version",action="version",version=VERSION)
    sub=parser.add_subparsers(dest="cmd")
    sub.add_parser("gui",help="Open the desktop window")
    p=sub.add_parser("engine",help="Run the local engine without a window or microphone capture")
    p.add_argument("--desktop",action="store_true",help=argparse.SUPPRESS)
    p=sub.add_parser("opencode",help="Print a config fragment without changing OpenCode files")
    p.add_argument("--v1",action="store_true")
    sub.add_parser("mcp", help="Read-only MCP over stdio")
    sub.add_parser("connections",help="Show connector status without secrets")
    p=sub.add_parser("compose",help="Create one draft and export one or more files")
    source=p.add_mutually_exclusive_group(required=True)
    source.add_argument("--id",help="Journal session ID")
    source.add_argument("--input",help="UTF-8 source file or - for stdin")
    p.add_argument("--provider",choices=sorted(providers.CLOUD|providers.LOCAL|{"offline"}),default="offline")
    p.add_argument("--mode",choices=workshop.MODES,default="general")
    p.add_argument("--lang",choices=workshop.LANG,default="tr")
    p.add_argument("--theme",choices=documents.PALETTES,default="ink")
    p.add_argument("--size",type=int,choices=range(1,13),default=5)
    p.add_argument("--format",choices=documents.FORMATS,action="append")
    p.add_argument("--port",type=int,default=1337)
    for name in ("model","title","instructions","project","profile","folder"):
        p.add_argument("--"+name,default="")
    for name in ("evidence","allow-cloud","mask"):
        p.add_argument("--"+name,action="store_true")
    sub.add_parser("watch").add_argument("--text",action="store_true",help="Print finalized lines as plain text")
    for action in ("status","toggle","pause","resume","stop","shutdown","devices","doctor"):
        sub.add_parser(action)
    p=sub.add_parser("clip",help="Save an explicitly buffered microphone tail as WAV")
    p.add_argument("seconds",type=int,choices=[30,60,120,300])
    p=sub.add_parser("excerpt",help="Read the last seconds of confirmed speech, optionally save TXT")
    p.add_argument("seconds",type=int)
    p.add_argument("--id")
    p.add_argument("--save",action="store_true")
    sub.add_parser("mark").add_argument("label",nargs="?",default="Bookmark")
    sub.add_parser("list").add_argument("query",nargs="?",default="")
    p=sub.add_parser("read")
    p.add_argument("id")
    p.add_argument("--after",type=int,default=0)
    p=sub.add_parser("start",help="Start background transcription, including when no UI is open")
    for opt in ("folder","title","language","stt","device","file"):
        p.add_argument("--"+opt)
    p.add_argument("--buffer",type=int,choices=[0,30,60,120,300],default=0,
                   help="Keep a short rolling PCM buffer in memory for this session")
    p.add_argument("--format",choices=["txt","md","srt"],dest="fmt")
    p.add_argument("--mode",choices=["auto","stream","clips"])
    args=vars(parser.parse_args())
    cmd=args.pop("cmd")
    if cmd in (None,"gui"):
        return gui()
    if cmd=="engine":
        return server.serve(args["desktop"])
    if cmd=="compose":
        return produce(args)
    if cmd=="connections":
        launch_engine(False)
    if cmd=="mcp":
        return mcp.main()
    if cmd=="opencode":
        return print(json.dumps(mcp.opencode(1 if args["v1"] else 2),indent=2))
    if cmd=="doctor":
        return event(dict(version=VERSION,**server.audio.devices(),hex=server.audio.hex_path(),
                          opencode=shutil.which("opencode"),browser=shutil.which("xdg-open")))
    if cmd=="toggle":
        launch_engine(False)
        response=call("toggle")
        event(response)
        if shutil.which("notify-send"):
            text="Saving transcript" if response["state"]=="finishing" else "Microphone starting • Toggle again to stop"
            sp.run(["notify-send","Hex Helper",text],timeout=4,check=False)
        return
    if cmd=="watch":
        return watch(args["text"])
    if cmd=="start":
        launch_engine(False)
        file=args.pop("file")
        buffer=args.pop("buffer")
        if args["folder"]:
            args["folder"]=str(Path(args["folder"]).expanduser().resolve())
        args=dict(buffer=buffer,settings={k:v for k,v in args.items() if v is not None},
                  file=str(Path(file).expanduser().resolve()) if file else "")
    event(call(cmd,args))


if __name__=="__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (RuntimeError,ValueError,OSError) as exc:
        sys.exit(str(exc))
