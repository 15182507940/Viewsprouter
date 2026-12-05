# Viewsprouter · 版本变更记录

本文件记录仓库各发布 tag 的变更。版本标签与 git tag 一一对应，可用
`git show <tag>` 查看该版本的完整提交。

当前代码基线：**v1.9**（`59bfe3c`）。
正式分发形态：**单文件 exe**（23 MB，`_exe_build/dist/Viewsprouter-单文件版.exe`），由 v1.9 源码构建，桌面副本为 `Viewsprouter.exe`。
目录版产物仍保留在 `_exe_build/out/Viewsprouter/`（42 MB / 145 文件），供开发调试与回滚使用，不再作为对外分发形态。产物溯源见 `_exe_build/BUILD-INFO.txt`。

---

## v2.0-win7ie — 2026-12-02 · Win7 + IE11 兼容版（内置浏览器）

目标机器只有 IE11：前端全量降级到 ES5，采集端不能再依赖「用户自己去 Edge 勾远程调试」。

- **前端 IE11 化**：`build_ie.py` 把 `ie_src/` 编译成 ES5（`const`/箭头函数 0 残留）、展开 CSS 变量与 `color-mix`、补 `gap`，产物写到 `minibuddy/frontend/`。
- **随包便携 Chromium（新增 `portable_browser.py`）**：Chromium snapshot `1098351`（最后支持 Win7 的版本），裁掉测试二进制/PDB/locales 后压成 `_browser/chrome.tar.xz`（约 78MB），首次运行解压到 `%LOCALAPPDATA%\Viewsprouter\_browser\`，`--user-data-dir` 指向同目录 `profile`（登录态留本机）。
- **采集链路改成三级**（`app.py::_bili_collect_raw` / `_douyin_collect_raw`）：① 内置浏览器（可扫码登录，唯一在 IE-only 机器上能完成登录的入口）→ ② 用户自己的 Edge/Chrome（CDP）→ ③ IE cookie 直连（`ie_cookie` + `bili_api` / `douyin_api`，DPAPI 解 HttpOnly）。
- **不再用示例数据顶替**：抖音采集失败只给「登录 / 重试」出口，`pushDataCard` / `showDataFallback` 里抖音的示例数据入口已删除；采不到就如实报错。
- **新增接口**：`POST /api/douyin/browser/open`（带 `platform=bilibili` 可打开 B站）、`GET /api/douyin/browser/status?platform=`、`/api/env-check` 增加 `builtin_browser` 与 `can_collect*`。
- **去掉死路文案**：抖音不再提示「在 IE 里登录」（IE11 打开抖音是白屏）；B站 在只有 IE 时也改走内置浏览器。
- **测试**：新增 `test_portable_browser.py`（路径解析 / 能被 `find_browsers` 看到 / 内置浏览器没登录时必须原样返回 `via=builtin`，B站 与抖音各一组）；全量 46 个测试通过。

## v1.9 — 2026-11-29 · 消除启动黑框

- 根因：启动时为检测并结束旧实例，同步调用 `netstat` / `tasklist` / `taskkill` 三个控制台命令，每次闪三个黑框；这三个命令阻塞执行，也是"启动慢"的同一来源。
- 修复：新增 `_CREATE_NO_WINDOW`（Windows 下 `0x08000000`），给 5 处子进程调用统一加 `creationflags`——启动时的端口探测/进程确认/结束旧实例、建桌面快捷方式、以及检测时调用 C++ 引擎。非 Windows 平台该值为 0，安全兼容。
- 实测：修复版 exe 启动 1.93 秒就绪、主页面 HTTP 200、数据可读、进程正常退出；桌面已替换为修复版。

## v1.8 — 2026-11-29 · 回滚预案

- 新增 `ROLLBACK.md`：覆盖两条回退路径——exe 分发包回退（关程序→保留当前版→拷入旧版→验证 key 和报告→记录）、源码回退（`git stash` + `git checkout -b rollback-v1.x`，不用 `git reset --hard`）。
- 关键事实：key 在 `%APPDATA%\Viewsprouter\key.env`、报告与采集数据在 `%LOCALAPPDATA%\Viewsprouter\workspace\`，均在包目录外，回退 exe 不丢用户数据；`build_exe.py` 每次打包自动归档旧版为 `out-prev-<时间戳>`。
- 实测：临时目录模拟回退 5 项全过；场景 B 用 `git archive` 只读验证可行。

## v1.7 — 2026-11-29 · 发布打包

- 新增 `CHANGELOG.md`（本文件），覆盖 v1.0~v1.6 的真实变更；早期 v1.0~v1.3 为补录标签、无独立记录，如实写明。
- 新增 `_exe_build/gen_checksums.py`（纯标准库）：`gen` 生成产物目录 `SHA256SUMS.txt`，`verify` 检测缺失/改动/新增；负面测试（改一个文件）能准确报出并退出码 1。

## v1.6 — 2026-11-29 · 质量门禁

- 新增 `check.py` / `check.bat`：一条命令串起三关质量检查（全量语法编译 → 硬编码密钥扫描 → 全量测试），任一关失败退出码非 0；`--quick` 可跳过耗时的全量测试。
- 修复 `test_range_filter.py` 的时间炸弹：原测试写死 `NOW = 1792908072`（2026-10-25），与实现使用的真实 `Date.now()` 相差 35 天导致必然失败；改为运行时动态计算，并显式传游标消除不确定性。
- 修复 `test_douyin_import.py` 的脆弱断言：原断言要求工具序列恰好 7 步，MOCK 模型偶尔重复调用 `make_report`（报告仍正常生成、流程仍走到 done）导致偶发失败；改为验证 6 个必要工具都出现过。
- 全量测试从"只跑 6 个脚本"扩展到自动发现全部 **41 项**（39 Python + 2 JS），本次修复后 41/41 通过。
- 产品代码零改动；上述两项均为测试自身缺陷，由全量门禁暴露。

## v1.5 — 2026-11-29 · 可复现构建

- 新增仓库根目录 `build.py`：一条命令从干净仓库产出可运行 exe——建隔离 venv → 按 `requirements.lock.txt` 装依赖 → 编译 C++ 引擎 → 补样例数据 → 调 `build_exe.py` 打包 → 写 `BUILD-INFO.txt`（版本/commit/构建时间/依赖版本）。
- 新增 `VP_BUILD_CLEAN=1` 开关：`build.py` 调用时跳过"同步到本机副本根目录"，断开打包脚本对特定机器的路径耦合；原有双击打包行为不变。
- `build_exe.py` / `build_onefile.py` 配合上述开关；`.gitignore` 增加 `BUILD-INFO.txt`。
- 实测：完整构建耗时约 192 秒，产物 145 文件 / 40.8 MB，安全校验通过（无 `.env` / `key.env` / 个人缓存）。

## v1.4 — 2026-11-29 · 发布基线冻结

此 tag 包含 v1.3 以来的全部功能开发，并在此冻结基线：

- **测试入口重构**：`test_all.py` 从写死 6 个脚本改为自动扫描全部测试文件（此前新增的测试从未被跑到）。
- **MOCK 模式稳定化**：不再错误重试、不弹抖音浏览器；台账"在线时间"口径统一为"最近启动时间"。
- **依赖锁定**：新增 `minibuddy/requirements.lock.txt`，`==` 精确固定 flask 3.1.3 / openai 3.35.1 / requests 2.34.2 / python-dotenv 1.2.4（Python 3.14 实测）。
- v1.3 以来的主要功能开发（按时间倒序）：
  - 对话按意图决定是否出报告，闲聊不再强跑检测流水线；返回/切视图不收起报告；报告卡贴对话最下面并自动打开预览；构建戳改用 exe 落盘时间。
  - 测试反馈授权闭环 + 管理接口鉴权/审计 + 左栏三入口拆分；对话模式回落最近检测结果。
  - 云端团队测试台账：集成分发网关 sharecode、管理员移除接口、探测超时、`gen_config.py`、config.json 兜底与发布说明、凭据排除；云端只收昵称/版本/报告数/在线时间，拒收观看记录与报告内容。
  - 首页禁缓存 + 顶栏构建版本徽标 + `/api/build-info` 自证接口；本地管理页 `/admin`；使用者管理与按人数据隔离。
  - 报告个性化 + 双平台采集 + 历次档案 + 资源反馈；对话式 Agent 改造 + 破茧优先资源池；Agent 化首页/左栏 + Skill 插件库 + 多智能体协作 + 多模型分工。
  - 性能：双击启动 5.9s → 冷启 1.9s / 热启 0.43s；工作区迁出临时目录；抓取测试离线化。

## v1.3 — 2026-11-12 · 补录

早期版本补录标签，无单独变更记录。对应提交 `beab28b`。

## v1.2 — 2026-11-12 · 补录

早期版本补录标签，无单独变更记录。对应提交 `fe245ee`。

## v1.1 — 2026-11-12 · 补录

早期版本补录标签，无单独变更记录。对应提交 `0d688dd`。

## v1.0 — 2026-11-12 · 补录

早期版本补录标签，无单独变更记录。对应提交 `6dfd182`。

---

## 分发包内容（正式分发形态：单文件 exe）

只发**一个文件**：`Viewsprouter.exe`（约 23 MB，单文件版打包产物）。新用户放到桌面双击即可，无需解压、无需找文件夹、不依赖任何外部目录。

| 形态 | 位置 | 用途 |
|---|---|---|
| 单文件 exe（对外分发） | `_exe_build/dist/Viewsprouter-单文件版.exe` | 正式分发，23 MB，双击即开 |
| 目录版（开发/回滚） | `_exe_build/out/Viewsprouter/`（42 MB / 145 文件） | 调试与回滚，不再对外发 |
| 源说明书 | `START-HERE.txt`（仓库根目录） | 给使用者的启动、钥匙、隐私与清理说明 |

说明：

- 本程序**不带任何 API key**。首次打开按锁死弹窗填自己的 DeepSeek key，保存在 `%APPDATA%\Viewsprouter\key.env`，不随分发包外传。
- 未签名 exe 首次运行可能被 Windows SmartScreen 拦一次，点「更多信息」→「仍要运行」。这不是故障。
- 用户数据（key、报告、采集数据）全部在 `%APPDATA%` / `%LOCALAPPDATA%`，不在 exe 旁边；换版本、删 exe 都不丢数据。
- 启动后没有黑窗口是正常的——程序静默运行，日志在 `%LOCALAPPDATA%\Viewsprouter\exe\logs\backend.log`。
- 源码目录的 `README-运行说明.md` 面向开发者/答辩，不随分发；使用者说明看 `START-HERE.txt`。
- 重新构建单文件版：`_exe_build\.venv\Scripts\python.exe _exe_build/build_onefile.py`（需现成的 venv 与 Python 3.14）；目录版用 `py -3.14 build.py`。详见各自脚本顶部说明。

## 校验产物

```bash
# 生成校验和（构建或拷贝产物后）
py -3.14 _exe_build/gen_checksums.py

# 验证产物是否被改动
py -3.14 _exe_build/gen_checksums.py verify
```
