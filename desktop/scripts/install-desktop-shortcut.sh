#!/usr/bin/env bash
# Create/refresh the single Desktop shortcut that launches the installed app.
#
# Idempotent: safe to run on every install/update. It never overwrites an existing
# file, folder, or symlink that points somewhere else.
#
# Why a symlink instead of a second .app: macOS treats it as a shortcut to the one
# real bundle in /Applications, so there is exactly one application copy on disk.
set -euo pipefail

APP="/Applications/Investment OS.app"
LINK="$HOME/Desktop/Investment OS — 启动"
EXPECTED_ID="com.investmentos.desktop"

if [ ! -d "$APP" ]; then
  echo "未找到 $APP，请先把构建产物安装到 /Applications" >&2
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
    exit 0
  fi
  echo "拒绝覆盖已存在的链接：$LINK -> $target" >&2
  exit 2
fi

if [ -e "$LINK" ]; then
  echo "拒绝覆盖已存在的文件/文件夹：$LINK" >&2
  exit 2
fi

ln -s "$APP" "$LINK"
echo "已创建桌面入口：$LINK -> $APP"
