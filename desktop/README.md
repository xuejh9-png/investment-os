# Investment OS · macOS 桌面版（Gate 1）

把已经满意的 React 界面和现有的 Python 投资账本，做成一个**能双击打开的 Mac 应用**。

> **当前阶段：Gate 1（最小桌面闭环）**
> 用的是**隔离测试账本**，不是你的正式账本。正式账本的接入（备份 + 可回滚迁移）属于 Gate 2，需要你单独确认。

---

## 它是怎么拼起来的

```
           Finder / Dock 双击
                  │
        Investment OS.app
                  │  启动时自动
        ┌─────────┴──────────┐
   窗口（React 界面）      Python 服务（只读接口）
        │                      │
        └── 本机 127.0.0.1 ────┘
              + 每次启动随机口令
                       │
                    SQLite 账本
```

- **窗口**：Tauri 2（Rust）。负责开窗、图标、单实例、启动/关闭本地服务、写日志。
- **界面**：`frontend/` 里那套 React 界面，**一行没重做**，只是把数据来源从演示数据换成了本地服务。
- **本地服务**：`investment_os/api/`（Python）。**只读**——只有查询接口，没有任何能改账本的入口。
- **账本**：SQLite，原封不动复用 `investment_os/storage` 与 `investment_os/portfolio` 的算账逻辑。

### 安全边界（这是设计出来的，不是巧合）

| 措施 | 说明 |
|---|---|
| 只监听本机 | 服务只绑 `127.0.0.1`，外网和局域网都碰不到 |
| 每次启动换口令 | 每次开应用生成一串随机口令，请求必须带它；口令不写日志、不进网址 |
| 拒绝陌生来源 | 只有应用自己的窗口能调；伪装成别的网站会被拒 |
| 只有查询接口 | 没有写入、删除、下单接口 |
| 界面无系统权限 | 网页那层拿不到 shell / 文件权限，改不了你的电脑 |
| 演示价格隔离 | 演示/离线价格在**读取时就被丢掉**，永远不会当成真实价格显示 |

---

## 自己构建

前置：本机需要 Xcode 命令行工具、Node、Python 3.11+。Rust 由脚本按需处理。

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

一切都在这一个文件夹里，**不在 .app 内部**（所以升级/删掉 app 不会丢数据）：

```
~/Library/Application Support/com.investmentos.desktop/
├── data/investment_os.db     # 账本
├── logs/bridge.log           # 本地服务日志（排障先看这个）
└── backups/                  # 备份（Gate 2 使用）
```

## 卸载

把 `Investment OS.app`（或 `Applications` 里的）拖进废纸篓即可。**默认保留上面那个数据文件夹**——账本不会跟着被删。

需要连数据一起清掉时再手动删：

```bash
rm -rf ~/Library/Application\ Support/com.investmentos.desktop
```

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
