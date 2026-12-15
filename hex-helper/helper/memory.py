# SPDX-License-Identifier: AGPL-3.0-only
"""Search original excerpts locally. Dense vectors require explicit indexing by session."""
from array import array
import heapq
import math
import threading

from . import models
from .storage import LOCK, clock, connect, plain
from contextlib import closing

BUSY = threading.Lock()
MAX_PARTS = 3000


def fold(text):
    return text.casefold().replace("i\u0307","i")


def parts(text):
    # File imports often consist of one long string. Preserve offsets for citations.
    start=0
    while start<len(text):
        end=min(start+850,len(text))
        if end<len(text):
            split=text.rfind(" ",start+480,end)
            if split>start:
                end=split
        yield start,text[start:end]
        start=end


def vector(values):
    if (not isinstance(values,list) or not 1<=len(values)<=16384 or
            any(type(n) not in (int,float) or not math.isfinite(n) for n in values)):
        raise ValueError("Invalid embedding")
    norm=math.hypot(*values)
    if not norm or not math.isfinite(norm):
        raise ValueError("Empty embedding")
    return array("f",(n/norm for n in values))


def embed(args,texts):
    name=plain(args.get("embedding",""),180)
    if not name or not texts:
        raise ValueError("Choose an embedding model and non-empty text")
    res=models.request(args["port"],args.get("key",""),dict(model=name,input=texts,encoding_format="float"),
                       embeddings=True)
    data=sorted(res,key=lambda r:r["index"])
    if [r["index"] for r in data]!=list(range(len(texts))):
        raise ValueError("Incomplete embedding response")
    return [vector(r["embedding"]) for r in data]


def index(j,args):
    if not BUSY.acquire(False):
        raise ValueError("Another indexing request is active")
    try:
        sid=args["id"]
        session=j.get(sid,limit=1000000)
        if session["session"]["state"]=="active":
            raise ValueError("Finish recording before indexing")
        chunks=[(r["seq"],pos,text) for r in session["rows"] for pos,text in parts(r["text"])]
        if not chunks or len(chunks)>MAX_PARTS:
            raise ValueError("Choose a non-empty session of at most 3000 text chunks")
        data=[]
        dims=None
        name=plain(args["embedding"],180)
        for start in range(0,len(chunks),8):
            group=chunks[start:start+8]
            vectors=embed(args,[c[2] for c in group])
            for (seq,pos,text),v in zip(group,vectors):
                if dims is not None and len(v)!=dims:
                    raise ValueError("Embedding size changed during indexing")
                dims=len(v)
                data.append((sid,seq,pos,len(text),args["port"],name,v.tobytes()))
        with LOCK,j.db:
            j.db.execute("DELETE FROM memory WHERE session=?",(sid,))
            j.db.executemany("INSERT INTO memory VALUES (?,?,?,?,?,?,?)",data)
        return {"parts":len(data),"model":name}
    finally:
        BUSY.release()


def clear(j,sid):
    with LOCK,j.db:
        j.db.execute("DELETE FROM memory WHERE session=?",(sid,))
    return {}


def lookup(j,args):
    q=plain(args["query"],300)
    if not q:
        raise ValueError("Enter a search term")
    semantic=args.get("semantic") is True
    targets=fold(q).split()
    if semantic:
        name=plain(args.get("embedding",""),180)
        with LOCK:
            match=j.db.execute("SELECT 1 FROM memory WHERE port=? AND model=? LIMIT 1",
                               (args["port"],name)).fetchone()
        if not match:
            raise ValueError("Index a session with this embedding model and port first.")
        query=embed(args,[q])[0]

    def ranked(db):
        if semantic:
            result=db.execute("""SELECT s.id,s.title,s.created,s.source,e.seq,e.start,e.end,
              m.pos,substr(e.text,m.pos+1,m.size) AS text,m.vector
              FROM memory m JOIN sessions s ON s.id=m.session JOIN entries e ON e.seq=m.seq
              WHERE m.port=? AND m.model=?""",(args["port"],name))
        else:
            result=db.execute("""SELECT s.id,s.title,s.created,s.source,e.seq,e.start,e.end,e.text
              FROM sessions s JOIN entries e ON s.id=e.session""")
        for r in result:
            if semantic:
                v=array("f")
                v.frombytes(r["vector"])
                if len(v)!=len(query):
                    raise ValueError("Model dimensions changed. Rebuild the index.")
                score=sum(x*y for x,y in zip(v,query))
                spans=[(r["pos"],r["text"])]
            else:
                spans=parts(r["text"])
            for pos,body in spans:
                if not semantic:
                    text=fold(body)
                    title=fold(r["title"])
                    hits=sum(1 for w in set(targets) if w in text)
                    score=hits+3*(fold(q) in text)+0.4*(fold(q) in title)
                    if score<=0:
                        continue
                hit={k:r[k] for k in ("id","seq","title","start","end","created","source")}
                yield dict(hit,offset=pos,text=body,score=round(score,5))

    with closing(connect(readonly=True)) as db:
        return {"items":heapq.nlargest(12,ranked(db),key=lambda r:(r["score"],r["created"],r["seq"]))}


def answer(j,args):
    refs=args.get("refs")
    if not isinstance(refs,list) or not 1<=len(refs)<=6 or not plain(args.get("question","")):
        raise ValueError("Select up to six excerpts and enter a question")
    sources=[]
    with LOCK:
        for i,ref in enumerate(refs,1):
            row=j.db.execute("""SELECT s.title,s.source,e.start,e.text FROM entries e
                                JOIN sessions s ON e.session=s.id WHERE s.id=? AND e.seq=?""",
                             (ref["id"],ref["seq"])).fetchone()
            text=next((body for pos,body in parts(row["text"]) if pos==ref["offset"]),None) if row else None
            if not text:
                raise ValueError("The selection changed. Search again.")
            stamp=clock(row["start"]) if row["source"]=="mic" else "file"
            sources.append(f'[{i}] {row["title"]} ({stamp})\n{text}')
    prompt=("Answer using only these excerpts. Cite a source number like [1] after each claim. "
            "If the information is missing, say so. Reply in the language of the question.")
    return {"text":models.complete(args,prompt,dict(question=args["question"][:1500],excerpts=sources))}
