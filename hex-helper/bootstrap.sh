#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
# Download a fixed Jarvis source tree. Install only the verified helper payload.
(
  set -euo pipefail
  umask 077
  revision=483d2b30601ec9954c2a4b430ba5fa8df72fd425
  repo=Tihulu/Tihulu-Voice-Assistant
  tmp=$(mktemp -d)
  trap 'rm -rf -- "$tmp"' EXIT
  cd "$tmp"
  cat > checksums <<'SUMS'
0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0  LICENSE
6feaded4e28ea86e001a6751b4e3d960e8b7c31b9616ff9936b79297086e809b  hex-helper/.gitignore
5b2c4f5f92b38ecca94bd9a889d51500844a2508041d0fb9189c2f4b1fe7c947  hex-helper/README.md
de390d5d7706e3d778b99c95ecc36feff768f2acfeefe9ac26f088be2fdb1579  hex-helper/helper/__init__.py
51b20b43370dc7e9defb2be39974b18a8c28a04360da2d9a929a6a20adef5f18  hex-helper/helper/audio.py
f3d93ee15f4950ca09a05a9e7b945b940925f4f36bc2f257dedac84bcb991e63  hex-helper/helper/mcp.py
fbfb9052375a5cf8dc29d44fdf43890f771a662b38b63555a8882ce3a13f89ea  hex-helper/helper/memory.py
b4019205bbf712bfdabecd24d3bab9c0d86f77afaec3174c102617895d374f0c  hex-helper/helper/models.py
dca01cbf2b99b3b66e4db549a847894552bb97de4b776227bd8c754b3c943f94  hex-helper/helper/rewind.py
2f6ad22d1c9d0db69e6fc7fedadca8238937d68029da66bd5fe30f03a4ec7522  hex-helper/helper/server.py
ad4993af3c70b94690db0982e4700dde81ccbe377bdf19f7a96a6c9a624c05a5  hex-helper/helper/storage.py
1919b2345eb8cc0728cbaf01e40ea5a2cacdab748e11f67e676afe46f335a55e  hex-helper/install.sh
cddd32815caace0cf619d5fdc21e698432d0b8b0e5024bed9c86f4bc7153b943  hex-helper/main.py
b00f0ed1c987f77c75967b02ec5c413d86314a49712f3a188ead82c1ec10ea9b  hex-helper/tests/test_helper.py
08724a02dfb7e4953a40444776aaebf19c3f87441238f454b7b318a5e60366a9  hex-helper/tests/ui.test.cjs
b76b276e4bba341f1fd67f511271b742afeccd917a642856cfc59b8615ef338d  hex-helper/ui/app.js
7bb5eff5c5c2706fbb92d3ecd5ebcb501401a081cbbca53045d5cd4b99ca92c5  hex-helper/ui/icon.svg
bf5d5c9a4904a14971f7632b06c5a3f883fa2029d95418f77a5e5ee5bc0b2200  hex-helper/ui/index.html
815ebd1addbed657900a98c8acec975c2450e9c02a88ac661cc24a375a19c056  hex-helper/ui/studio.js
f7fa2c12f19fbb716eeda45608b371e90467ed1224db455b3e9e9ad38f4aad70  hex-helper/ui/style.css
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
