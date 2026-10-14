#!/bin/zsh
#
# 双击启动「录入通道」。
#
# 这不是软件本体 —— 软件是 /Applications/Investment OS.app（只读，看数字用）。
# 这里只提供唯一可写的那部分能力：录流水、导入 CSV、导入净值、刷新行情、备份/恢复。
#
# 刻意不做成桌面图标，也不打包成 .app：避免再出现第二个叫 "Investment OS" 的东西。
# 关掉浏览器页面后，在终端窗口按 Ctrl-C 结束服务。

set -u

HERE="$(cd "$(dirname "$0")" && pwd)"
exec "$HERE/InvestmentOSLauncher"
