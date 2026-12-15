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
id=io.github.tihulu.hex_helper
brave=bccidkieaiejhikfjhdgonejgnbldjbp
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
[[ "$("$exe" --version)" == "0.5.0" ]] || { echo 'Expected Hex Helper Rust 0.5.0'; exit 1; }
version=$(mktemp -d "$base/versions/rust-XXXXXXXX")
install -m 755 "$exe" "$version/hex-helper"
cp README.md ui/icon.svg "$version/"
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
ln -s "$version" "$stage/current"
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
 for f in extension/{bridge.js,popup.html,popup.js,video.js} ui/icon.svg; do install -m 600 "$f" "$dest/"; done
 install -m 600 "extension/$family.json" "$dest/manifest.json"
done
if [[ -z "${HEX_HELPER_NO_HOSTS:-}" ]]; then
 path=$(printf %s "$base/native-host" | sed 's/[\\"]/\\&/g')
 for dir in "$HOME/.mozilla/native-messaging-hosts" "$config/BraveSoftware/Brave-Browser/NativeMessagingHosts" "$config/chromium/NativeMessagingHosts"; do
  mkdir -p "$dir"
  out="$dir/$id.json"
  if [[ -L "$out" ]] || { [[ -f "$out" ]] && ! grep -Fq 'Jarvis Hex Helper captions' "$out"; }; then echo "Keeping existing host at $out"; continue; fi
  if [[ "$dir" == */native-messaging-hosts ]]; then
   allowed='"allowed_extensions":["hex-helper@tihulu.local"]'
  else
   allowed="\"allowed_origins\":[\"chrome-extension://$brave/\"]"
  fi
  tmp=$(mktemp "$dir/.hex-XXXXXXXX")
  printf '{"name":"%s","description":"Jarvis Hex Helper captions","path":"%s","type":"stdio",%s}\n' "$id" "$path" "$allowed" > "$tmp"
  mv -fT "$tmp" "$out"
 done
fi
command -v update-desktop-database >/dev/null && update-desktop-database "$data/applications" >/dev/null 2>&1 || :
echo "Installed Hex Helper Rust 0.5.0 • $bin"
echo "Optional browser add-ons are ready in $browser"
if ! command -v parec >/dev/null && ! command -v pw-record >/dev/null; then echo 'Audio capture needs pulseaudio-utils or pipewire-bin.'; fi
if active=$("$bin" status 2>/dev/null) && [[ $active != *'"version":"0.5.0"'* ]]; then
 echo "An older Hex Helper is still running. Save, quit the engine, then reopen Hex Helper."
 exit 0
fi
if [[ -z "${HEX_HELPER_NO_LAUNCH:-}" && -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]]; then "$bin" gui; fi
