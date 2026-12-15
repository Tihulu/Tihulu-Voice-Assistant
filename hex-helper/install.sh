#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
# The download entry point is in bootstrap.sh. This script also works offline.
set -euo pipefail
umask 077
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
cd "$here"
test -f helper/audio.py && test -f ui/index.html || { echo "Use the full hex-helper source directory." >&2; exit 1; }
python=/usr/bin/python3
[[ -x $python ]] || python=$(command -v python3)
"$python" -Es -c 'import sqlite3,sys; assert sys.version_info >= (3,10), "Python 3.10+ required"'
data="${XDG_DATA_HOME:-$HOME/.local/share}"
base="$data/jarvis/hex-helper"
bin="$HOME/.local/bin/hex-helper"
desktop="$data/applications/io.github.Tihulu.HexHelper.desktop"
if [[ -L $base || -L $base/current && ! -f $base/current/.hex-helper || -e $base/current && ! -L $base/current ]]; then
  echo "Refusing to overwrite an unrelated directory: $base" >&2
  exit 1
fi
for target in "$bin" "$desktop"; do
  if [[ -L $target || -e $target && ! -f $target ]] || { [[ -f $target ]] && ! grep -Fxq '# Managed by Jarvis Hex Helper' "$target"; }; then
    echo "An unrelated launcher exists at $target" >&2
    exit 1
  fi
done
mkdir -p "$base/versions" "$(dirname "$bin")" "$(dirname "$desktop")"
chmod 700 "$base"
version=$(mktemp -d "$base/versions/build-XXXXXXXX")
stage=$(mktemp -d "$base/stage-XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
mkdir "$version/helper" "$version/ui"
cp main.py README.md "$version/"
cp helper/*.py "$version/helper/"
cp ui/{app.js,studio.js,create.js,index.html,style.css,create.css,icon.svg} "$version/ui/"
if [[ -f ../LICENSE ]]; then cp ../LICENSE "$version/"; fi
touch "$version/.hex-helper"
"$python" -EsB "$version/main.py" --version
"$python" -EsB "$version/main.py" opencode > "$version/opencode-v2.json"
"$python" -EsB "$version/main.py" opencode --v1 > "$version/opencode-v1.json"
{
  echo '#!/usr/bin/env bash'
  echo '# Managed by Jarvis Hex Helper'
  echo 'export PATH="$HOME/.local/bin:$PATH"'
  printf 'exec %q -EsB %q "$@"\n' "$python" "$base/current/main.py"
} > "$stage/launcher"
"$python" -Es - "$bin" "$base/current/ui/icon.svg" > "$stage/desktop" <<'PY'
import sys
exe = sys.argv[1]
for c in ('\\','"','`','$'):
    exe = exe.replace(c, '\\'+c)
exe = exe.replace('\\','\\\\').replace('%','%%')
print(f"""[Desktop Entry]
# Managed by Jarvis Hex Helper
Type=Application
Name=Hex Helper
GenericName=Live Transcription
GenericName[tr]=Canlı Transkripsiyon
Comment=Turn speech into searchable local notes with Jarvis and Hex
Comment[tr]=Konuşmayı Hex ile aranabilir yerel notlara çevir
Exec="{exe}" gui
Icon={sys.argv[2]}
Terminal=false
StartupWMClass=HexHelper
Categories=AudioVideo;Audio;
Keywords=Jarvis;dictation;transcription;voice;MCP;OpenCode;
""")
PY
ln -s "$version" "$stage/current"
mv -Tf "$stage/current" "$base/current"
install -m 755 "$stage/launcher" "$bin"
install -m 644 "$stage/desktop" "$desktop"
if command -v update-desktop-database >/dev/null; then update-desktop-database "$data/applications" >/dev/null 2>&1 || :; fi
echo "Installed Hex Helper • $bin"
echo "Open from Applications or run $bin"
if { ! command -v parec >/dev/null || ! command -v pactl >/dev/null; } && { ! command -v pw-record >/dev/null || ! command -v pw-dump >/dev/null; }; then
  echo "Microphone input needs pulseaudio-utils. On Pop!_OS run sudo apt install pulseaudio-utils"
fi
if ! command -v hex >/dev/null && [[ ! -x "$HOME/.local/bin/hex" ]]; then
  echo "Set up Hex with a downloaded speech model first: https://anoma.ly/hex/linux"
fi
if active_version=$("$bin" status 2>/dev/null | "$python" -Es -c 'import json,sys; print(json.load(sys.stdin)["version"])' 2>/dev/null) && [[ "$active_version" != "$("$bin" --version)" ]]; then
  echo "Hex Helper $active_version is still running. Save your session, quit the engine and reopen Hex Helper to use the update."
  printf 'After saving, run %q shutdown\n' "$bin"
  exit 0
fi
if [[ -z "${HEX_HELPER_NO_LAUNCH:-}" && -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]]; then
  "$bin" gui
fi
