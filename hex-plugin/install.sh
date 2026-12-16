#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
# Only install the individually verified Rust sources in this manifest.
(
 set -euo pipefail
 umask 077
 revision=2e72704a75f8eb1b4c4ba7458041e8d8ba4147d9
 repo=Tihulu/Tihulu-Voice-Assistant
 # A source archive carries the exact manifest. Prefer that local copy.
 local_root=
 if [[ -n ${BASH_SOURCE[0]:-} && -f ${BASH_SOURCE[0]:-} ]]; then
   here=$(cd "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
   if [[ -f "$here/hex-helper/Cargo.toml" && -f "$here/LICENSE" ]]; then local_root=$here; fi
 fi
 tmp=$(mktemp -d)
 trap 'rm -rf -- "$tmp"' EXIT
 cd "$tmp"
 cat > checksums <<'SUMS'
0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0  LICENSE
b2fa9b06e81791da597c3a6ceed2e2d1ddf471342b3656cb5966cdd7570e60de  hex-helper/.gitignore
09b23b9b53c69f3b9762cd42509944a770aa1c4d73cf16490251922e38c0c09a  hex-helper/Cargo.lock
29298063bdec74f2b9410710fbf39d68169d42896d3d876db79faa07223f2453  hex-helper/Cargo.toml
8839f412e4af2186a9e35c0b5990b87b03940eb61a5a3d026850be16b43f6671  hex-helper/INSTALL.md
0b6fada3f8c4f46a7cc0f26f988a15f7b5ff55e40a8e3bdb6589ccb920259ea7  hex-helper/PORTABLE.md
24059f46efd9d5b23fd28e81c8b6a424cd6013a4fd6e90aab474ad2d108e6aaf  hex-helper/README.md
b5d65a59060e68c4ff940e1eddfa6f94b2d68fdf58ed7f4dd57721c997e35e9d  hex-helper/WHISPER-LICENSE
1dcaabe1dd60607d7f66b0327a06ec75edca6d77265aac144c39b87b77f1d09f  hex-helper/build-portable.ps1
cddc4e2da049258c9d25c02b4eb462ad58f48e1ce77bfe33da4544b6b8c4ccab  hex-helper/build-portable.sh
ee0529aebc622b5c1034d39a72ea66584ac740cee2dce82c2c703cb7cfc2686f  hex-helper/build-speech.sh
71915253b171d8bd3103816c39617d9c753dd654debd01a0e77d8ed019ddd15b  hex-helper/extension/appearance.css
dd902ddd21206b8d5dace10b307b87703a750f6cd188782ff8caca20a6be77b4  hex-helper/extension/appearance.js
7e1949924a977c983c8a9e5a158374c9d18bc62497d31bcea45cf4148b42cdb0  hex-helper/extension/brave.json
64551c7349fa1928f35737101a0b44c895f82a8c953436883ecfee433ee22018  hex-helper/extension/bridge.js
44898718754858f2b29e3c2683ac790faec1008b578604ceab147aac4c46cd8c  hex-helper/extension/firefox.json
8c6a7dbbe9ecc675956a971cc436a9ebffb3bd47137cb7b52030333aa2d282d1  hex-helper/extension/popup.html
da976cdc6385df91e6384c334ae00a310815c3c149b0334541df619309668eba  hex-helper/extension/popup.js
b7f0aeef7f19a7e9895c9c5a02622f1293fcaa5133b6b97639f26e988657d0d9  hex-helper/extension/transport.js
6dd398279eafa1b561aefe833ff2d47394cd25b64bffb2dce68d9adeb14bda64  hex-helper/extension/video.js
de5c869a276dd0e8ed2cca5063e89bba0a420c0944a07851fd45cdf01025b729  hex-helper/install.sh
b53d3092a01678d576a37acdbfe07c5530c2929048dda535c37c9b4493506dd3  hex-helper/src/accelerator.rs
8d0105394e1f67713f3695023f9d6e105226fed4c81bff131a1878cc98944164  hex-helper/src/accounts.rs
5fa2818bc213ad9c79db504ec671737847db0d26c6de90be88d83a84d49c95be  hex-helper/src/audio.rs
36208ebd79449a1516409d7c9a41057d0fb96f73f07e93bfed0ee85e2d74c185  hex-helper/src/browser.rs
8aa0cb378f4791be9b20f7a2ef1dc11ae978e5f4646e9c349f0171f685fe3c67  hex-helper/src/browser_link.rs
454d394a5f7bc303d357df8650f3bb76a9009aafcac9bf601bcf6853a85d7d0f  hex-helper/src/common.rs
e7692af20a179764a9383b9c13f21f62673e6c18e502f668ac22924d8f77c3f4  hex-helper/src/documents.rs
07c14000dbb519da8490cefa1a22c8328128e186f997aa7560a0a95114e83ed0  hex-helper/src/layout.rs
0ea9b63fc27e9c810cce475368c8d0c688d8b3c1cf54dd292f9ac5392c192694  hex-helper/src/main.rs
3f818f2e95fe64f42b63b4a2a98c9eb5ca517e22975d12633298f3f04015e66b  hex-helper/src/mcp.rs
2c2388be9f743d9c0d0abf2d3f86a527d06fc2808822cba1e0ebfd4c548009fb  hex-helper/src/media.rs
5ef528ea4ee6a4c035425b4c1b696c1ddf33d4f499bd3e799321eda40c823ba5  hex-helper/src/memory.rs
6c3c5c86ee79d3c7c035a7d624994a868ff9e2e7b3ddc0194cdf66a5ccedafd9  hex-helper/src/monitor.rs
ad290aab39171922aceb08716a9ee9d61418ef92a6e2643daed89f7534a2ec99  hex-helper/src/portable.rs
eb33d047262b5fbcedc104e05aef24e031762717ecc4fb34e5831f1b154c5874  hex-helper/src/portable_audio.rs
9e645f5d785342760f96c21da1264f20b8dd12b8ea7fe2afe37799231571ab85  hex-helper/src/providers.rs
1cb5f049c361bd831a12d28fc9c2526b11dbd16d68f14f7590d96526d445e9b6  hex-helper/src/registration.rs
bf642ed5f15eef61560d8f6e3fcec9015b6a6568d0c24b2e134b261077d7f5e5  hex-helper/src/schema.sql
89d12fa0eb05fc0a9332b07de3a31c420ba57a80e62185f9aa0aa18fa709d6cd  hex-helper/src/server.rs
f1af6fdecd1825f8a053f03081881fcb2d2c5efce9adce5b48dddb3aa61b00cd  hex-helper/src/store.rs
3b15186c142ab5c06043b404e1706653ec30ddae1493bfa777cb6eea855fa914  hex-helper/src/studio.rs
96d69b5c62ffc91c16a5a885f5d268631f27b7d6f1c8727d6bf344e86600083a  hex-helper/src/subtitles.rs
20a2bd20424ea2b04b4e8a36e7f9e80cfe2feece58572b8ff840d8fd085cc994  hex-helper/tests/appearance_qa.py
7f3e179eaa4b6d9442a4e9b9d5084a7228b0bd99b5c035d69a8ceeed83974c0e  hex-helper/tests/browser_link.test.cjs
2c7bd40f81496507e896e0d846359b4a75391d33cc920c063cebad62e6edbfbf  hex-helper/tests/browser_qa.py
8a4da2a3d603f9597805936efea7f22662e828cd28c73206cbaeebbae9ad682d  hex-helper/tests/monitor_qa.py
28b6f19d346e3b7cb5d3a69c02eab87efc48ad4258af33370125b159f70e19a7  hex-helper/tests/playback_qa.py
587ca0a24c96a66a4a71baaae4e9b05da24f72f4762455e1f560aa29c0daf04f  hex-helper/tests/test_helper.py
eb78a18e3f27adb7f9e52011181b4224dc4a31c334419dd561a3a22ca924a953  hex-helper/tests/ui.test.cjs
59d75d119dd3d8dbf8b3529ac1d6eff3f9c02a9ec50cc6590496126c52b3f3da  hex-helper/toolchain.sh
92061e041d8d0e3bb6fdce1646b6ab80a2a62679ca4f68e4492df7493c9f5fb8  hex-helper/ui/app.js
47094bb450feb669b8d28423decd8c1dec163e794f88a5f2353c206b14850898  hex-helper/ui/create.css
e10babc4846e8f824cc17247b7c920fb0b1f18a1f003cb61b3079232d12f9aff  hex-helper/ui/create.js
7bb5eff5c5c2706fbb92d3ecd5ebcb501401a081cbbca53045d5cd4b99ca92c5  hex-helper/ui/icon.svg
9f8cfd0dc220073ae2207374e2e222a7594eb70330d6d4d0555d5656008b8a4a  hex-helper/ui/index.html
a446538050ea56ffb9d03446f3252c9e4efd9fc658407c8359f58840ef34f198  hex-helper/ui/lesson.html
b752a67780495826d6663f86e3e3da68e8960ceb2e3e6a6405dc051e0ffadaea  hex-helper/ui/studio.js
e49614eaa2ba7e55fcef6ee8fd354ec9afccb07bbe3f55e204000a5ac01ddc2b  hex-helper/ui/style.css
8d5f70294377afc9a7d0a2ae6a4d5ea7ce5ae7854e36e157962aa458b2180b9d  hex-helper/whisper-framework.c
SUMS
 paths=()
 while read -r hash file; do
   [[ $hash =~ ^[0-9a-f]{64}$ && $file =~ ^(LICENSE|hex-helper/[A-Za-z0-9./_-]+)$ && $file != *..* ]] || { echo "Invalid file manifest." >&2; exit 1; }
   paths+=("$file")
 done < checksums
 [[ ${#paths[@]} -eq 60 ]] || { echo 'Incomplete file manifest.' >&2; exit 1; }
 fetch=(curl --proto '=https' --proto-redir '=https' -fsSL --retry 2)
 if [[ -n "$local_root" ]]; then
   for path in "${paths[@]}"; do
     [[ -f "$local_root/$path" && ! -L "$local_root/$path" ]] || { echo "Missing file $path" >&2; exit 1; }
     mkdir -p "$(dirname "$path")"
     cp -- "$local_root/$path" "$path"
   done
 elif "${fetch[@]}" --max-time 150 "https://codeload.github.com/$repo/tar.gz/$revision" -o repo.tar.gz; then
   prefix=$(tar -tzf repo.tar.gz | sed -n '1{s#/.*##;p;}')
   [[ $prefix =~ ^[A-Za-z0-9._-]+$ && $prefix != . && $prefix != .. ]] || exit 1
   entries=()
   for path in "${paths[@]}"; do entries+=("$prefix/hex-plugin/$path"); done
   tar -xzf repo.tar.gz --no-same-owner --no-same-permissions --strip-components=2 -- "${entries[@]}"
 else
   echo 'Retrying the pinned source files individually…'
   for path in "${paths[@]}"; do
     mkdir -p "$(dirname "$path")"
     "${fetch[@]}" --max-time 40 "https://raw.githubusercontent.com/$repo/$revision/hex-plugin/$path" -o "$path"
   done
 fi
 for path in "${paths[@]}"; do
   [[ -f $path && ! -L $path ]] || { echo "Missing file $path" >&2; exit 1; }
 done
 sha256sum --check --strict --quiet checksums
 if [[ -z "$local_root" ]]; then
   # Only this explicit online installer can opt into a first-time speech build.
   current="${XDG_DATA_HOME:-$HOME/.local/share}/jarvis/hex-helper/current"
   if [[ -z ${HEX_HELPER_BUILD_SPEECH+x} && ! -x "$current/runtimes/whisper-cli-cpu" ]]; then
     if command -v cmake >/dev/null && command -v c++ >/dev/null; then
       echo "Building a local Whisper runtime and downloading the verified multilingual starter model."
       export HEX_HELPER_BUILD_SPEECH=1
     else
       echo "No CMake or C++ compiler. Use your existing Hex or Media Center model, player subtitles, or the prebuilt Linux package for bundled speech."
     fi
   fi
 fi
 echo "Installing Hex Helper 0.8.0 in the current user account."
 bash hex-helper/install.sh
)
