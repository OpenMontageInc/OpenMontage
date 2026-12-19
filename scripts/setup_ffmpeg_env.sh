#!/usr/bin/env bash
# Configure a Codespace/Debian environment for OpenMontage's FFmpeg tests.
# Installs only distro packages (no arbitrary downloads), links distro FFmpeg
# ahead of any older shadowing binary, and maps the proprietary "Segoe UI"
# name to the installed OFL Noto Sans fallback. Does not edit repo code/tests.
set -euo pipefail

if ! command -v apt-get >/dev/null 2>&1; then
  echo "ERROR: apt-get not found; this script supports Debian/Ubuntu environments." >&2
  exit 1
fi

SUDO=""
if [ "$(id -u)" -ne 0 ]; then
  if command -v sudo >/dev/null 2>&1; then
    SUDO="sudo"
  else
    echo "ERROR: root or sudo is required to install apt packages." >&2
    exit 1
  fi
fi

echo "==> Installing distro FFmpeg (libopus, libvorbis, libass, fontconfig) and Noto Sans"
$SUDO apt-get update
$SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y ffmpeg fonts-noto-core

if [ ! -x /usr/bin/ffmpeg ] || [ ! -x /usr/bin/ffprobe ]; then
  echo "ERROR: /usr/bin/ffmpeg or /usr/bin/ffprobe missing after install." >&2
  exit 1
fi

# ~/.local/bin is earlier than /opt/conda/bin in Codespaces PATH. Linking
# distro binaries there prevents an old conda FFmpeg 4.4 from shadowing them.
LOCAL_BIN="${HOME}/.local/bin"
mkdir -p "$LOCAL_BIN"
ln -sf /usr/bin/ffmpeg "${LOCAL_BIN}/ffmpeg"
ln -sf /usr/bin/ffprobe "${LOCAL_BIN}/ffprobe"

# Segoe UI is proprietary. Use Noto Sans (OFL, Cyrillic) as an environment
# fallback; fontconfig is used by FFmpeg/libass/drawtext for both family names
# and relative fontfile names such as segoeuib.ttf.
FONTCONFIG_DIR="${XDG_CONFIG_HOME:-${HOME}/.config}/fontconfig/conf.d"
mkdir -p "$FONTCONFIG_DIR"
cat > "${FONTCONFIG_DIR}/60-openmontage-segoe-fallback.conf" <<'EOF'
<?xml version="1.0"?>
<!DOCTYPE fontconfig SYSTEM "fonts.dtd">
<fontconfig>
  <!-- Segoe UI is proprietary and not installed. Use Noto Sans (OFL, Cyrillic) as the environment fallback. -->
  <alias binding="same">
    <family>Segoe UI</family>
    <prefer><family>Noto Sans</family></prefer>
  </alias>
  <match target="pattern">
    <test qual="any" name="family"><string>Segoe UI</string></test>
    <edit name="family" mode="assign" binding="same"><string>Noto Sans</string></edit>
  </match>
</fontconfig>
EOF
fc-cache -f >/dev/null 2>&1 || true

echo "==> FFmpeg: $(command -v ffmpeg) — $(ffmpeg -version | head -1)"
echo "==> FFprobe: $(command -v ffprobe) — $(ffprobe -version | head -1)"
echo "==> Segoe UI fallback: $(fc-match 'Segoe UI' 2>/dev/null || echo 'fc-match unavailable')"

if ! ffmpeg -hide_banner -encoders 2>/dev/null | grep -E '[[:space:]]libopus[[:space:]]' >/dev/null; then
  echo "ERROR: active ffmpeg has no libopus encoder." >&2
  exit 1
fi
if ! ffmpeg -hide_banner -encoders 2>/dev/null | grep -E '[[:space:]]libvorbis[[:space:]]' >/dev/null; then
  echo "ERROR: active ffmpeg has no libvorbis encoder." >&2
  exit 1
fi
if ! ffmpeg -hide_banner -filters 2>/dev/null | grep -E '[[:space:]]subtitles[[:space:]]' >/dev/null; then
  echo "ERROR: active ffmpeg has no subtitles filter (libass)." >&2
  exit 1
fi
echo "==> Environment OK (libopus, libvorbis, subtitles, Noto Sans fallback)."
