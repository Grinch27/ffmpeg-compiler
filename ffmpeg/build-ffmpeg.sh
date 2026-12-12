#!/usr/bin/env bash
# Requirements: FFmpeg latest master; SVT-AV1 and VMAF stable source releases.
# Unknowns: new FFmpeg APIs and rolling compiler/library compatibility.
# Follow-up: standalone AVM and compression parameter experiments.
# Optimization: Release builds, runtime SIMD dispatch, shared libraries.
# Risks/verification: build from public sources; retain actual source revisions.
set -euo pipefail

prefix="${FFMPEG_PREFIX:-/opt/ffmpeg}"
jobs="$(nproc)"
profile="${FFMPEG_PROFILE:-baseline}"
build="$(mktemp -d)"
trap 'rm -rf "$build"' EXIT
src="${FFMPEG_SOURCE_ROOT:-$build/sources}"
mkdir -p "$src"
native=OFF
lto=OFF
ffmpeg_flags=()
if [[ "$profile" == native ]]; then
  native=ON
  ffmpeg_flags+=(--extra-cflags=-march=native)
elif [[ "$profile" == lto ]]; then
  lto=ON
  ffmpeg_flags+=(--enable-lto=auto)
elif [[ "$profile" != baseline && "$profile" != clang ]]; then
  echo "Unsupported build profile: $profile" >&2
  exit 2
fi
export CC=gcc CXX=g++
if [[ "$profile" == clang ]]; then
  export CC=clang CXX=clang++
fi
mkdir -p "$prefix"
export PKG_CONFIG_PATH="$prefix/lib/pkgconfig"
export LD_LIBRARY_PATH="$prefix/lib"

if [[ ! -d "$src/svt-av1/.git" ]]; then
  git clone --depth 1 --branch v4.3.1 https://github.com/AOMediaCodec/SVT-AV1.git "$src/svt-av1"
fi
if [[ ! -d "$src/vmaf/.git" ]]; then
  git clone --depth 1 --branch v3.2.0 https://github.com/Netflix/vmaf.git "$src/vmaf"
fi
if [[ ! -d "$src/ffmpeg/.git" ]]; then
  git clone --depth 1 --branch master https://github.com/FFmpeg/FFmpeg.git "$src/ffmpeg"
fi
echo "build_profile=$profile"
"$CC" --version
"$CXX" --version
time (

cmake -S "$src/svt-av1" -B "$build/svt-build" -G Ninja \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_INSTALL_PREFIX="$prefix" -DCMAKE_INSTALL_LIBDIR=lib \
  -DBUILD_SHARED_LIBS=ON -DBUILD_APPS=OFF -DBUILD_TESTING=OFF \
  -DCOMPILE_C_ONLY=OFF -DNATIVE="$native" -DSVT_AV1_LTO="$lto"
if [[ "$profile" == native ]]; then
  grep -m 1 -- '-march=native' "$build/svt-build/build.ninja"
elif [[ "$profile" == lto ]]; then
  grep -m 1 -E '^[[:space:]]+FLAGS = .* -flto' "$build/svt-build/build.ninja"
fi
cmake --build "$build/svt-build" --parallel "$jobs"
cmake --install "$build/svt-build"

CC=gcc CXX=g++ meson setup "$build/vmaf-build" "$src/vmaf/libvmaf" \
  --prefix "$prefix" --libdir lib --buildtype release --default-library shared \
  -Denable_tests=false -Denable_docs=false -Denable_tools=false \
  -Denable_asm=true -Dbuilt_in_models=true
meson compile -C "$build/vmaf-build" -j "$jobs"
meson install -C "$build/vmaf-build"

mkdir -p "$build/ffmpeg-build"
cd "$build/ffmpeg-build"
"$src/ffmpeg/configure" --prefix="$prefix" --libdir="$prefix/lib" \
  --cc="$CC" --cxx="$CXX" \
  "${ffmpeg_flags[@]}" \
  --enable-shared --disable-static --disable-debug --disable-doc --disable-ffplay \
  --enable-gpl --enable-version3 \
  --enable-libsvtav1 --enable-libaom --enable-libx265 --enable-libx264 \
  --enable-libdav1d --enable-libvmaf
if [[ "$profile" == native ]]; then
  grep -m 1 -- '-march=native' ffbuild/config.mak
elif [[ "$profile" == lto ]]; then
  grep -E '^(CFLAGS|LDFLAGS|LTOFLAGS)[[:space:]]*[:+?]?=.*-flto' ffbuild/config.mak
fi
make -j"$jobs"
make install
)

{
  printf 'profile=%s\n' "$profile"
  printf 'FFmpeg='
  git -C "$src/ffmpeg" rev-parse HEAD
  printf 'SVT-AV1='
  git -C "$src/svt-av1" rev-parse HEAD
  printf 'VMAF='
  git -C "$src/vmaf" rev-parse HEAD
  for library in SvtAv1Enc aom x265 x264 dav1d libvmaf; do
    printf '%s=' "$library"
    pkg-config --modversion "$library"
  done
  printf 'CC=%s\nCXX=%s\n' "$CC" "$CXX"
  "$CC" --version
  "$CXX" --version
} | tee "$prefix/build-info.txt"
