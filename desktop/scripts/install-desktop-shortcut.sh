#!/usr/bin/env bash
# Ensure the real app lives on the Desktop and /Applications points at it.
#
# There is deliberately NO shortcut on the Desktop: the visible item is the actual
# `Investment OS.app` bundle (no alias arrow). /Applications gets a symlink so
# Launchpad/Spotlight can still find the same single bundle. The old
# `Investment OS — 启动` shortcut is removed if it still exists.
set -euo pipefail

APP="$HOME/Desktop/Investment OS.app"
LINK="/Applications/Investment OS.app"
LEGACY="$HOME/Desktop/Investment OS — 启动"
EXPECTED_ID="com.investmentos.desktop"

if [ ! -d "$APP" ]; then
  echo "未找到 $APP；请先把构建产物复制到桌面" >&2
  exit 1
fi

actual_id="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$APP/Contents/Info.plist" 2>/dev/null || true)"
if [ "$actual_id" != "$EXPECTED_ID" ]; then
  echo "bundle identifier 不符：期望 $EXPECTED_ID，实得 ${actual_id:-<空>}" >&2
  exit 1
fi

if [ -L "$LINK" ]; then
  target="$(readlink "$LINK")"
  if [ "$target" = "$APP" ]; then
    echo "已存在且指向正确：$LINK"
  else
    unlink "$LINK"
    ln -s "$APP" "$LINK"
    echo "已更新链接：$LINK -> $APP"
  fi
elif [ -e "$LINK" ]; then
  echo "拒绝覆盖 /Applications 中已存在的真实应用：$LINK" >&2
  exit 2
else
  ln -s "$APP" "$LINK"
  echo "已创建：$LINK -> $APP"
fi

if [ -e "$LEGACY" ] || [ -L "$LEGACY" ]; then
  unlink "$LEGACY" 2>/dev/null || rm -f "$LEGACY"
  echo "已移除旧快捷入口：$LEGACY"
fi
