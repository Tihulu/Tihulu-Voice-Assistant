#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
# Only install the individually verified Rust sources in this manifest.
(
 set -euo pipefail
 umask 077
 revision=d715f14d35560f522c959699d401b69a81774b1c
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
b1576cb91a3ddc1c574ef2639e80b35131e91d32568db7a7d6d204e7ad6d1bc9  hex-helper/Cargo.lock
9591afa0c5e448edf4e90f973a51f5608c0187541c3b0998ad919b2a5588124d  hex-helper/Cargo.toml
cce0210e66fa99c8e7bfc27c463279bda8c5edf537b9bbc505468df9266a124d  hex-helper/INSTALL.md
35c3c41307646ef2ea39409769479f63a5815f4a9ae1cc8d72084b68483babd6  hex-helper/PORTABLE.md
0ab56f48f71499cd150275c5daf30e00412acb7d15518dbd1ae86d903970b999  hex-helper/README.md
b5d65a59060e68c4ff940e1eddfa6f94b2d68fdf58ed7f4dd57721c997e35e9d  hex-helper/WHISPER-LICENSE
1dcaabe1dd60607d7f66b0327a06ec75edca6d77265aac144c39b87b77f1d09f  hex-helper/build-portable.ps1
cddc4e2da049258c9d25c02b4eb462ad58f48e1ce77bfe33da4544b6b8c4ccab  hex-helper/build-portable.sh
ee0529aebc622b5c1034d39a72ea66584ac740cee2dce82c2c703cb7cfc2686f  hex-helper/build-speech.sh
71915253b171d8bd3103816c39617d9c753dd654debd01a0e77d8ed019ddd15b  hex-helper/extension/appearance.css
dd902ddd21206b8d5dace10b307b87703a750f6cd188782ff8caca20a6be77b4  hex-helper/extension/appearance.js
8fa9d30c86802a650a4d4a6194fb21094401eb825ac3afa8706259e18eb2aba9  hex-helper/extension/brave.json
6f7ad6f2263619e03b5da6a1b3c084958450b5b0dba5a00d7985e114194b0f7b  hex-helper/extension/bridge.js
adc70a7cad9e766ac23cdea771ea5e59e03b25df41a5b1b0309b5e4300ea7b9e  hex-helper/extension/firefox.json
8c6a7dbbe9ecc675956a971cc436a9ebffb3bd47137cb7b52030333aa2d282d1  hex-helper/extension/popup.html
66c1fcf916f087eb92a3a65c9996adbc4d4d03ab30904a5b37b69108052e0c1d  hex-helper/extension/popup.js
ab12296a5dc5f8c9e95bf9051c63440c56e548864ca883c717cb6cfae1c1abd6  hex-helper/extension/transport.js
18f501114f02fe4aa640c361894f29654f894882d17ed0827b93918bee4630af  hex-helper/extension/video.js
08b2ce6375068edea1a31f29e0c3d7f8369c68feed6052cc69446611ab40aa94  hex-helper/install.sh
b53d3092a01678d576a37acdbfe07c5530c2929048dda535c37c9b4493506dd3  hex-helper/src/accelerator.rs
8d0105394e1f67713f3695023f9d6e105226fed4c81bff131a1878cc98944164  hex-helper/src/accounts.rs
5fa2818bc213ad9c79db504ec671737847db0d26c6de90be88d83a84d49c95be  hex-helper/src/audio.rs
ca82fe5e0b7c030f38214efdd75b27cc9a8f96b4bad01953bd588db804f40da4  hex-helper/src/browser.rs
f20b56c3ff914cff419ed8296a5f192cbcd5c76a065ea908a661697aafcbb03b  hex-helper/src/browser_link.rs
77a3c6ce27406a118a09b790bfdd155ae03c389b2bc91f6741f30831631dfdde  hex-helper/src/common.rs
e7692af20a179764a9383b9c13f21f62673e6c18e502f668ac22924d8f77c3f4  hex-helper/src/documents.rs
07c14000dbb519da8490cefa1a22c8328128e186f997aa7560a0a95114e83ed0  hex-helper/src/layout.rs
6fd14e8b8a248414e27507b6ca23fd8e68c2323c9fb37a7f87c3b7a04a304c42  hex-helper/src/main.rs
3f818f2e95fe64f42b63b4a2a98c9eb5ca517e22975d12633298f3f04015e66b  hex-helper/src/mcp.rs
73e03aaf7382eed907c47090a52bd526d3465329029ced50eaba337aee219d9f  hex-helper/src/media.rs
5ef528ea4ee6a4c035425b4c1b696c1ddf33d4f499bd3e799321eda40c823ba5  hex-helper/src/memory.rs
73bc6d2e1de7df7fdd3fd362ad0837a05b034248448cbd988a2390ab64090e33  hex-helper/src/monitor.rs
ad290aab39171922aceb08716a9ee9d61418ef92a6e2643daed89f7534a2ec99  hex-helper/src/portable.rs
eb33d047262b5fbcedc104e05aef24e031762717ecc4fb34e5831f1b154c5874  hex-helper/src/portable_audio.rs
9e645f5d785342760f96c21da1264f20b8dd12b8ea7fe2afe37799231571ab85  hex-helper/src/providers.rs
1cb5f049c361bd831a12d28fc9c2526b11dbd16d68f14f7590d96526d445e9b6  hex-helper/src/registration.rs
bf642ed5f15eef61560d8f6e3fcec9015b6a6568d0c24b2e134b261077d7f5e5  hex-helper/src/schema.sql
18842fa4a097baae2fd54c110e14f3fe917fe6073733f6655c7ff236516ddd00  hex-helper/src/server.rs
f1af6fdecd1825f8a053f03081881fcb2d2c5efce9adce5b48dddb3aa61b00cd  hex-helper/src/store.rs
3b15186c142ab5c06043b404e1706653ec30ddae1493bfa777cb6eea855fa914  hex-helper/src/studio.rs
0d6162baeedac89c56c95dc12e39a2045c052712a23909de8a23920b39444e17  hex-helper/src/subtitles.rs
56b3358537c41f18fd0ebc7a26563e67693e9b58ce241422254f1e2b1abd8b63  hex-helper/tests/appearance_qa.py
d50f015daf0e91671afa9ace86f408594500761b45e357c244f93239dcd4fdcb  hex-helper/tests/browser_link.test.cjs
9c657645df890effd88ce5b16c2ae9d9854a5eaf602357e16fe178efd2964aed  hex-helper/tests/browser_qa.py
8a4da2a3d603f9597805936efea7f22662e828cd28c73206cbaeebbae9ad682d  hex-helper/tests/monitor_qa.py
480577b99230728d0b49bca9fa21f6e69fbd94ab5b3632a163f0c07d349b350f  hex-helper/tests/playback_qa.py
74e834b8fd1663d729495248feb4c36a5900933becb82e3059d51ff8d7f5ae09  hex-helper/tests/stop_bridge.test.cjs
9a33d7b825fc8f3120193876b7d193d8317c1b2d202ac53059759ada186591ef  hex-helper/tests/test_caption_stop.py
9eeb50f43eb2ce2e83f33e4603d10af35227168697453c24cc165850dfd0022d  hex-helper/tests/test_helper.py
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
 [[ ${#paths[@]} -eq 62 ]] || { echo 'Incomplete file manifest.' >&2; exit 1; }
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
 echo "Installing Hex Helper 0.8.1 in the current user account."
 bash hex-helper/install.sh
)
