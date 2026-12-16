# SPDX-License-Identifier: AGPL-3.0-only
"""Extract a verified language package without executing package scripts."""
import json
from pathlib import Path
import shutil
import sys
import zipfile

archive, dest, pair = sys.argv[1:]
dest = Path(dest)
with zipfile.ZipFile(archive) as z:
    if sum(f.file_size for f in z.infolist()) > 1_000_000_000:
        raise ValueError("Unexpected package size")
    for f in z.infolist():
        parts = f.filename.split("/")[1:]
        if not parts or f.is_dir() or parts[0] == "stanza":
            continue
        if any(s in ("", ".", "..") or "\\" in s or ":" in s for s in parts):
            raise ValueError("Unsafe member")
        if parts[0] not in ("model", "metadata.json", "sentencepiece.model", "README.md", "LICENSE"):
            continue
        path = dest.joinpath(*parts)
        path.parent.mkdir(parents=True, exist_ok=True)
        with z.open(f) as source, path.open("xb") as target:
            shutil.copyfileobj(source, target)
meta = json.loads((dest / "metadata.json").read_text())
if pair != meta["from_code"] + "-" + meta["to_code"]:
    raise ValueError("Wrong language pair")
if not (dest/"sentencepiece.model").is_file() or not (dest/"model/model.bin").is_file():
    raise ValueError("Incomplete model")
