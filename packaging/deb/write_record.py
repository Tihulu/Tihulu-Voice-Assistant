# SPDX-License-Identifier: AGPL-3.0-only
"""Write the installed Python file list for this single-application staging tree."""
import base64
import csv
import hashlib
import os
import sys
from pathlib import Path


def write_record(prefix):
    runtime = prefix / "share/tihulu-jarvis/python"
    record, = runtime.glob("tihulu_jarvis-*.dist-info/RECORD")
    rows = []
    for path in sorted(prefix.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Unexpected symlink in the Debian payload: {path}")
        if path.is_dir():
            continue
        name = os.path.relpath(path, runtime)
        if path == record:
            rows.append((name, "", ""))
        else:
            data = path.read_bytes()
            digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode("ascii").rstrip("=")
            rows.append((name, "sha256=" + digest, len(data)))

    with record.open("w", encoding="utf-8", newline="") as stream:
        csv.writer(stream).writerows(rows)


if __name__ == "__main__":
    write_record(Path(sys.argv[1]))
