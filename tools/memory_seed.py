#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Archive seed: turn the conversation archive into inspectable memory records.

Bulk-loading raw transcripts into a memory system produces noise; the value
is per-turn provenance. This tool reads a turn index (one line per turn:
`[chat / T#] U: ... || A: ...`) and writes one bounded memory record per turn,
each carrying its chat, turn number and the archive digest it was read from.
The records load into `project_memory` unchanged — that boundary is the point:
the archive feeds our memory, not somebody else's.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

MAX_RECORDS = 512
MAX_BODY_BYTES = 8 * 1024
TURN = re.compile(r"^\[(.+?) / T(\d+)\] U: (.*?) \|\| A: (.*)$")


def parse(index_text, archive_digest="unknown"):
    """One record per turn, bounded, with its provenance stated."""
    if not isinstance(index_text, str):
        raise SystemExit("index text required")
    records = []
    seen = set()
    for line in index_text.splitlines():
        match = TURN.match(line)
        if not match:
            continue
        chat, turn, asked, answered = match.groups()
        identity = (chat, turn)
        if identity in seen:
            # The index may repeat a turn across extraction passes; the first
            # occurrence is the record, the rest are the same turn again.
            continue
        seen.add(identity)
        body = "Sahibin isteği: %s\nAsistan sonucu: %s" % (asked.strip(), answered.strip())
        body_bytes = body.encode("utf-8")
        if len(body_bytes) > MAX_BODY_BYTES:
            body = body_bytes[:MAX_BODY_BYTES].decode("utf-8", "ignore")
        # The chat name alone is not an identity: two archives spell a chat
        # with different casing, so the id carries a short digest of it.
        slug = "%s-%s/t%s" % (chat.replace(" ", "-").lower(),
                              hashlib.sha256(chat.encode("utf-8")).hexdigest()[:6], turn)
        records.append({
            "record_id": slug,
            "terms": _terms(asked + " " + answered),
            "body": body,
            "source": "chathistory/02-GPT-28/masterplan.md chat=%s turn=%s sha=%s" % (chat, turn, archive_digest),
            "revision": 1,
            "parent_digest": "",
        })
        if len(records) >= MAX_RECORDS:
            break
    if not records:
        raise SystemExit("no turns parsed from the index")
    ids = [record["record_id"] for record in records]
    if len(set(ids)) != len(ids):
        raise SystemExit("duplicate turn identity in the index")
    return records


def _terms(text):
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z0-9-]{2,}", text.lower())]
    # A record always carries at least one stated term, even for a bare turn.
    return list(dict.fromkeys(words))[:24] or ("archive", "turn")


def seed(records):
    return {"kind": "archive-memory-seed", "records": records}


def main(argv):
    index_path = Path(argv[1]) if len(argv) > 1 else Path("turn-index.txt")
    digest = argv[2] if len(argv) > 2 else "unknown"
    records = parse(index_path.read_text(encoding="utf-8", errors="replace"), digest)
    print(json.dumps(seed(records), ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))