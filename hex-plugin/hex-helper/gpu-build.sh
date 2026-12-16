#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
# Invoked explicitly by the local desktop market. No model or driver install.
set -euo pipefail
umask 077
stage=$1
base=$2
[[ "$(uname -sm)" == "Linux x86_64" && -d "$stage" && -d "$base" && ! -L "$base/runtimes" ]]
cd "$stage"
for tool in curl sha256sum tar cmake make c++ cc; do
 command -v "$tool" >/dev/null || { echo "Install build-essential, cmake and curl first. Missing $tool." >&2; exit 1; }
done
fetch() {
 curl --disable --proto '=https' --proto-redir '=https' -fsSL --retry 2 --max-time 300 "$1" -o "$2"
 echo "$3  $2" | sha256sum --strict -c -
}
fetch https://codeload.github.com/ggml-org/whisper.cpp/tar.gz/refs/tags/v1.9.5 source.tar.gz ff1a9053feb509ff9d7729703355541ae9690073a6b1c40eb692c962e0dc1720
tar xzf source.tar.gz
src="$stage/whisper.cpp-1.9.5"
mkdir -p "$base/runtimes"
build_backend() {
 local name=$1
 shift
 cmake -S "$src" -B "$stage/$name" -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=OFF -DBUILD_SHARED_LIBS=OFF -DWHISPER_BUILD_TESTS=OFF -DGGML_OPENMP=OFF -DCMAKE_SKIP_RPATH=ON "$@" &&
 cmake --build "$stage/$name" --config Release --target whisper-cli --parallel 3 &&
 "$stage/$name/bin/whisper-cli" --help >/dev/null 2>&1 &&
 install -m 755 "$stage/$name/bin/whisper-cli" "$stage/complete" &&
 mv -Tf "$stage/complete" "$base/runtimes/whisper-cli-$name"
}
if ! command -v nvcc >/dev/null && [[ -x /usr/local/cuda/bin/nvcc ]]; then export PATH="/usr/local/cuda/bin:$PATH"; fi
# Use the installed toolkit when possible. A driver alone can also run Vulkan.
if command -v nvcc >/dev/null && command -v nvidia-smi >/dev/null && nvidia-smi -L >/dev/null; then
 if build_backend cuda -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=native; then exit 0; fi
fi
if ! command -v glslc >/dev/null || [[ ! -e /usr/include/vulkan/vulkan.h || ! -e /usr/include/spirv/unified1/spirv.hpp ]]; then
 # Build-only headers and shader compiler for the Pop!_OS 24.04 ABI.
 # Extract inside the temporary directory without running package scripts.
 command -v dpkg-deb >/dev/null || { echo "Install glslc, spirv-headers and libvulkan-dev." >&2; exit 1; }
 dep() {
   fetch "https://archive.ubuntu.com/ubuntu/$1" dep.deb "$2"
   dpkg-deb -x dep.deb sdk
 }
 dep pool/universe/s/shaderc/glslc_2023.8-1build1_amd64.deb ee5f737e570b4b1713b4db9c8f9ead8258726af457391af00264350e59810bd4
 dep pool/universe/s/shaderc/libshaderc1_2023.8-1build1_amd64.deb ebd699ab3feaf00676a7da0644dd74290f60cd1b34057256db90f60e126655b1
 dep pool/universe/s/spirv-headers/spirv-headers_1.6.1+1.3.275.0+git20240228-1_all.deb e6b4a79d93c49638f1dcfe8422e8b8b39802b84062c5cc131dbb40083ecbfc1a
 dep pool/main/v/vulkan-loader/libvulkan-dev_1.3.275.0-1build1_amd64.deb 9577a2c5379372ca8231e700728390fa7d4991a0d8c6484ad83da849c728e76e
 dep pool/main/v/vulkan-loader/libvulkan1_1.3.275.0-1build1_amd64.deb ccf4fe8f4461442f27ea2494c7ae650b60bd396fec2688b0c44a27d66a222f74
 export PATH="$stage/sdk/usr/bin:$PATH"
 export CMAKE_PREFIX_PATH="$stage/sdk/usr"
 export CPLUS_INCLUDE_PATH="$stage/sdk/usr/include"
 export LD_LIBRARY_PATH="$stage/sdk/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
fi
build_backend vulkan -DGGML_VULKAN=ON || { echo "Vulkan build failed. Check the compiler and Vulkan SDK." >&2; exit 1; }
touch "$base/runtimes/.avx2-vulkan"
