#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
# Download a fixed Jarvis source tree. Install only the verified helper payload.
(
  set -euo pipefail
  umask 077
  revision=70cb2633335e346badb7e79fc5ce2524ac3864de
  repo=Tihulu/Tihulu-Voice-Assistant
  tmp=$(mktemp -d)
  trap 'rm -rf -- "$tmp"' EXIT
  cd "$tmp"
  cat > checksums <<'SUMS'
0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0  LICENSE
6feaded4e28ea86e001a6751b4e3d960e8b7c31b9616ff9936b79297086e809b  hex-helper/.gitignore
791c067f949e3a915ea9dc81098eaacd803a7f78818e546db9e1ae91abcd8223  hex-helper/README.md
6ca164cbff2974113cf6b7892de05f68b47dfbef7f9a217bc6fa39b562eaeec5  hex-helper/helper/__init__.py
e905c95e984ba0b429187d3b74ba549acdcb42e50de26f4a97303abf3f04da44  hex-helper/helper/accounts.py
51b20b43370dc7e9defb2be39974b18a8c28a04360da2d9a929a6a20adef5f18  hex-helper/helper/audio.py
bb20e5618255f27ac4fb4412b944d196fb40231e987f59d92459001fe4e4b702  hex-helper/helper/documents.py
f3d93ee15f4950ca09a05a9e7b945b940925f4f36bc2f257dedac84bcb991e63  hex-helper/helper/mcp.py
fbfb9052375a5cf8dc29d44fdf43890f771a662b38b63555a8882ce3a13f89ea  hex-helper/helper/memory.py
b4019205bbf712bfdabecd24d3bab9c0d86f77afaec3174c102617895d374f0c  hex-helper/helper/models.py
255acd48325d2eac50a6f093bf895025a8a69f21c0396f27d7994c13b2e0f51e  hex-helper/helper/providers.py
dca01cbf2b99b3b66e4db549a847894552bb97de4b776227bd8c754b3c943f94  hex-helper/helper/rewind.py
c0fc98a7e44bb5cd31a2a4eda5017006f464de3a2bb280c02179a5b27a0095c4  hex-helper/helper/server.py
8d4f4edb8415dbe5fcb10d27967f77ca4a68f7d77989a685ad2217d6c0d769cd  hex-helper/helper/slides.py
89490da77ae7cb1f5e5e37217f4a7ec436d482660c21925b0b5642e322de7b80  hex-helper/helper/storage.py
a68ef2908c4130ef785342c80ea27e2fbfd7c06327b1012612021a1dd2190a1f  hex-helper/helper/transport.py
26e661907aab751c8ca10ad9e4899dafff3004f84a541169bcaf8c9f27e2fc1d  hex-helper/helper/workshop.py
79179ab549209f5d127f28d0f1e4919ac8582765706346695d7c6c4fb002a1c1  hex-helper/install.sh
12e32868a54c5d9808345fbc6f8deaa40ac400ce77972eb749d30b4029ffb0b2  hex-helper/main.py
95aa1642333883e574b164d3562819c1b4cf712ceabf4a77cfd43ac24fe9b4f3  hex-helper/tests/test_create.py
c84c7c2a29ea8c5ba03636036082fc10a3b29740492ab1225964aa22c61fed3f  hex-helper/tests/test_helper.py
c12422f93be45ff2e32205035336cbe0fa8dcb85c6d1de58399da6f16d5110dc  hex-helper/tests/ui.test.cjs
a434333189a68f82f7a9b87a700ac5f7f5b4d59032e537ca2bb6fa205eb9b238  hex-helper/ui/app.js
091fb3f5a5870c206c88865bab28564baf354f1b695a07238a8b1c4e2b7bf02a  hex-helper/ui/create.css
973eff213837a8211a50db38d051fb4029bcf776aab0a5696ffb42d5cf188a7f  hex-helper/ui/create.js
7bb5eff5c5c2706fbb92d3ecd5ebcb501401a081cbbca53045d5cd4b99ca92c5  hex-helper/ui/icon.svg
9b02bf02f4ead015c61add1e4a286019f70c1d61e5b76dc94bc6f6495a122fb0  hex-helper/ui/index.html
013919ef4cadb703b330e0451e11d6ad8844d18e93723f9d822f3b8fc884f981  hex-helper/ui/studio.js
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
