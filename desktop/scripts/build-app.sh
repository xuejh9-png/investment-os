#!/usr/bin/env bash
# One-command Gate 1 build: React UI -> frozen Python sidecar -> macOS .app (+ .dmg).
#
# Run from anywhere:  bash desktop/scripts/build-app.sh
set -euo pipefail

export PATH="$HOME/.cargo/bin:$PATH"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BUNDLE="$ROOT/desktop/src-tauri/target/release/bundle"
APP="$BUNDLE/macos/Investment OS.app"
PRODUCT_VERSION="$(node "$ROOT/frontend/scripts/version.mjs" --semver)"
node "$ROOT/frontend/scripts/version.mjs" --check
DMG_OUT="$BUNDLE/dmg/Investment OS_${PRODUCT_VERSION}_aarch64.dmg"

echo "==> 1/4 building React UI (frontend/dist)"
cd "$ROOT/frontend"
npm run build

echo "==> 2/4 freezing the Python bridge sidecar"
bash "$ROOT/desktop/scripts/build-sidecar.sh"

echo "==> 3/4 bundling the macOS .app with Tauri"
cd "$ROOT/desktop"
npx tauri build --bundles app

echo "==> 4/4 building the .dmg"
mkdir -p "$BUNDLE/dmg"
# Tauri's own DMG step drives Finder over AppleScript to lay out the disk image; that
# needs Automation permission and fails in a headless/CI shell. Fall back to a plain
# hdiutil image, which installs identically (drag the app into Applications).
if ! npx tauri build --bundles dmg; then
  echo "    (Tauri DMG step unavailable — falling back to hdiutil)"
  rm -rf "$BUNDLE/macos/rw."*.dmg
  hdiutil create -volname "Investment OS" -srcfolder "$APP" -ov -format UDZO "$DMG_OUT" >/dev/null
fi

echo
echo "==> 产物"
ls -lh "$APP" >/dev/null && du -sh "$APP"
shasum -a 256 "$DMG_OUT" | sed 's/^/    dmg sha256: /'
ls -lh "$DMG_OUT"
