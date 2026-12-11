#!/usr/bin/env bash
# Requirements: FFmpeg latest master; SVT-AV1 and VMAF stable source releases.
# Unknowns: new FFmpeg APIs and rolling compiler/library compatibility.
# Follow-up: same-runner CPU/LTO comparisons and standalone AVM.
# Optimization: Release builds, runtime SIMD dispatch, shared libraries.
# Risks/verification: build from public sources; retain actual source revisions.
set -euo pipefail

prefix="${FFMPEG_PREFIX:-/opt/ffmpeg}"
jobs="$(nproc)"
src="$(mktemp -d)"
trap 'rm -rf "$src"' EXIT
mkdir -p "$prefix"
export PKG_CONFIG_PATH="$prefix/lib/pkgconfig"
export LD_LIBRARY_PATH="$prefix/lib:${LD_LIBRARY_PATH:-}"

git clone --depth 1 --branch v4.3.1 https://github.com/AOMediaCodec/SVT-AV1.git "$src/svt-av1"
cmake -S "$src/svt-av1" -B "$src/svt-build" -G Ninja \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_INSTALL_PREFIX="$prefix" -DCMAKE_INSTALL_LIBDIR=lib \
  -DBUILD_SHARED_LIBS=ON -DBUILD_APPS=OFF -DBUILD_TESTING=OFF \
  -DCOMPILE_C_ONLY=OFF -DNATIVE=OFF -DSVT_AV1_LTO=OFF
cmake --build "$src/svt-build" --parallel "$jobs"
cmake --install "$src/svt-build"

git clone --depth 1 --branch v3.2.0 https://github.com/Netflix/vmaf.git "$src/vmaf"
meson setup "$src/vmaf-build" "$src/vmaf/libvmaf" \
  --prefix "$prefix" --libdir lib --buildtype release --default-library shared \
  -Denable_tests=false -Denable_docs=false -Denable_tools=false \
  -Denable_asm=true -Dbuilt_in_models=true
meson compile -C "$src/vmaf-build" -j "$jobs"
meson install -C "$src/vmaf-build"

git clone --depth 1 --branch master https://github.com/FFmpeg/FFmpeg.git "$src/ffmpeg"
cd "$src/ffmpeg"
./configure --prefix="$prefix" --libdir="$prefix/lib" \
  --enable-shared --disable-static --disable-debug --disable-doc --disable-ffplay \
  --enable-gpl --enable-version3 \
  --enable-libsvtav1 --enable-libaom --enable-libx265 --enable-libx264 \
  --enable-libdav1d --enable-libvmaf
make -j"$jobs"
make install

{
  printf 'FFmpeg='
  git rev-parse HEAD
  printf 'SVT-AV1='
  git -C "$src/svt-av1" rev-parse HEAD
  printf 'VMAF='
  git -C "$src/vmaf" rev-parse HEAD
  for library in SvtAv1Enc aom x265 x264 dav1d libvmaf; do
    printf '%s=' "$library"
    pkg-config --modversion "$library"
  done
  gcc --version
} | tee "$prefix/build-info.txt"
