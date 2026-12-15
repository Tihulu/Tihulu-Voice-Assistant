# SPDX-License-Identifier: AGPL-3.0-only
"""An opt-in, per-recording PCM tail. No audio is exposed over HTTP or MCP."""
from collections import deque
from pathlib import Path
import threading
import wave

from .storage import clock, folder_path, new_file

WINDOWS = (0, 30, 60, 120, 300)
RATE = 16000
BYTES_SEC = RATE * 2


class Tail:
    def __init__(self, seconds):
        if type(seconds) is not int or seconds not in WINDOWS:
            raise ValueError("Buffer size must be 0, 30, 60, 120 or 300 seconds")
        self.seconds = seconds
        self.lock = threading.Lock()
        self.blocks = deque()
        self.size = 0
        self.total = 0
        self.closed = False

    def append(self, pcm):
        if not self.seconds or not pcm:
            return
        with self.lock:
            if self.closed:
                return
            self.blocks.append(pcm)
            self.size += len(pcm)
            self.total += len(pcm)
            excess = self.size - self.seconds * BYTES_SEC
            while excess > 0:
                first = self.blocks.popleft()
                remove = min(len(first), excess)
                if remove < len(first):
                    self.blocks.appendleft(first[remove:])
                self.size -= remove
                excess -= remove

    def clear(self):
        with self.lock:
            self.blocks.clear()
            self.size = 0
            self.closed = True

    def snapshot(self, seconds):
        if type(seconds) is not int or not 1 <= seconds <= self.seconds:
            raise ValueError("Choose a duration inside the enabled buffer")
        with self.lock:
            if not self.size or self.closed:
                raise ValueError("No buffered audio")
            size = min(self.size, seconds * BYTES_SEC)
            data = b"".join(self.blocks)[-size:]
            return (self.total - size) // 32, self.total // 32, data

    def save(self, seconds, session_path):
        start, end, data = self.snapshot(seconds)
        target = Path(session_path)
        stem = target.stem + " " + clock(start).replace(":",".") + "-" + clock(end).replace(":",".")
        out, path = new_file(folder_path(str(target.parent), False), stem, "wav", audio=True)
        with out, wave.open(out, "wb") as w:
            w.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
            w.writeframes(data)
        return dict(path=path, start=start, end=end, samples=len(data)//2)


def text_excerpt(journal, sid, seconds, until=None, save=False):
    """Select whole confirmed speech windows overlapping a chosen capture interval."""
    if type(seconds) is not int or not 1 <= seconds <= 300:
        raise ValueError("Use 1 to 300 seconds")
    record = journal.get(sid, limit=1000000)
    info = record["session"]
    if info["source"] != "mic":
        raise ValueError("Timed excerpts need a microphone session")
    end = info["duration"] if until is None else until
    if type(end) is not int or end < 0:
        raise ValueError("Invalid end time")
    start = max(0,end-seconds*1000)
    rows = [r for r in record["rows"] if r["start"] < end and r["end"] > start and r["kind"]=="speech"]
    if not rows:
        raise ValueError("No finalized speech in this range")
    text = "\n".join(f'[{clock(r["start"])}] {r["text"]}' for r in rows)
    result = dict(text=text, start=start, end=end, last_final=rows[-1]["end"])
    if save:
        dest=Path(info["path"])
        stem=dest.stem+" "+clock(start).replace(":",".")+"-"+clock(end).replace(":",".")
        out, result["path"] = new_file(folder_path(str(dest.parent), False), stem, "txt")
        with out:
            out.write(text+"\n")
    return result
