#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
set -euo pipefail
umask 077
cd "$(dirname -- "${BASH_SOURCE[0]}")"
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
data="${XDG_DATA_HOME:-$HOME/.local/share}"
config="${XDG_CONFIG_HOME:-$HOME/.config}"
base="$data/jarvis/hex-helper"
bin="$HOME/.local/bin/hex-helper"
desktop="$data/applications/io.github.Tihulu.HexHelper.desktop"
browser="$base/browser"
for p in "$HOME" "$data" "$config"; do
  [[ $p == /* && $p != *$'\n'* && $p != *$'\r'* && $p != *$'\t'* ]] || { echo "Use absolute home and XDG paths"; exit 1; }
done
if [[ -L $base || -e $base/current && ! -L $base/current || -L $base/current && ! -f $base/current/.hex-helper || -L $browser || -e $browser && ! -f $browser/.hex-helper ]]; then
 echo "An unrelated folder is in use at $base"; exit 1
fi
for target in "$bin" "$desktop" "$base/native-host"; do
 if [[ -L $target || -e $target && ! -f $target ]] || { [[ -f $target ]] && ! grep -Fxq '# Managed by Jarvis Hex Helper' "$target"; }; then
   echo "An unrelated launcher exists at $target"; exit 1
 fi
done
mkdir -p "$base/versions" "$(dirname "$bin")" "$(dirname "$desktop")"
chmod 700 "$base"
stage=$(mktemp -d "$base/stage-XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
exe="${HEX_HELPER_BINARY:-}"
if [[ -z "$exe" ]]; then
 if [[ -f ./prebuilt/hex-helper && -f ./prebuilt/checksums ]]; then
   sha256sum --strict --check --quiet prebuilt/checksums
   exe=./prebuilt/hex-helper
 else
   command -v cc >/dev/null || { echo 'For source builds install build-essential, or use the prebuilt archive.'; exit 1; }
   if ! command -v cargo >/dev/null || ! rustc -V 2>/dev/null | awk 'NR==1 {split($2,a,"."); ok=(a[1]>1 || a[2]>=88)} END {exit !ok}'; then
     echo "Building with the verified temporary Rust toolchain."
     bash ./toolchain.sh "$stage/toolchain"
     export PATH="$stage/toolchain/bin:$PATH"
   fi
   target="${CARGO_TARGET_DIR:-$PWD/target}"
   cargo build --locked --release --target-dir "$target"
   exe="$target/release/hex-helper"
 fi
fi
[[ "$("$exe" --version)" == "0.9.2" ]] || { echo 'Expected Hex Helper Rust 0.9.2'; exit 1; }
version="$stage/release"
mkdir "$version"
install -m 755 "$exe" "$version/hex-helper"
# Inspect file metadata with the new binary. No engine, audio device, model load
# or network access is needed for discovery.
# The archive executable lives beside its own fallback model. Probe from
# the empty staging area so that file is never mistaken for a prior install.
inventory=$("$version/hex-helper" speech-inventory)
reuse=0
if [[ $inventory == *'"kind":"ggml"'* ]]; then
 reuse=1
 echo "Reusing installed Whisper models."
fi
mkdir -p "$version/runtimes" "$version/models"
if [[ -f "$base/current/.hex-helper" ]]; then
 # Preserve locally bundled models and backends across a switch of versions.
 # Keep one disk copy where possible. Do not write through an old hard link.
 for item in runtimes models speech; do
  if [[ -d "$base/current/$item" && ! -L "$base/current/$item" ]]; then
   mkdir -p "$version/$item"
   if [[ $item == models ]]; then
    cp -al -- "$base/current/$item/." "$version/$item/" 2>/dev/null || cp -an -- "$base/current/$item/." "$version/$item/"
   else
    cp -a -- "$base/current/$item/." "$version/$item/"
   fi
  fi
 done
fi
if [[ "$exe" == ./prebuilt/hex-helper && -d ./prebuilt/runtimes ]]; then
 for item in ./prebuilt/runtimes/whisper-cli-{cpu,vulkan,cuda,hip}; do
  if [[ -f "$item" ]]; then
   rm -f -- "$version/runtimes/${item##*/}"
   install -m 755 "$item" "$version/runtimes/"
  fi
 done
 if [[ -f ./prebuilt/runtimes/.avx2-vulkan && ! -e "$version/runtimes/.avx2-vulkan" ]]; then touch "$version/runtimes/.avx2-vulkan"; fi
 if [[ $reuse == 0 && -f ./prebuilt/models/ggml-tiny-q5_1.bin ]]; then
  install -m 644 ./prebuilt/models/ggml-tiny-q5_1.bin "$version/models/"
 fi
 if [[ -d ../THIRD_PARTY/speech ]]; then cp -R --remove-destination ../THIRD_PARTY/speech "$version/"; fi
elif [[ "${HEX_HELPER_BUILD_SPEECH:-0}" == 1 ]]; then
 if [[ $inventory == *'"whisperCPU":true'* || -x "$version/runtimes/whisper-cli-cpu" ]]; then
  echo "Using the installed speech runtime."
  if [[ $reuse == 0 ]]; then HEX_HELPER_ONLY_MODEL=1 bash build-speech.sh "$version"; fi
 else
  if [[ ${HEX_HELPER_BUILD_GPU:-0} == 1 ]] && ! command -v cmake >/dev/null; then
   mkdir -p "$stage/tools"
   bash gpu-build.sh "$stage/tools" "$version" cmake-only
   export PATH="$stage/tools/cmake/bin:$PATH"
  fi
  HEX_HELPER_SKIP_MODEL=$reuse bash build-speech.sh "$version"
 fi
fi
# This option is explicit. Never download GPU build dependencies from a
# caption request. Reuse an existing working engine, even on a CPU upgrade.
if [[ ${HEX_HELPER_BUILD_GPU:-0} == 1 ]]; then
 echo "Testing the local Whisper TR → EN caption path with a synthetic signal."
 if ! "$version/hex-helper" gpu-check --english; then
  mkdir -p "$stage/gpu"
  if bash gpu-build.sh "$stage/gpu" "$version"; then
   if ! "$version/hex-helper" gpu-check --english; then
    # Successful compilation does not guarantee that the driver and model work.
    if [[ -f "$stage/gpu/cuda/bin/whisper-cli" && ! -e "$stage/gpu/vulkan" ]]; then
     echo "CUDA did not pass the caption test. Trying a separate Vulkan build."
     mkdir -p "$stage/gpu-vulkan"
     bash gpu-build.sh "$stage/gpu-vulkan" "$version" vulkan || echo "Vulkan build failed." >&2
    fi
   fi
  else
   echo "GPU build unavailable. Keeping existing runtimes and models." >&2
  fi
 fi
fi
cp README.md PORTABLE.md ui/icon.svg "$version/"
if [[ -f ../LICENSE ]]; then cp ../LICENSE "$version/"; fi
touch "$version/.hex-helper"
"$exe" opencode > "$version/opencode-v2.json"
"$exe" opencode --v1 > "$version/opencode-v1.json"
for what in launcher native-host; do
 {
  echo '#!/usr/bin/env bash'
  echo '# Managed by Jarvis Hex Helper'
  echo 'export PATH="$HOME/.local/bin:$PATH"'
  if [[ "$what" == native-host ]]; then
   printf 'exec %q native\n' "$base/current/hex-helper"
  else
   printf 'exec %q "$@"\n' "$base/current/hex-helper"
  fi
 } > "$stage/$what"
done
quoted=$(printf %s "$bin" | sed 's/[\\"$`]/\\&/g;s/\\/\\\\/g;s/%/%%/g')
cat > "$stage/desktop" <<END
[Desktop Entry]
# Managed by Jarvis Hex Helper
Type=Application
Name=Hex Helper
GenericName=Live Transcription
GenericName[tr]=Canlı Altyazı ve Ses Notları
Comment=Turn speech into live captions, presentations and reports
Comment[tr]=Konuşmayı canlı altyazıya, sunuma ve rapora dönüştür
Exec="$quoted" gui
Icon=$base/current/icon.svg
Terminal=false
StartupWMClass=HexHelper
Categories=AudioVideo;Audio;
Keywords=Jarvis;dictation;transcription;voice;MCP;OpenCode;
END
for family in firefox brave; do
 [[ ! -L "$browser/$family" ]] || { echo "Refusing to replace a linked add-on folder."; exit 1; }
done
if [[ -f "$base/current/.hex-helper" ]]; then
 "$exe" prepare-upgrade
fi
release=$(mktemp -d "$base/versions/rust-XXXXXXXX")
mv -T "$version" "$release"
ln -s "$release" "$stage/current"
mv -Tf "$stage/current" "$base/current"
install -m 755 "$stage/launcher" "$bin"
install -m 755 "$stage/native-host" "$base/native-host"
install -m 644 "$stage/desktop" "$desktop"
mkdir -p "$browser"
touch "$browser/.hex-helper"
for family in firefox brave; do
 dest="$browser/$family"
 [[ ! -L "$dest" ]] || exit 1
 mkdir -p "$dest"
 for f in extension/{appearance.js,appearance.css,bridge.js,transport.js,popup.html,popup.js,video.js} ui/icon.svg; do install -m 600 "$f" "$dest/"; done
 install -m 600 "extension/$family.json" "$dest/manifest.json"
done
if [[ -z "${HEX_HELPER_NO_HOSTS:-}" ]]; then
 touch "$browser/.desktop-link"
 "$bin" browser-repair --no-start
fi
command -v update-desktop-database >/dev/null && update-desktop-database "$data/applications" >/dev/null 2>&1 || :
echo "Installed Hex Helper Rust 0.9.2 • $bin"
echo "Optional browser add-ons are ready in $browser"
if ! command -v parec >/dev/null && ! command -v pw-record >/dev/null; then echo 'Audio capture needs pulseaudio-utils or pipewire-bin.'; fi
if active=$("$bin" status 2>/dev/null) && [[ $active != *'"version":"0.9.2"'* ]]; then
 echo "An older Hex Helper is still running. Save, quit the engine, then reopen Hex Helper."
 exit 0
fi
if [[ ${HEX_HELPER_BUILD_GPU:-0} == 1 ]]; then
 echo "Final GPU check using the installed caption engine"
 "$bin" gpu-check --english || echo "GPU not confirmed. Automatic mode can use CPU. Check AI Market > GPU & runtime." >&2
fi
echo "Brave: reload Hex Helper at brave://extensions and refresh the video tab."
if [[ -z "${HEX_HELPER_NO_LAUNCH:-}" ]]; then
 if [[ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]]; then
  "$bin" gui
 elif [[ -z "${HEX_HELPER_NO_HOSTS:-}" ]]; then
  "$bin" browser-repair >/dev/null
 fi
fi
