#!/usr/bin/env bash
# Install/update the built .app into /Applications and refresh the Desktop shortcut.
#
# Idempotent. An existing install is never deleted silently: when the build differs
# and --replace is passed, the old bundle is moved into
# ~/Desktop/InvestmentOS_backups/app-before-install-<timestamp>/ first.
#
# Usage:
#   bash desktop/scripts/install-app.sh --shortcut-only   # only refresh the shortcut
#   bash desktop/scripts/install-app.sh                   # install if absent / identical
#   bash desktop/scripts/install-app.sh --replace         # replace a different version
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BUILT="$ROOT/desktop/src-tauri/target/release/bundle/macos/Investment OS.app"
TARGET="/Applications/Investment OS.app"
BACKUPS="$HOME/Desktop/InvestmentOS_backups"

replace=0
shortcut_only=0
for arg in "$@"; do
  case "$arg" in
    --replace) replace=1 ;;
    --shortcut-only) shortcut_only=1 ;;
    -h|--help)
      echo "用法: bash desktop/scripts/install-app.sh [--replace|--shortcut-only]"
      exit 0
      ;;
    *)
      echo "未知参数: $arg" >&2
      exit 64
      ;;
  esac
done

if [ "$shortcut_only" = "1" ]; then
  bash "$ROOT/desktop/scripts/install-desktop-shortcut.sh"
  exit 0
fi

if [ ! -d "$BUILT" ]; then
  echo "未找到构建产物：$BUILT" >&2
  echo "先运行：bash desktop/scripts/build-app.sh" >&2
  exit 1
fi

copied=0
if [ -d "$TARGET" ]; then
  if diff -qr "$BUILT/Contents/MacOS" "$TARGET/Contents/MacOS" >/dev/null 2>&1; then
    echo "已安装版本与构建产物一致，跳过复制。"
  else
    if [ "$replace" != "1" ]; then
      echo "已存在不同版本的 $TARGET" >&2
      echo "确认替换时加 --replace；旧版本会先移到 $BACKUPS/ 下。" >&2
      exit 3
    fi
    stamp="$(date +%Y%m%d-%H%M%S)"
    dest="$BACKUPS/app-before-install-$stamp"
    mkdir -p "$dest"
    mv "$TARGET" "$dest/Investment OS.app"
    echo "旧版本已移到：$dest/Investment OS.app"
  fi
fi

if [ ! -d "$TARGET" ]; then
  ditto "$BUILT" "$TARGET"
  copied=1
  echo "已安装：$TARGET"
fi

if [ "$copied" = "1" ]; then
  # Ad-hoc signature: the bundle was modified by ditto, so any previous signature is stale.
  codesign --force --deep --sign - "$TARGET" >/dev/null 2>&1 || true
fi

bash "$ROOT/desktop/scripts/install-desktop-shortcut.sh"
