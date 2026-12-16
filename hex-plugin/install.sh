#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
# Only install the individually verified Rust sources in this manifest.
(
 set -euo pipefail
 umask 077
 revision=776eb8c5a68d3be108d494cd531d1bb581ac55c8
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
e8d739dfb728572693a8a663079772a3e99bb2cd614146ce58d3cccc30e12021  hex-helper/Cargo.lock
a87380d02b271bb36d3bf1152d199de437e5a8be0e06061f33abec6f1d7cee20  hex-helper/Cargo.toml
e17dc4e093e7c83a96234fb113b3c09024527e7101ebcdd27411cd4ce54c0190  hex-helper/INSTALL.md
7d869996974db42b4ad904afc8bd29c536c466d8f4935286c0371d047032f9f8  hex-helper/PORTABLE.md
0a98540daecb7c7401c31c3256c169e763149ce9e3d7b346af6567a89f4d67b3  hex-helper/README.md
b5d65a59060e68c4ff940e1eddfa6f94b2d68fdf58ed7f4dd57721c997e35e9d  hex-helper/WHISPER-LICENSE
1dcaabe1dd60607d7f66b0327a06ec75edca6d77265aac144c39b87b77f1d09f  hex-helper/build-portable.ps1
cddc4e2da049258c9d25c02b4eb462ad58f48e1ce77bfe33da4544b6b8c4ccab  hex-helper/build-portable.sh
ee6fd8d05eb3ccb270b286d97faea91c2401c00fa0c62b420ceb5765ee30c860  hex-helper/build-speech.sh
71915253b171d8bd3103816c39617d9c753dd654debd01a0e77d8ed019ddd15b  hex-helper/extension/appearance.css
dd902ddd21206b8d5dace10b307b87703a750f6cd188782ff8caca20a6be77b4  hex-helper/extension/appearance.js
8d05c2a2d498bf19d55fc2d69db806b539960db56f1e12ff72f6168809959a14  hex-helper/extension/brave.json
6f7ad6f2263619e03b5da6a1b3c084958450b5b0dba5a00d7985e114194b0f7b  hex-helper/extension/bridge.js
775d701e6c6f35ce92e0fa43cb0dc7cd67e82b8e2efb45ff7354a4560e3d0d4b  hex-helper/extension/firefox.json
3e05da1d9052ec811a3f972c6a465b1a020849770803922a9f49b2bd98ce9914  hex-helper/extension/popup.html
e1df87142e61460c73e5ed1e779c6853b854608ebf85681007ee4cf699a404f7  hex-helper/extension/popup.js
ab12296a5dc5f8c9e95bf9051c63440c56e548864ca883c717cb6cfae1c1abd6  hex-helper/extension/transport.js
012a6ff4feb9ba2fc7d44382c3004b50f12a9c064750156756a845b384c89e94  hex-helper/extension/video.js
be4f0333023413d55cfabbcebf6882755b5abc9f57f4aeff5a0f8426d6d8b575  hex-helper/gpu-build.sh
d1ff2c07f3715a927593e151ad7f7ffd49fda87e8f46b0265127b3936d70d093  hex-helper/install.sh
6273ed1862fa379814b5580c1cb14a0a9cd1feaf435b5579cb8d6a371d7f1362  hex-helper/src/accelerator.rs
8d0105394e1f67713f3695023f9d6e105226fed4c81bff131a1878cc98944164  hex-helper/src/accounts.rs
5fa2818bc213ad9c79db504ec671737847db0d26c6de90be88d83a84d49c95be  hex-helper/src/audio.rs
ca82fe5e0b7c030f38214efdd75b27cc9a8f96b4bad01953bd588db804f40da4  hex-helper/src/browser.rs
f20b56c3ff914cff419ed8296a5f192cbcd5c76a065ea908a661697aafcbb03b  hex-helper/src/browser_link.rs
77a3c6ce27406a118a09b790bfdd155ae03c389b2bc91f6741f30831631dfdde  hex-helper/src/common.rs
e7692af20a179764a9383b9c13f21f62673e6c18e502f668ac22924d8f77c3f4  hex-helper/src/documents.rs
fec63322066ad8d7518eb48b648c93c8dda0f6fccbd76018a68d68a066e78fd2  hex-helper/src/extract_pair.py
07c14000dbb519da8490cefa1a22c8328128e186f997aa7560a0a95114e83ed0  hex-helper/src/layout.rs
c827e4fbe207ee5c5dcc98e8882d3b45c6c85cb1e0b05ee271f60297a071a924  hex-helper/src/main.rs
8eaf72d5c53ccaaa04f1b8c934408331be92da93d343b918aa5f022426f1c393  hex-helper/src/market.rs
3f818f2e95fe64f42b63b4a2a98c9eb5ca517e22975d12633298f3f04015e66b  hex-helper/src/mcp.rs
8df27d042d6b9fa738502e857dc2ecd12d81a64e42891e989c7ef089ce8e41a1  hex-helper/src/media.rs
5ef528ea4ee6a4c035425b4c1b696c1ddf33d4f499bd3e799321eda40c823ba5  hex-helper/src/memory.rs
73bc6d2e1de7df7fdd3fd362ad0837a05b034248448cbd988a2390ab64090e33  hex-helper/src/monitor.rs
ad290aab39171922aceb08716a9ee9d61418ef92a6e2643daed89f7534a2ec99  hex-helper/src/portable.rs
eb33d047262b5fbcedc104e05aef24e031762717ecc4fb34e5831f1b154c5874  hex-helper/src/portable_audio.rs
924a6f2fb325cf7b122166dd70379f490a8126c1dda1bcd1432aa79395a1c7ab  hex-helper/src/prepare_translation.py
9e645f5d785342760f96c21da1264f20b8dd12b8ea7fe2afe37799231571ab85  hex-helper/src/providers.rs
1cb5f049c361bd831a12d28fc9c2526b11dbd16d68f14f7590d96526d445e9b6  hex-helper/src/registration.rs
bf642ed5f15eef61560d8f6e3fcec9015b6a6568d0c24b2e134b261077d7f5e5  hex-helper/src/schema.sql
76323704dcd031853417e0412c8fc3a082d28d32ffbd48b7414974975f462145  hex-helper/src/server.rs
1d171820ace49f1dd407a7cde9a0da54b6a573781ac97bb4d444640c135f4000  hex-helper/src/store.rs
3b15186c142ab5c06043b404e1706653ec30ddae1493bfa777cb6eea855fa914  hex-helper/src/studio.rs
b9f94cc06c293cac0d1a4169cc96543d67565324ffbbe25f94667528c7a2cb4a  hex-helper/src/subtitles.rs
057f571af6ae180a02df2193e1bd65a3125918aa88353947547625faaab31ff2  hex-helper/src/translate.py
702088692de83c672610fe1c11d74c2872811a72fbe536d5027391f32f32e3d2  hex-helper/tests/appearance_qa.py
89ab27b522f105e13019fe191566ec256198e3503b06deb6410f9b7c191abdfc  hex-helper/tests/audio_clock.test.cjs
d50f015daf0e91671afa9ace86f408594500761b45e357c244f93239dcd4fdcb  hex-helper/tests/browser_link.test.cjs
3806e442a972e75bdea0a1c58c88c507327932cf45f8ff48afc7556bf88e8223  hex-helper/tests/browser_qa.py
752f355a0509f086c0e187df8fce0fad3b46ab19a19a584bb3034e4ecf04c57d  hex-helper/tests/language_timing.test.cjs
8a4da2a3d603f9597805936efea7f22662e828cd28c73206cbaeebbae9ad682d  hex-helper/tests/monitor_qa.py
97cbc723ebf4c094dff8ad65d313c81fe57a6e5e9002eb80b9de07e03f2848ba  hex-helper/tests/playback_qa.py
74e834b8fd1663d729495248feb4c36a5900933becb82e3059d51ff8d7f5ae09  hex-helper/tests/stop_bridge.test.cjs
9a33d7b825fc8f3120193876b7d193d8317c1b2d202ac53059759ada186591ef  hex-helper/tests/test_caption_stop.py
48e229401b24dc6820b180adeb56ee2729bdf15c1d090d395f7c257e9c88d68b  hex-helper/tests/test_helper.py
040996c53c6a603ed006d9405b837a4570cc48b6f28584f84b2ae7e622312b74  hex-helper/tests/ui.test.cjs
59d75d119dd3d8dbf8b3529ac1d6eff3f9c02a9ec50cc6590496126c52b3f3da  hex-helper/toolchain.sh
7bd9b99642b1bdbab025d276c7638d324a473d26f6f5f89c8c18d287e39ab416  hex-helper/ui/app.js
47094bb450feb669b8d28423decd8c1dec163e794f88a5f2353c206b14850898  hex-helper/ui/create.css
e10babc4846e8f824cc17247b7c920fb0b1f18a1f003cb61b3079232d12f9aff  hex-helper/ui/create.js
7bb5eff5c5c2706fbb92d3ecd5ebcb501401a081cbbca53045d5cd4b99ca92c5  hex-helper/ui/icon.svg
631893fa0e30e582dd546cc25893ee78bd968f2e81ccfc79e4f4ecc3ae674bae  hex-helper/ui/index.html
a446538050ea56ffb9d03446f3252c9e4efd9fc658407c8359f58840ef34f198  hex-helper/ui/lesson.html
c2e6d9ac44c4e93549d28265fcf2be2c85d29fcc4a7aaedae93a15100e9bda3a  hex-helper/ui/market.js
b752a67780495826d6663f86e3e3da68e8960ceb2e3e6a6405dc051e0ffadaea  hex-helper/ui/studio.js
7586ac82241410f88e5403282dbfb574bdebff01cbfaa15ee378a04b404cb9aa  hex-helper/ui/style.css
8d5f70294377afc9a7d0a2ae6a4d5ea7ce5ae7854e36e157962aa458b2180b9d  hex-helper/whisper-framework.c
SUMS
 paths=()
 while read -r hash file; do
   [[ $hash =~ ^[0-9a-f]{64}$ && $file =~ ^(LICENSE|hex-helper/[A-Za-z0-9./_-]+)$ && $file != *..* ]] || { echo "Invalid file manifest." >&2; exit 1; }
   paths+=("$file")
 done < checksums
 [[ ${#paths[@]} -eq 70 ]] || { echo 'Incomplete file manifest.' >&2; exit 1; }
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
       echo "Checking installed models and adding missing local Whisper components."
       export HEX_HELPER_BUILD_SPEECH=1
     else
       echo "No CMake or C++ compiler. Use your existing Hex or Media Center model, player subtitles, or the prebuilt Linux package for bundled speech."
     fi
   fi
 fi
 echo "Installing Hex Helper 0.9.1 in the current user account."
 bash hex-helper/install.sh
)
