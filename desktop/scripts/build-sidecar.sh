#!/usr/bin/env bash
# Freeze the read-only Python bridge into a single executable and place it where
# Tauri's `bundle.externalBin` expects it: <name>-<target-triple>.
#
# Tauri requires one file per target triple, so a PyInstaller --onefile build is used
# (a --onedir bundle would not satisfy externalBin).
set -euo pipefail

# rustup installs here; make `rustc` resolvable in non-login shells.
export PATH="$HOME/.cargo/bin:$PATH"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
DESKTOP="$ROOT/desktop"
OUT_DIR="$DESKTOP/src-tauri/binaries"
BUILD_DIR="$DESKTOP/build/pyinstaller"
PY="$ROOT/.venv-desktop/bin/python"

TARGET_TRIPLE="$(rustc -vV 2>/dev/null | awk '/^host:/ {print $2}' || true)"
if [[ -z "$TARGET_TRIPLE" ]]; then
  # Fall back to the machine's known host triple so packaging can proceed while the
  # Rust toolchain is still being installed.
  TARGET_TRIPLE="$(uname -m | sed 's/arm64/aarch64/')-apple-darwin"
  echo "warning: rustc unavailable; assuming $TARGET_TRIPLE" >&2
fi

echo "==> sidecar target triple: $TARGET_TRIPLE"
mkdir -p "$OUT_DIR" "$BUILD_DIR"

"$PY" -m PyInstaller \
  --noconfirm --clean --onefile \
  --name investment-os-bridge \
  --distpath "$BUILD_DIR/dist" \
  --workpath "$BUILD_DIR/work" \
  --specpath "$BUILD_DIR" \
  --paths "$ROOT" \
  --collect-submodules uvicorn \
  --hidden-import uvicorn.logging \
  --hidden-import uvicorn.loops.auto \
  --hidden-import uvicorn.loops.asyncio \
  --hidden-import uvicorn.protocols.http.auto \
  --hidden-import uvicorn.protocols.http.h11_impl \
  --hidden-import uvicorn.protocols.websockets.auto \
  --hidden-import uvicorn.lifespan.on \
  --hidden-import uvicorn.lifespan.off \
  --hidden-import investment_os.research.pit.panel \
  --hidden-import investment_os.research.radar_store \
  --hidden-import investment_os.research.radar_scheduler \
  "$ROOT/investment_os/api/__main__.py"

cp "$BUILD_DIR/dist/investment-os-bridge" "$OUT_DIR/investment-os-bridge-$TARGET_TRIPLE"
chmod +x "$OUT_DIR/investment-os-bridge-$TARGET_TRIPLE"

echo "==> frozen sidecar: $OUT_DIR/investment-os-bridge-$TARGET_TRIPLE"
ls -lh "$OUT_DIR/investment-os-bridge-$TARGET_TRIPLE"
