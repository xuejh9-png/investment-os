# Investment OS · macOS 桌面版（Gate 1）

把已经满意的 React 界面和现有的 Python 投资账本，做成一个**能双击打开的 Mac 应用**。

> **当前阶段：Gate 2 已完成（账本接入）**
> 现在读的是**唯一那份正式账本**（原先的"隔离测试账本"阶段已结束）。
> 迁移过程与回滚命令见 [`docs/DESKTOP_02_GATE2_LEDGER_MIGRATION.md`](../docs/DESKTOP_02_GATE2_LEDGER_MIGRATION.md)。
> 本应用**默认只读**；唯一例外是每个交易日收盘后自动写入当日**真实收盘价**到 `quotes_daily`
> （见下文「收盘日线刷新」）。要录流水/导入 CSV/做备份，用项目里的隐藏录入通道：
> 双击 `launcher/打开录入台.command`（或终端跑 `launcher/InvestmentOSLauncher`）。
> 它刻意不做成图标、不打包成 `.app`，以免再出现第二个叫 "Investment OS" 的东西；
> 读写的是同一份账本。

> **本机已安装**：`~/Desktop/Investment OS.app`（真实 `.app`，用 `ditto` 从构建产物复制，
> 字节与签名已校验）。`/Applications/Investment OS.app` 是指向它的符号链接，供
> Launchpad/Spotlight 使用；桌面**没有**快捷方式/箭头。
> 源码在 `~/Desktop/Investment OS 源码`；旧路径 `~/Desktop/Investment OS` 是隐藏兼容链接。
>
> 安装/更新统一走幂等脚本：
>
> ```bash
> bash desktop/scripts/install-app.sh --replace        # 安装或替换（旧包先移到备份目录）
> bash desktop/scripts/install-app.sh --shortcut-only  # 只确保桌面应用与 /Applications 链接
> ```
>
> 脚本不会覆盖已存在且指向别处的文件，也不会动源码文件夹或隐藏兼容链接。

---

## 它是怎么拼起来的

```
           Finder / Dock 双击
                  │
        Investment OS.app
                  │  启动时自动
        ┌─────────┴──────────┐
   窗口（React 界面）      Python 服务（只读 + 收盘日线）
        │                      │
        └── 本机 127.0.0.1 ────┘
              + 每次启动随机口令
                       │
                    SQLite 账本
```

- **窗口**：Tauri 2（Rust）。负责开窗、图标、单实例、启动/关闭本地服务、写日志。
- **界面**：`frontend/` 里那套 React 界面，**一行没重做**，只是把数据来源从演示数据换成了本地服务。
- **本地服务**：`investment_os/api/`（Python）。除下面的收盘日线任务外**只读**——只有查询接口，
  没有任何能改账本业务内容的入口。
- **收盘日线刷新（L-18 / Gate 3）**：`investment_os/data/daily_close.py`（纯 stdlib）。
  应用运行期间，每个交易日 **15:10（Asia/Shanghai）之后**自动跑一次，把当日真实收盘价写入
  `quotes_daily`；同一天只写一次、重复跑幂等。四条硬护栏：
  ① 行情时间必须是当天且 ≥15:00（节假日返回旧日期 → 跳过，不倒填）；
  ② 演示/离线源一律拒绝；③ 价格必须 > 0；④ 失败只记录 `job_runs`，不动旧数据。
  不想让它写，设 `INVESTMENT_OS_DAILY_REFRESH=0` 启动。
  手动补跑：`./.venv/bin/python -m investment_os.cli refresh-daily --force`（仍会拒绝非当日行情）。
- **盘中行情**：`investment_os/data/intraday.py`（纯 stdlib）。走腾讯/新浪/东财免费源，
  `GET /api/quotes` 返回展示用参考价；内存缓存，**不写账本、不进估值**。
- **窗口状态**：正常退出时把大小/位置写入 `$APP_DATA_DIR/window-state.json`，下次恢复；
  默认 1120×720 居中、不强制全屏；离屏或换显示器时钳制到工作区。
  删除该文件即可回到默认窗口。
- **账本**：SQLite，原封不动复用 `investment_os/storage` 与 `investment_os/portfolio` 的算账逻辑。

### 安全边界（这是设计出来的，不是巧合）

| 措施 | 说明 |
|---|---|
| 只监听本机 | 服务只绑 `127.0.0.1`，外网和局域网都碰不到 |
| 每次启动换口令 | 每次开应用生成一串随机口令，请求必须带它；口令不写日志、不进网址 |
| 拒绝陌生来源 | 只有应用自己的窗口能调；伪装成别的网站会被拒 |
| 只有查询接口 | 没有写入、删除、下单接口 |
| 盘中价不写账本 | `/api/quotes` 只在内存缓存报价；`quotes_daily`、市值、TWR 仍只认通过质量筛选的日线 |
| 界面无系统权限 | 网页那层拿不到 shell / 文件权限，改不了你的电脑 |
| 演示价格隔离 | 演示/离线价格在**读取时就被丢掉**，永远不会当成真实价格显示 |

