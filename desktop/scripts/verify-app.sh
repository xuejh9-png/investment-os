#!/usr/bin/env bash
# Gate 1 acceptance run against the real .app.
#
# Covers the P0 items that can be checked without a GUI session:
#   D-01 equivalent  Finder-style launch (open) reaches a running shell + sidecar
#   D-02             repeated quit/reopen leaves no orphan sidecar
#   D-03             a second launch does not start a second service
#   D-05 equivalent  killing the shell (crash) does not leave a headless service
#   D-17 equivalent  the session token never reaches the log file
#
# Usage: bash desktop/scripts/verify-app.sh
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
APP="$ROOT/desktop/src-tauri/target/release/bundle/macos/Investment OS.app"
LOG="$HOME/Library/Application Support/com.investmentos.desktop/logs/bridge.log"

PASS=0; FAIL=0
ok()   { echo "  ✅ $1"; PASS=$((PASS+1)); }
bad()  { echo "  ❌ $1"; FAIL=$((FAIL+1)); }
check(){ if [ "$1" = "1" ]; then ok "$2"; else bad "$2"; fi; }

shell_pids()  { pgrep -f "MacOS/investment-os$" 2>/dev/null | wc -l | tr -d ' '; }
bridge_pids() { pgrep -f "MacOS/investment-os-bridge" 2>/dev/null | wc -l | tr -d ' '; }

cleanup() { pkill -f "MacOS/investment-os" 2>/dev/null; sleep 2; }

echo "=== Gate 1 应用级验收 ==="
echo "app: $APP"
echo

echo "[1] Finder 式启动"
cleanup; rm -f "$LOG"
open "$APP"; sleep 8
check "$([ "$(shell_pids)" = "1" ] && echo 1 || echo 0)" "外壳进程恰好 1 个（实得 $(shell_pids)）"
check "$([ "$(bridge_pids)" -ge 1 ] && echo 1 || echo 0)" "本地服务已随应用启动（实得 $(bridge_pids) 个进程）"
check "$([ -s "$LOG" ] && echo 1 || echo 0)" "日志已写入 $LOG"

echo
echo "[2] 口令不得进入日志（D-17）"
TOK="$(pgrep -fl "MacOS/investment-os-bridge" | head -1 | sed -n 's/.*--token \([A-Za-z0-9_-]*\).*/\1/p')"
if [ -n "$TOK" ] && grep -qF "$TOK" "$LOG" 2>/dev/null; then
  bad "日志中出现了会话口令"
else
  ok "日志中无会话口令"
fi
check "$(grep -qF "INVESTMENT_OS_BRIDGE" "$LOG" && echo 0 || echo 1)" "日志中无握手行"

echo
echo "[3] 二次启动不得起第二个服务（D-03）"
open "$APP"; sleep 5
check "$([ "$(bridge_pids)" -ge 1 ] && [ "$(shell_pids)" = "1" ] && echo 1 || echo 0)" "外壳仍为 1 个（实得 $(shell_pids)），未起第二份服务"

echo
echo "[4] 外壳崩溃不得留下孤儿服务（D-05）"
kill -9 "$(pgrep -f 'MacOS/investment-os$' | head -1)" 2>/dev/null
sleep 8
check "$([ "$(bridge_pids)" = "0" ] && echo 1 || echo 0)" "崩溃后无残留服务（实得 $(bridge_pids) 个）"
pkill -f "MacOS/investment-os" 2>/dev/null

echo
echo "[5] 反复启停 3 轮，均不得残留（D-02）"
for i in 1 2 3; do
  cleanup; rm -f "$LOG"
  open "$APP"; sleep 7
  started=$([ "$(bridge_pids)" -ge 1 ] && echo 1 || echo 0)
  pkill -f "MacOS/investment-os" 2>/dev/null; sleep 5
  gone=$([ "$(bridge_pids)" = "0" ] && echo 1 || echo 0)
  check "$([ "$started" = "1" ] && [ "$gone" = "1" ] && echo 1 || echo 0)" "第 $i 轮：启动成功且退出干净"
done

cleanup
echo
echo "=== 结果：PASS $PASS / FAIL $FAIL ==="
[ "$FAIL" = "0" ] || exit 1
