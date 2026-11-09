# Investment OS 2.0-dev｜开发与桌面技术验收

2026-11-09，负责人要求直接完成2.0开发与验证。开发和技术验收已完成，唯一桌面 `Investment OS.app` 已更新并打开；产品验收仍由负责人决定，未提前标为正式2.0。

## 构建身份与范围

- 开工基准：`desktop/gate1`，`1fe2d25c29740d3a8019c910c7d375f929234541`，工作区干净。
- 最终构建源码：`f9cd408355391d913a035e300b1a6f1edb19860b`。
- 构建时间：2026-11-09 10:42:59（上海；UTC 02:42:59）。交付提交包含随后生成的单文件前端与本记录，不能把交付提交误当编译时SHA。
- 产品显示 `2.0-dev`；前端/Tauri/Rust `2.0.0-dev.0`，Python等价版本 `2.0.0.dev0`。唯一版本源为 `pyproject.toml`，同步与检查工具为 `frontend/scripts/version.mjs`。
- 保留原页面名称、Linear侧栏、主题、布局、行情/市场/持仓/研究工具。量化导航与页面加载退出，历史深链转机会；历史源码/数据保留。
- 普通桌面市场刷新默认不执行或保存量化实验，仍构建市场状态和机会候选。显式实验函数能力保留，不虚构不存在的CLI命令。
- 未改账本业务数据、会计、schema、权限/CORS/口令、交易能力、依赖或技术框架。机会筛选和确认队列沿用上一轮实现，本轮在真实App补齐验证。

## 实际验证

| 验证 | 结果 |
|---|---|
| 主环境完整pytest + compileall | 141 passed，4 skipped；语法检查通过 |
| 桌面环境筛选/快照/接口/护栏专项 | 44 passed；覆盖主环境3个接口模块及1项护栏环境跳过 |
| 前端typecheck/test/build | 类型通过；41 passed；构建仍为index.html + evidence |
| 最终冻结服务 + 隔离账本 | 未鉴权401；鉴权健康版本正确、db_readable=true；snapshot 200 |
| 独立只读审查 | 两项P2均修复并复验；未发现P0/P1；独立43项Python、9项Node通过，构建标识小修另复验2项 |
| 桌面构建/签名/安装 | 真实Tauri .app构建；临时签名deep/strict通过；5个bundle文件与安装逐字节一致 |
| 原生勾选流转 | 机械选两只确认，研究从8到10；第三只未选未入；原工具可打开 |
| 原生持久性 | 完整退出后壳与服务均退出；重新打开真实App，仍为10只 |
| 重复与来源 | 重复确认仍为10，首次时间保留；首次理由/来源/参考价/数据日保留 |
| 停用入口 | 主导航无量化；原生搜索旧名称无结果；浏览器实际旧深链转机会 |
| 直接回归 | 原生市场状态正常、11条真实行情；浅/深色与默认1120×720窗口真实渲染 |
| 测试清理 | 两只软移出，原8只保留；确认历史保留，原研究卡与草稿不删 |
| 账本与进程 | integrity_check=ok；前后逻辑指纹相同；唯一主进程从桌面App运行 |

命令记录：

```sh
./.venv/bin/python -m pytest -q --basetemp=<本次隔离临时目录>
./.venv/bin/python -m compileall -q investment_os tests
./.venv-desktop/bin/python -m pytest -q tests/test_market_snapshot.py tests/test_value_scanner.py tests/test_value_scanner_api.py tests/test_company_api.py tests/test_desktop_quotes_api.py tests/test_demo_quote_guard.py::test_desktop_adapter_shares_the_single_guard --basetemp=<本次隔离临时目录>
npm --prefix frontend run typecheck
npm --prefix frontend run test
npm --prefix frontend run build
bash desktop/scripts/build-sidecar.sh
# 在desktop目录执行：npx --no-install tauri build --bundles app
codesign --force --deep --sign - "desktop/src-tauri/target/release/bundle/macos/Investment OS.app"
codesign --verify --deep --strict "desktop/src-tauri/target/release/bundle/macos/Investment OS.app"
node frontend/scripts/version.mjs --check
git diff --check
```

本机使用既有Node/npm运行时，未安装依赖。初次桌面专项文件名错误导致未运行，随后已用上表正确文件名重跑通过。首次类型检查发现Node声明依赖缺失，版本辅助改用现有mjs方式并通过全量检查。初次构建身份实机误报dirty：受控构建确认是Vite临时配置；已精确排除临时文件与派生产物，重新构建并实机确认无误报。构建默认未完成bundle签名，已执行上表临时签名并核验最终安装；不将签名前失败当成通过。

原生证据在本机 `artifacts/2.0-acceptance/`：12张PNG及相应AX文本，`installed-app.json`、`final-verification.json`、`pre-install.json`、`frozen-health.json`及构建/测试日志。含本机研究记录的证据已gitignore，不进入Git。最终App留在机会页，浅色主题恢复；临时浏览器和静态验证服务已关闭。

## 数据口径与真实限制

本轮实机可见：估值源5,579条，已上市主数据5,224，核对成交/价格5,216，同期归母/现金流5,204，排除363。两次原生筛选候选1,726与1,669，随盘中成交/换手变化；最后一轮无触发3,547，1,669+3,547=5,216。候选数量变化不是策略效果。

- 估值参考日2026-11-06；成交另有2026-11-09行情时点，界面分别披露。
- 北交所未覆盖；全市场法定总数UNKNOWN。证券主数据为2026-10-20，后续新增上市未核验则排除。
- 5,204只初筛财务覆盖来自公开供应商；原单公司PIT事实面板仍仅42只样本。不能混称全市场深研财务已接通，未覆盖明确显示未知。
- 公告事件/长期低迷、资产质量、关联交易未接通。未用旧G1 NO-GO历史绩效证明收益或买入价值。
- 公开源可能延迟、变更或失败；未知不补零。待研究队列是当前设备存储，不承诺云同步。
- 当前仅本机临时签名，未做Apple公证或对外分发；不交付本轮DMG，避免与正式App混淆。

## 备份、回滚与版本管理

工作台 `备份/investment-os-2.0-dev-before-20261109-103455/` 保留原App、完整应用数据、WebKit存储、SQLite一致性快照和manifest。备份完整性ok、正式账本前后逻辑指纹相同，原实验输出清单未变。

App回滚：先正常退出，再用上述备份中的 `Investment OS.app` 恢复桌面唯一入口；不新建并行App，不做数据库恢复/迁移。研究存储单独备份可供定位，本轮测试只软移出，不自动回写旧存储。

源码实现提交按时间顺序为 `844a82d`、`1cfd5a1`、`66e6cf2`、`f9cd408`；需要撤销时按新到旧使用git revert，并包括后续构建/交接提交。开工基准为上文1fe2d25，已有备份不清理。本轮仅本地提交，未推送、合并或对外发布。