---

## 自己构建

前置：本机需要 Xcode 命令行工具、Node、Python 3.11+。Rust 由脚本按需处理。

图标母版是 `desktop/brand/app-icon.svg`（1024×1024，可复用），不是展示海报裁剪。
重新生成：

```bash
cd frontend && node scripts/render-icon.mjs          # SVG → desktop/src-tauri/app-icon.png
cd ../desktop && npx tauri icon src-tauri/app-icon.png  # → icons/*.icns + 多尺寸
```

```bash
# 一次性：装 Rust（国内建议用镜像）
export RUSTUP_DIST_SERVER="https://mirrors.ustc.edu.cn/rust-static"
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --profile minimal

# 一次性：桌面端 Python 环境
python3 -m venv .venv-desktop
.venv-desktop/bin/pip install -r requirements-desktop.txt

# 一条命令出成品
bash desktop/scripts/build-app.sh
```

产物：

| 路径 | 说明 |
|---|---|
| `desktop/src-tauri/target/release/bundle/macos/Investment OS.app` | 可直接双击 |
| `desktop/src-tauri/target/release/bundle/dmg/Investment OS_0.1.0_aarch64.dmg` | 可拖进「应用程序」 |

分步构建：

```bash
cd frontend && npm run build          # 1. 界面
bash desktop/scripts/build-sidecar.sh # 2. 冻结 Python 服务
cd desktop && npx tauri build         # 3. 打包 .app / .dmg
```

---

## 数据、日志、备份放在哪

彻底在 `.app` 外面（所以升级 / 删掉 app 不会丢数据），而且是**全项目唯一**的一份：

```
~/Library/Application Support/com.investmentos.desktop/
├── data/investment_os.db     # 唯一正式账本（本应用只读；录入台可写）
├── backups/                  # 备份与导出（CLI 与录入台设置页写这里）
└── logs/bridge.log           # 本应用的本地服务日志（排障先看这个）
                             # streamlit.log 是录入台的日志，超过 5 MB 自动轮转一次
```

读写方都用**同一个路径字符串**（`investment_os/config.py: APP_DATA_DIR`），因此共用同一个 `-wal` 文件。
**不要**用符号链接把别处指过来：SQLite 的 `-wal`/`-shm` 按路径命名，两个不同路径打开同一个库会产生
两个 WAL，可能损坏数据。开发端到端测试用的是另一个刻意隔离的库
`~/Library/Application Support/com.investmentos.desktop-dev/`，不要指向正式库。

自检（不用开窗口，直接问随软件发布的冻结服务）：

```bash
"/Applications/Investment OS.app/Contents/MacOS/investment-os-bridge" --health \
  --db "$HOME/Library/Application Support/com.investmentos.desktop/data/investment_os.db"
```

## 卸载

把 `Investment OS.app`（或 `Applications` 里的）拖进废纸篓即可。**默认保留上面那个数据文件夹**——账本不会跟着被删。

需要连数据一起清掉时再手动删：

```bash
rm -rf ~/Library/Application\ Support/com.investmentos.desktop
```

## 2.0 版本定位

唯一版本源为根目录 `pyproject.toml`。开发版 Python 使用 `2.0.0.dev0`，前端/Tauri/Rust 使用等价的 `2.0.0-dev.0`；产品显示 `2.0-dev`。运行 `node frontend/scripts/version.mjs --write` 同步派生配置，`--check` 验证。正式版须负责人验收后再改版本源并重新构建，不能只换界面文案。

真实 App 的「连接与设置」显示构建源码 SHA、构建时间与未提交修改标记。构建前应提交源码并保持工作区干净；构建产物与交接记录可在后续提交，报告中的构建 SHA 指向实际参与编译的源码提交。仍沿用桌面唯一 `Investment OS.app`，应用标识和 WebView 存储位置不变。

## 出问题先看哪

| 现象 | 先查 |
|---|---|
| 双击没反应 / 被系统拦下 | 右键 →「打开」；再看 `logs/bridge.log` |
| 界面显示「本地数据服务未连接」 | `logs/bridge.log` 最后 50 行；点界面上的「重新连接」 |
| 一直停在「正在连接本地数据服务…」 | 同上；确认没有杀软拦截 |
| 行情日期很旧 | 属正常：本地服务不会伪造行情，过期就标过期 |
| 想确认读的是哪个账本 | 界面右上角「本地账本已连接」的悬停提示里有日期；日志里有路径 |

---

## Gate 1 的已知边界（还没做的事）

- 用的是**隔离测试账本**，正式账本迁移在 Gate 2。
- 没有券商只读接口，"账户覆盖"如实显示为 0 —— 不会假装已连接。
- 关闭窗口 = 退出应用。**菜单栏驻留、系统通知、定时任务、开机启动**属 Gate 3（P1）。
- 未做 Apple 开发者签名/公证：本机可运行，直接发给别人的 Mac 会被 Gatekeeper 拦。
- 界面语言为简体中文。
