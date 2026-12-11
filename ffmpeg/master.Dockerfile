# syntax=docker/dockerfile:1
# Requirements: FFmpeg master with optimized AV1/HEVC and VMAF libraries.
# Unknowns: rolling Ubuntu APT packages and upstream FFmpeg API compatibility.
# Follow-up: compare compiler options and add AVM separately.
# Optimization: shared dependency base and separate build/runtime stages.
# Risks/verification: local image only; no GPU devices or credentials.
ARG base_image=ubuntu:devel
FROM ${base_image} AS codec-deps
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        libaom-dev libdav1d-dev libx264-dev libx265-dev \
    && rm -rf /var/lib/apt/lists/*

FROM codec-deps AS builder
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        build-essential ca-certificates git cmake ninja-build meson pkg-config \
        nasm yasm xxd python3 \
    && rm -rf /var/lib/apt/lists/*
COPY build-ffmpeg.sh /tmp/build-ffmpeg.sh
RUN bash /tmp/build-ffmpeg.sh

FROM codec-deps AS runtime
COPY --from=builder /opt/ffmpeg /opt/ffmpeg
RUN printf '%s\n' /opt/ffmpeg/lib > /etc/ld.so.conf.d/ffmpeg-local.conf \
    && ldconfig
ENV PATH="/opt/ffmpeg/bin:${PATH}"
CMD ["ffmpeg", "-version"]
