#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
set -euo pipefail
cd "$(dirname "$0")"
out="$PWD/target/Hex-Helper-$(uname -s)-$(uname -m)"
cargo build --release --locked --target-dir "$PWD/target"
mkdir -p "$out"
install -m 755 target/release/hex-helper "$out/hex-helper"
bash build-speech.sh "$out"
cp ../LICENSE README.md PORTABLE.md "$out"
echo "Portable build created at $out"
