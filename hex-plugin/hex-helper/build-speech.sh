#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
# Explicit build step only. Never run by the caption service or by a web page.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
dst=$1
mkdir -p "$dst/runtimes" "$dst/models" "$dst/speech"
dst=$(cd "$dst" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cd "$tmp"
fetch_verified() {
 local url=$1 file=$2 hash=$3
 curl --proto '=https' --proto-redir '=https' -fLsS --max-time 300 --retry 2 "$url" -o "$file"
 if command -v sha256sum >/dev/null; then
   echo "$hash  $file" | sha256sum -c -
 else
   echo "$hash  $file" | shasum -a 256 -c -
 fi
}
if [[ "${HEX_HELPER_ONLY_MODEL:-0}" != 1 ]]; then
fetch_verified https://codeload.github.com/ggml-org/whisper.cpp/tar.gz/refs/tags/v1.9.5 source.tar.gz ff1a9053feb509ff9d7729703355541ae9690073a6b1c40eb692c962e0dc1720
tar xzf source.tar.gz
src=$tmp/whisper.cpp-1.9.5
cp "$src/LICENSE" "$dst/speech/whisper.cpp-LICENSE"
cp "$here/WHISPER-LICENSE" "$dst/speech/"
build_runtime(){
 local engine=$1
 shift
 cmake -S "$src" -B "$tmp/$engine" -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=OFF -DBUILD_SHARED_LIBS=OFF -DWHISPER_BUILD_TESTS=OFF -DGGML_OPENMP=OFF "$@" &&
 cmake --build "$tmp/$engine" --config Release --target whisper-cli --parallel 3 &&
 install -m 755 "$tmp/$engine/bin/whisper-cli" "$dst/runtimes/whisper-cli-$engine"
}
if [[ $(uname -s) == Darwin ]]; then
 build_runtime metal -DGGML_METAL=ON -DGGML_METAL_EMBED_LIBRARY=ON
else
 build_runtime cpu -DGGML_BMI2=OFF -DGGML_AVX=OFF -DGGML_AVX2=OFF -DGGML_F16C=OFF -DGGML_FMA=OFF -DGGML_SSE42=OFF
 if [[ ${HEX_HELPER_BUILD_GPU:-0} != 1 ]]; then
  if command -v glslc >/dev/null; then
   build_runtime vulkan -DGGML_VULKAN=ON || echo "Vulkan build failed. Check Vulkan headers and SPIRV-Headers."
  fi
  if ! command -v nvcc >/dev/null && [[ -x /usr/local/cuda/bin/nvcc ]]; then export PATH="/usr/local/cuda/bin:$PATH"; fi
  if command -v nvcc >/dev/null && command -v nvidia-smi >/dev/null && nvidia-smi -L >/dev/null; then
   build_runtime cuda -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=native || echo "CUDA build unavailable. Other backends remain enabled."
  fi
 fi
fi
fi
if [[ ${HEX_HELPER_SKIP_MODEL:-0} == 1 ]]; then echo 'Keeping existing Whisper weights.'; exit 0; fi
fetch_verified 'https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-tiny-q5_1.bin' tiny.bin 818710568da3ca15689e31a743197b520007872ff9576237bda97bd1b469c3d7
install -m 600 tiny.bin "$dst/models/ggml-tiny-q5_1.bin"
echo "Local Whisper runtimes and starter model verified."
