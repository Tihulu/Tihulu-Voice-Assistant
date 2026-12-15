#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
# Only install the individually verified Rust sources in this manifest.
(
 set -euo pipefail
 umask 077
 revision=c9019af7ce2e45a2b48395f791edebaa6761235f
 repo=Tihulu/Tihulu-Voice-Assistant
 tmp=$(mktemp -d)
 trap 'rm -rf -- "$tmp"' EXIT
 cd "$tmp"
 cat > checksums <<'SUMS'
0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0  LICENSE
b2fa9b06e81791da597c3a6ceed2e2d1ddf471342b3656cb5966cdd7570e60de  hex-helper/.gitignore
dfa361c32e60c70ffad778bb430d486186ed3581922f3348bc2d8e82d3fde7e6  hex-helper/Cargo.lock
f55c099862bc5b8b3720e04c5951a8209f8d15cc2bd0fc2064b080ffe6133ed2  hex-helper/Cargo.toml
6fc122a274cc049cbc9b9b28dddeb75d9894dc210246fc67b0f8c48c1eb852eb  hex-helper/README.md
a8aedcf6783c87f74c70c1b5b247e81ee159899ba15c3a6776c3c52a9882cf9a  hex-helper/extension/brave.json
d4a9175d21c6b8314264014a2de2974bded1eaf6075640251d3c431c233091de  hex-helper/extension/bridge.js
7f1f2cd4ea939ee16a10640c6d78d5e1752233c0574f32a76a05f81cc2b17148  hex-helper/extension/firefox.json
db0252fad765a2d27d7babdda8327f465c6c7538ef6fb3fad9873869c4548aeb  hex-helper/extension/popup.html
ec7af13f2bd2639c87a360845eb762927bbc7a42389106bfddc7d2be7fdd8e30  hex-helper/extension/popup.js
ae3b07da0670c253e8f617258daaa66b4efb609764f98a8ec51e0cd6300c0488  hex-helper/extension/transport.js
e9dc2c3e0970e44ada59bad7458ebb3d692db05d3e0af95a6c84ee145ff759ca  hex-helper/extension/video.js
39c02108320b4fe46de44f7ea77e3cd7667a5974087dbd12d6ce41aad35afc1b  hex-helper/install.sh
e7b3182f5374cda29e1b4e039425c22cecb7a3dbdea7dec67964797b1d5a747a  hex-helper/src/accounts.rs
868c2d959df76be0699899c4cfc0e26c5f29e5c0af2bd0ee2aec62c4d8027b24  hex-helper/src/audio.rs
0148022e4219681298f574a0d66a7e516b7fc792eecf3b895162c93a13efd42c  hex-helper/src/browser.rs
702369e5a9582539f5f69f29faa7b12b66acd2cd4ecd74b7b9f846314a4d397f  hex-helper/src/browser_link.rs
53419ce6e698fda5d53d94007c706fa9c628328749933ddb366ea9c0e777849c  hex-helper/src/common.rs
e7692af20a179764a9383b9c13f21f62673e6c18e502f668ac22924d8f77c3f4  hex-helper/src/documents.rs
07c14000dbb519da8490cefa1a22c8328128e186f997aa7560a0a95114e83ed0  hex-helper/src/layout.rs
5de3332cb3551355dcc5ca63b46abfdc69d4f528ada76064c300d33408702090  hex-helper/src/main.rs
0a0d0e89ba818cd2c4553af888709e10955b26539a2e247530813e3e08be2128  hex-helper/src/mcp.rs
b1dc084bd2d00e6abad9702d533936bc778d24d247a055e365c8d396da0940f7  hex-helper/src/media.rs
5ef528ea4ee6a4c035425b4c1b696c1ddf33d4f499bd3e799321eda40c823ba5  hex-helper/src/memory.rs
9e645f5d785342760f96c21da1264f20b8dd12b8ea7fe2afe37799231571ab85  hex-helper/src/providers.rs
3a4c54b40e0a0da6d44bb44e2080bd509b32c19d2c4ddbee459e0d313694fbe6  hex-helper/src/registration.rs
bf642ed5f15eef61560d8f6e3fcec9015b6a6568d0c24b2e134b261077d7f5e5  hex-helper/src/schema.sql
a8ee71b5547e6d9613a36da0a66e4a4ea9bcf79e09d03e6ac988088a937316ce  hex-helper/src/server.rs
2e4ca246dd249254ddb88df71b4aa9e14276d4b86fdf3fc63abec50edb085759  hex-helper/src/store.rs
3b15186c142ab5c06043b404e1706653ec30ddae1493bfa777cb6eea855fa914  hex-helper/src/studio.rs
7dfaf82b7333cd83a8391b4f4805605409f6c1f1f7f8ba8c97eba29cb595dfcd  hex-helper/src/subtitles.rs
0a1faf87944c49ed7649b18c6da40e7e025b667709de5509b7948e5f1d1653a7  hex-helper/tests/browser_link.test.cjs
2f3470b02a9d6eb515bf8f704a1df66e5557bc01d09af76ab76b288b79209b6a  hex-helper/tests/browser_qa.py
e57fdd8486951a69485107f81758807576286e7ced724d8db5b37cbddf387a73  hex-helper/tests/test_helper.py
716f78824d480838de816e975f85b069a4900ccf724f98a38f3e7119c7ee9f23  hex-helper/tests/ui.test.cjs
59d75d119dd3d8dbf8b3529ac1d6eff3f9c02a9ec50cc6590496126c52b3f3da  hex-helper/toolchain.sh
974d148666387d1090c426e62ea285063440cd81554652a9c1a263dd2883c3b0  hex-helper/ui/app.js
47094bb450feb669b8d28423decd8c1dec163e794f88a5f2353c206b14850898  hex-helper/ui/create.css
e10babc4846e8f824cc17247b7c920fb0b1f18a1f003cb61b3079232d12f9aff  hex-helper/ui/create.js
7bb5eff5c5c2706fbb92d3ecd5ebcb501401a081cbbca53045d5cd4b99ca92c5  hex-helper/ui/icon.svg
26c7909c2fe4db2fcca33bf5dd52ad0ed40c8554da6092939ecf5f59247645ee  hex-helper/ui/index.html
a446538050ea56ffb9d03446f3252c9e4efd9fc658407c8359f58840ef34f198  hex-helper/ui/lesson.html
ee1b841e7b0870182576d1faf58520d69647779536312b981b13c6b53ccd9b70  hex-helper/ui/studio.js
f7fa2c12f19fbb716eeda45608b371e90467ed1224db455b3e9e9ad38f4aad70  hex-helper/ui/style.css
SUMS
 paths=()
 while read -r hash file; do
   [[ $hash =~ ^[0-9a-f]{64}$ && $file =~ ^(LICENSE|hex-helper/[A-Za-z0-9./_-]+)$ && $file != *..* ]] || { echo "Invalid file manifest." >&2; exit 1; }
   paths+=("$file")
 done < checksums
 [[ ${#paths[@]} -eq 44 ]] || { echo 'Incomplete file manifest.' >&2; exit 1; }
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
