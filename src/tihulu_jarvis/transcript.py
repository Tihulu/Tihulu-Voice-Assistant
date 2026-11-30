# SPDX-License-Identifier: AGPL-3.0-only
# Distributed without warranty; see LICENSE for the full terms.
"""Export a conversation the owner had, as a bounded local file.

An export is a rendering of what the session holds: messages with their speaker
and time, and nothing else. No endpoint, no model path, no profile rule and no
policy decision is written, because none of those are part of what was said.
The write is atomic and the file is private by mode.
"""
import os
import tempfile
from pathlib import Path

from .voice.m1 import Hold

MAX_BYTES = 1048576
MAX_MESSAGES = 500


def render(history, started=None):
    """The conversation as bounded text, oldest first.

    A message that is not a (role, content) pair is skipped rather than guessed
    at, the total is bounded, and a cut is stated at the end rather than hidden.
    """
    header = ""
    if started is not None:
        header = ("# TIHULU JARVIS conversation exported locally\n"
                  "# fields: speaker, time, text. Nothing else is recorded.\n")
    lines = []
    total = len(header.encode("utf-8"))
    notice = ""
    if len(history) > MAX_MESSAGES:
        notice = f"# truncated: only the first {MAX_MESSAGES} entries were considered.\n"
    for entry in history[:MAX_MESSAGES]:
        role = getattr(entry, "role", None)
        content = getattr(entry, "content", None)
        if not isinstance(role, str) or not isinstance(content, str):
            continue
        line = "%s: %s\n" % (role, content.replace("\r\n", " ").replace("\n", " "))
        size = len(line.encode("utf-8"))
        if total + size > MAX_BYTES:
            notice = f"# truncated: the conversation exceeds the {MAX_BYTES}-byte limit.\n"
            break
        lines.append(line)
        total += size
    # Reserve room for a notice only if the export actually needs one.
    budget = MAX_BYTES - len(notice.encode("utf-8"))
    while total > budget:
        total -= len(lines.pop().encode("utf-8"))
    return (header + "".join(lines) + notice) or "\n"


def write(path, text):
    """Write one export atomically, privately, or refuse with a reason."""
    if not isinstance(path, str) or not path:
        raise Hold("invalid_local_settings")
    target = Path(path)
    if not target.is_absolute():
        raise Hold("invalid_local_settings")
    if len(text.encode("utf-8")) > MAX_BYTES:
        raise Hold("export_too_large")
    parent = target.parent
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix="tihulu-export-", dir=str(parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, target)
        tmp = None
    finally:
        if tmp:
            Path(tmp).unlink(missing_ok=True)
    return str(target)
