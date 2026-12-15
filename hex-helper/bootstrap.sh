#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
# Only install the individually verified Rust sources in this manifest.
(
 set -euo pipefail
 umask 077
 revision=1504289cd13107a3865d9f21cab55e9d5243160c
 repo=Tihulu/Tihulu-Voice-Assistant
 tmp=$(mktemp -d)
 trap 'rm -rf -- "$tmp"' EXIT
 cd "$tmp"
 cat > checksums <<'SUMS'
0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0  LICENSE
b2fa9b06e81791da597c3a6ceed2e2d1ddf471342b3656cb5966cdd7570e60de  hex-helper/.gitignore
3f79d2694532b753dd30524673493adb2c7a3431f5a965e12336cb6eac046c06  hex-helper/Cargo.lock
a1d31d1eda2e4eac2f432ac12904d1a7712bb81adfbe995d7eeefee3542cd58e  hex-helper/Cargo.toml
ded6e44970bd6e32267d1c7a1165fe810aea656e4452c93fa806463fd6023370  hex-helper/README.md
293b53ee544bea4c413134d142d093d224c581dd21c3fd8528f269726fbec50c  hex-helper/extension/brave.json
11c8d9232b04f4048b3187496f1341eecc4afd751edd17fcd7d5b29cd654bda7  hex-helper/extension/bridge.js
69f7c8dab6728ad57238c02a005cde65cd47f3b946d30f8bc3bad3365e720342  hex-helper/extension/firefox.json
75b1d53242d621b1f0178503db117868dd108f96d48e1df7e553b09301651a6a  hex-helper/extension/popup.html
1592dbc44c8375ba49bd105dc6421725d62e388937bcd792f8a6e76419c00c98  hex-helper/extension/popup.js
e9dc2c3e0970e44ada59bad7458ebb3d692db05d3e0af95a6c84ee145ff759ca  hex-helper/extension/video.js
39c469d97185b8c4963876efb6ee5d1776d80511bacb46c08461fdc3a7e8f6cb  hex-helper/install.sh
e7b3182f5374cda29e1b4e039425c22cecb7a3dbdea7dec67964797b1d5a747a  hex-helper/src/accounts.rs
868c2d959df76be0699899c4cfc0e26c5f29e5c0af2bd0ee2aec62c4d8027b24  hex-helper/src/audio.rs
84f787430ef23dfa9306044e25e029c4737d59a39e1643c8ae259449f4790b7a  hex-helper/src/browser.rs
53419ce6e698fda5d53d94007c706fa9c628328749933ddb366ea9c0e777849c  hex-helper/src/common.rs
e7692af20a179764a9383b9c13f21f62673e6c18e502f668ac22924d8f77c3f4  hex-helper/src/documents.rs
07c14000dbb519da8490cefa1a22c8328128e186f997aa7560a0a95114e83ed0  hex-helper/src/layout.rs
724149d0cb0103c5f7b6e21963ad945b978bdc2be897074339ddb634a588d9c5  hex-helper/src/main.rs
0a0d0e89ba818cd2c4553af888709e10955b26539a2e247530813e3e08be2128  hex-helper/src/mcp.rs
b1dc084bd2d00e6abad9702d533936bc778d24d247a055e365c8d396da0940f7  hex-helper/src/media.rs
5ef528ea4ee6a4c035425b4c1b696c1ddf33d4f499bd3e799321eda40c823ba5  hex-helper/src/memory.rs
9e645f5d785342760f96c21da1264f20b8dd12b8ea7fe2afe37799231571ab85  hex-helper/src/providers.rs
bf642ed5f15eef61560d8f6e3fcec9015b6a6568d0c24b2e134b261077d7f5e5  hex-helper/src/schema.sql
c0472668d624b189684ebbd9dcc304fbcbf1bf62a5c37e87786cbfa89e1219a8  hex-helper/src/server.rs
2e4ca246dd249254ddb88df71b4aa9e14276d4b86fdf3fc63abec50edb085759  hex-helper/src/store.rs
3b15186c142ab5c06043b404e1706653ec30ddae1493bfa777cb6eea855fa914  hex-helper/src/studio.rs
4fa0af0be0aa2129d2ff50c4cabbf449471ec04a8bfc5996c53300032ef10255  hex-helper/src/subtitles.rs
2f3470b02a9d6eb515bf8f704a1df66e5557bc01d09af76ab76b288b79209b6a  hex-helper/tests/browser_qa.py
46341dc496d8f48ebaead072475e675690906345fb378cf10b77bedcfd6d9f8c  hex-helper/tests/test_helper.py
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
 [[ ${#paths[@]} -eq 40 ]] || { echo 'Incomplete file manifest.' >&2; exit 1; }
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
