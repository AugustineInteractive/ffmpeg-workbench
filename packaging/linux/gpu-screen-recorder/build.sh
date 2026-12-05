#!/bin/bash
# Builds gpu-screen-recorder for FFmpeg Workbench's Linux packages (bin/linux-x64/gpu-screen-recorder).
#
#   packaging/linux/gpu-screen-recorder/build.sh WORKDIR
#
# Runs the build in an Ubuntu 22.04 container (podman), so the program runs on
# 22.04-era systems and newer. Its own FFmpeg is linked in (ffmpeg_static), so it
# needs neither the system's FFmpeg nor ours; screen capture goes through the
# desktop's screen-sharing portal (no admin rights, no gsr-kms-server).
# Leaves WORKDIR/gpu-screen-recorder-6.2.1-linux-x64.tar.xz.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=$(mkdir -p "$1" && cd "$1" && pwd)
VERSION=6.2.1
COMMIT=663efa8d52ec9c4914d521be82f67769a456fdc7
if [ ! -d "$WORK/src" ]; then
  git clone -q https://repo.dec05eba.com/gpu-screen-recorder "$WORK/src"
fi
git -C "$WORK/src" checkout -q "$COMMIT"
# ffmpeg-library-path: the static FFmpeg can't find lame otherwise.
# pipewire-deinit-crash: 6.2.1 crashes on exit when app audio wasn't recorded.
for patch in ffmpeg-library-path pipewire-deinit-crash; do
  git -C "$WORK/src" apply --check "$HERE/$patch.patch" 2>/dev/null \
    && git -C "$WORK/src" apply "$HERE/$patch.patch"
done
cat > "$WORK/inside.sh" <<'INNER'
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq build-essential ninja-build pkg-config nasm cmake perl git ca-certificates python3-pip \
  libpipewire-0.3-dev libspa-0.2-dev libva-dev libdrm-dev libx11-dev libxcomposite-dev libxrandr-dev \
  libxfixes-dev libxdamage-dev libpulse-dev libwayland-dev libdbus-1-dev libcap-dev libgl-dev libegl-dev \
  libvulkan-dev libglvnd-dev wayland-protocols >/dev/null
pip3 install -q 'meson>=1.3'
# FFmpeg 9's Vulkan encoders need newer headers than Ubuntu 22.04 has (header-only)
git clone -q --depth 1 --branch v1.4.317 https://github.com/KhronosGroup/Vulkan-Headers /tmp/vkh
cmake -S /tmp/vkh -B /tmp/vkh/build -DCMAKE_INSTALL_PREFIX=/usr/local >/dev/null
cmake --install /tmp/vkh/build >/dev/null
cd /work/src
if [ -d /work/build/meson-info ]; then again=--reconfigure; else again=; fi
meson setup $again /work/build --buildtype=release --prefix=/work/install \
  -Dffmpeg_static=true -Dportal=true -Dapp_audio=true -Dcapabilities=false -Dsystemd=false \
  -Dnvidia_suspend_fix=false
ninja -C /work/build install
INNER
podman run --rm -v "$WORK:/work:Z" docker.io/library/ubuntu:22.04 bash /work/inside.sh
OUT="$WORK/pack/gpu-screen-recorder"
rm -rf "$WORK/pack" && mkdir -p "$OUT/licenses"
cp "$WORK/install/bin/gpu-screen-recorder" "$OUT/"
cp -r "$WORK/install/share/licenses/gpu-screen-recorder/." "$OUT/licenses/"
tar -C "$WORK/pack" --owner=0 --group=0 --sort=name --mtime='2026-12-01 00:00Z' \
  -cJf "$WORK/gpu-screen-recorder-$VERSION-linux-x64.tar.xz" gpu-screen-recorder
sha256sum "$WORK/gpu-screen-recorder-$VERSION-linux-x64.tar.xz"
