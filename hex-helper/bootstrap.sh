#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
# Only install the individually verified Rust sources in this manifest.
(
 set -euo pipefail
 umask 077
 revision=f850e28e51cf726aa04503de292a28be756402be
 repo=Tihulu/Tihulu-Voice-Assistant
 tmp=$(mktemp -d)
 trap 'rm -rf -- "$tmp"' EXIT
 cd "$tmp"
 cat > checksums <<'SUMS'
0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0  LICENSE
b2fa9b06e81791da597c3a6ceed2e2d1ddf471342b3656cb5966cdd7570e60de  hex-helper/.gitignore
ad9c670af4732c53b6d99aca94df40d0811cdd1701e43d82a55c8038e405a6d9  hex-helper/Cargo.lock
56c85c2c86f09b4da8790a50dedb212031577153980a4cc7dbfec81023b8cdf8  hex-helper/Cargo.toml
639d84b24eac13d82fa9c8264e70f7f01f2d4e507224660518fd3431ea7ab921  hex-helper/README.md
97651af443c1c583e1ee7725687d20017af7518ef52344263302345e5a912253  hex-helper/extension/brave.json
79b2a34b2b7ad56bdf49311ee68e3fd92045e52451b408c05993034f7c996199  hex-helper/extension/bridge.js
4c1f547b3b04c752b76f502e25b85908aba1316298544b865d5f67209d6f4294  hex-helper/extension/firefox.json
f4749580f1233d92c1149072d1c656a0237af06a42b13943f08f28b101e27831  hex-helper/extension/popup.html
a77850ed6df6be687645622e14cc8d82c680351a9304f5b3c50e91bf6da4c888  hex-helper/extension/popup.js
32b102edd4492b9a88c31a31291b0828bb5763acd59242b87ce91e546749ab12  hex-helper/extension/video.js
d90049728a9cf85120c742cc2289f3b17230a205174756b4970df23cb178ba88  hex-helper/install.sh
e7b3182f5374cda29e1b4e039425c22cecb7a3dbdea7dec67964797b1d5a747a  hex-helper/src/accounts.rs
868c2d959df76be0699899c4cfc0e26c5f29e5c0af2bd0ee2aec62c4d8027b24  hex-helper/src/audio.rs
d2224cf161a1455497bf82b9dcf9a2f9d4ff37a2a2d66addb6045614b88bc11f  hex-helper/src/browser.rs
53419ce6e698fda5d53d94007c706fa9c628328749933ddb366ea9c0e777849c  hex-helper/src/common.rs
e7692af20a179764a9383b9c13f21f62673e6c18e502f668ac22924d8f77c3f4  hex-helper/src/documents.rs
07c14000dbb519da8490cefa1a22c8328128e186f997aa7560a0a95114e83ed0  hex-helper/src/layout.rs
200dc52226c73e3386506d97d16b1c7710558784bf361ba7017877a8b5fe61b2  hex-helper/src/main.rs
0a0d0e89ba818cd2c4553af888709e10955b26539a2e247530813e3e08be2128  hex-helper/src/mcp.rs
2acce5951dbbd7a0f2e6aebac290837427569770db5c6dda48bc2bbca2d9346f  hex-helper/src/media.rs
5ef528ea4ee6a4c035425b4c1b696c1ddf33d4f499bd3e799321eda40c823ba5  hex-helper/src/memory.rs
9e645f5d785342760f96c21da1264f20b8dd12b8ea7fe2afe37799231571ab85  hex-helper/src/providers.rs
bf642ed5f15eef61560d8f6e3fcec9015b6a6568d0c24b2e134b261077d7f5e5  hex-helper/src/schema.sql
c0472668d624b189684ebbd9dcc304fbcbf1bf62a5c37e87786cbfa89e1219a8  hex-helper/src/server.rs
2659c694841c9c18e3d9e9b99906385bb6e3922846c4708f404596a3fe98068c  hex-helper/src/store.rs
c2a6896d930ec10189781c960eebcb32f916930d447fb044d3b88db8f1589fb0  hex-helper/src/studio.rs
648c6b4ca89de4a5eca1fc3a1acb91ab9e9e1e0b0e580e48c22531a9978d8c48  hex-helper/tests/test_helper.py
716f78824d480838de816e975f85b069a4900ccf724f98a38f3e7119c7ee9f23  hex-helper/tests/ui.test.cjs
59d75d119dd3d8dbf8b3529ac1d6eff3f9c02a9ec50cc6590496126c52b3f3da  hex-helper/toolchain.sh
e2731934088ac35fb83036bccf27a7e14d543688619a7108089ac188258a1ec4  hex-helper/ui/app.js
47094bb450feb669b8d28423decd8c1dec163e794f88a5f2353c206b14850898  hex-helper/ui/create.css
d469591499a4143a7896e199e3c3b0412dfeee8c3ec0d8bb7ffa64628ead7890  hex-helper/ui/create.js
7bb5eff5c5c2706fbb92d3ecd5ebcb501401a081cbbca53045d5cd4b99ca92c5  hex-helper/ui/icon.svg
e07fb97f20d438ae059b84f15a19367f5a9cc23676c449629c6750711dc38005  hex-helper/ui/index.html
55ec782c0a25ade5bea58dac75be4eb661e130b8dc144249dcc92dd533d56ef6  hex-helper/ui/lesson.html
ee1b841e7b0870182576d1faf58520d69647779536312b981b13c6b53ccd9b70  hex-helper/ui/studio.js
f7fa2c12f19fbb716eeda45608b371e90467ed1224db455b3e9e9ad38f4aad70  hex-helper/ui/style.css
SUMS
 paths=()
 while read -r hash file; do
   [[ $hash =~ ^[0-9a-f]{64}$ && $file =~ ^(LICENSE|hex-helper/[A-Za-z0-9./_-]+)$ && $file != *..* ]] || { echo "Invalid file manifest." >&2; exit 1; }
   paths+=("$file")
 done < checksums
 [[ ${#paths[@]} -eq 38 ]] || { echo 'Incomplete file manifest.' >&2; exit 1; }
 fetch=(curl --proto '=https' --proto-redir '=https' -fsSL --retry 2)
 if "${fetch[@]}" --max-time 150 "https://codeload.github.com/$repo/tar.gz/$revision" -o repo.tar.gz; then
   prefix=$(tar -tzf repo.tar.gz | sed -n '1{s#/.*##;p;}')
   [[ $prefix =~ ^[A-Za-z0-9._-]+$ && $prefix != . && $prefix != .. ]] || exit 1
   entries=()
   for path in "${paths[@]}"; do entries+=("$prefix/$path"); done
   tar -xzf repo.tar.gz --no-same-owner --no-same-permissions --strip-components=1 -- "${entries[@]}"
 else
   echo 'Retrying the pinned source files individually…'
   for path in "${paths[@]}"; do
     mkdir -p "$(dirname "$path")"
     "${fetch[@]}" --max-time 40 "https://raw.githubusercontent.com/$repo/$revision/$path" -o "$path"
   done
 fi
 for path in "${paths[@]}"; do
   [[ -f $path && ! -L $path ]] || { echo "Missing file $path" >&2; exit 1; }
 done
 sha256sum --check --strict --quiet checksums
 bash hex-helper/install.sh
)
