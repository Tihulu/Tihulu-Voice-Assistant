#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
# Download a fixed Jarvis source tree. Install only the verified helper payload.
(
  set -euo pipefail
  umask 077
  revision=b1e9a7f4fbf0bacda6614fd528affceba7e616db
  repo=Tihulu/Tihulu-Voice-Assistant
  tmp=$(mktemp -d)
  trap 'rm -rf -- "$tmp"' EXIT
  cd "$tmp"
  cat > checksums <<'SUMS'
0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0  LICENSE
6feaded4e28ea86e001a6751b4e3d960e8b7c31b9616ff9936b79297086e809b  hex-helper/.gitignore
c2d58267e3d594a95d9b6735f97d8a87c024bd037f9365f86a4af71239105584  hex-helper/README.md
c87ffa6af9871a1eb4f1e2ae8ce9f52bc1cd1c58b9e819664f959f192c0961a5  hex-helper/helper/__init__.py
2bd3973088ac0b2b39c214e353c41af6305c1bddcd5af6ce740bead3830ec029  hex-helper/helper/audio.py
f3d93ee15f4950ca09a05a9e7b945b940925f4f36bc2f257dedac84bcb991e63  hex-helper/helper/mcp.py
d5777d5d731aca1d0b322a0041b157c4e78d997f4541f50842f22557fb566b6e  hex-helper/helper/models.py
f3cd5f78f25191f3b55057edfcd84604f4642875db1101b351898a7311eb9561  hex-helper/helper/server.py
bdc1072e4f6dbfe8a1bf081e76a53515a531b5db1d10bb4ec8c43df706508b5f  hex-helper/helper/storage.py
58293d2a7f363d4de56dac9cb2390323fcbb15f8c4ca4e00cfec66ade21a9354  hex-helper/install.sh
5ffc680e8489cfe5a93f750e9685dc4fd29d093c22aed5b0476b86d3b00192ca  hex-helper/main.py
960af7e4c2c8e48763b5e0911f9604b2aeceee37550744b091025bc33a7202a2  hex-helper/tests/test_helper.py
997c95aa56bde40f280c269eaaa22821b37bbb12e9c85c4d1e9276fa0163ab97  hex-helper/tests/ui.test.cjs
a39e6f4593e0bfc43fb02bf273953421933a3c0701bc44301d0b8271bccade2d  hex-helper/ui/app.js
7bb5eff5c5c2706fbb92d3ecd5ebcb501401a081cbbca53045d5cd4b99ca92c5  hex-helper/ui/icon.svg
1cd648cfb530137a697be8ab9576d36c484a64e887ed2f6ddcd10b3d9d26aed4  hex-helper/ui/index.html
609f70a96cca0a95ce77770b75a9466897c65484109a766f36f8c04af0e5a17c  hex-helper/ui/style.css
SUMS
  echo 'Downloading Hex Helper from the Jarvis repository…'
  if curl --proto '=https' --proto-redir '=https' -fsSL --retry 2 --max-time 100 \
      "https://codeload.github.com/$repo/tar.gz/$revision" -o repo.tar.gz; then
    /usr/bin/python3 -I - repo.tar.gz <<'PY'
from pathlib import Path
import sys, tarfile
wanted = {row.split()[1] for row in Path("checksums").read_text().splitlines()}
with tarfile.open(sys.argv[1],"r:gz") as archive:
    for m in archive:
        path = m.name.partition("/")[2]
        if path not in wanted:
            continue
        if not m.isfile() or m.size > 2_000_000:
            raise SystemExit("Unexpected archive entry")
        dest = Path(path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as target:
            target.write(archive.extractfile(m).read())
PY
  else
    echo 'Retrying the pinned source files individually…'
    while read -r hash file; do
      mkdir -p "$(dirname "$file")"
      curl --proto '=https' --proto-redir '=https' -fsSL --retry 2 --max-time 40 \
         "https://raw.githubusercontent.com/$repo/$revision/$file" -o "$file"
    done <checksums
  fi
  sha256sum --check --strict --quiet checksums
  bash hex-helper/install.sh
)
