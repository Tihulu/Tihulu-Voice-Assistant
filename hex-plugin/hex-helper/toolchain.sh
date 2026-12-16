#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
# Isolated and temporary. No modifications to rustup, shell config or system packages.
set -euo pipefail
umask 077
prefix=${1:?Temporary toolchain directory required}
[[ "$(uname -sm)" == "Linux x86_64" ]] || { echo "Install Rust 1.88+ on this platform."; exit 1; }
mkdir -p "$prefix"
cd "$prefix"
while read -r part digest; do
 name="$part-1.100.1-x86_64-unknown-linux-gnu"
 curl --proto '=https' --proto-redir '=https' -fLsS --retry 2 --max-time 300 "https://static.rust-lang.org/dist/2026-11-27/$name.tar.xz" -o "$name.tar.xz"
 echo "$digest  $name.tar.xz" | sha256sum --check --strict -
 tar -xJf "$name.tar.xz"
 bash "$name/install.sh" --disable-ldconfig --prefix="$prefix"
 rm -rf -- "$name" "$name.tar.xz"
done <<'PARTS'
cargo f0a81f7ea2e3238e85fadb3b9f5bc03111ed368697a04dd350567f6ed836d638
rustc e8e8f0a79da23a7526aea34f2da59e96ea8f51e4ef5e5a3831f71f41e63a495e
rust-std 27c6ff8ce7d6a968dc98c74e0c214a92a1e7b61d7c2b027189040bc649a4bdc1
PARTS
