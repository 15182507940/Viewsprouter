# 手机端 APK 技术设计 · Viewsprouter-Mobile

## 1. 文档信息

| 项 | 内容 |
|---|---|
| 文档类型 | TDD（技术设计文档，含 HLD + LLD） |
| 主题 | 将 Viewsprouter（信息破茧）桌面 Web 版移植为 Android 手机端 APK |
| 版本 | v0.1（评审稿） |
| 状态 | 待评审 |
| 关联代码 | `minibuddy/`（Flask 后端）、`minibuddy/frontend/`（Web 前端）、`cpp-engine/`（指标引擎）、`build.py`（Windows 打包） |
| 目标产物 | `Viewsprouter-Mobile.apk`（全离线、不依赖电脑，跑通「智能体对话 → 自动采集观看记录 → 出体检报告」主链路） |

## 2. 背景与目标

### 2.1 背景

现有产品是一套 **本地 Web 应用**：

- 后端 `minibuddy/app.py` 为 Flask 服务，监听 `127.0.0.1:8000`（`app.py:4375 app.run(host="127.0.0.1", ...)`），通过 SSE 推送任务进度。
- 前端 `minibuddy/frontend/` 为单页 Web（`index.html` + `app.js` 约 4869 行 + `style.css` 约 3690 行），前端所有请求走相对路径（`app.js:8 const API = ""`），与后端同源。
- 指标计算由 C++ 引擎 `cpp-engine/engine.exe`（Windows PE，静态链接）完成，Python 侧以 `subprocess` 通过 stdin 喂 CSV、stdout 读 JSON（`minibuddy/tools/compute_metrics.py:149`）。
- 观看记录采集通过 **CDP 连接本机 Edge/Chrome 的远程调试端口**读取（`minibuddy/douyin_live.py`、`minibuddy/bili_live.py`、`minibuddy/douyin_login.py`）。
- 大模型调用走 OpenAI 兼容 SDK（`minibuddy/agent/llm.py`），默认 DeepSeek。
- 分发形态为 PyInstaller onefile 的 Windows exe（`build.py`）。

### 2.2 目标

在不依赖电脑、可离线使用的前提下，产出一个 Android APK，保留核心主链路，并对移动端做交互适配。

### 2.3 非目标（本期不做）

- 云端部署、多设备同步。
- 团队测试台账、多使用者切换、技能/工具配置、专家/多角色配置、手动三栏模式、本地管理页。
- iOS 版本。
- 与桌面版功能完全对等。

## 3. 范围

| 保留（主链路） | 移除/不做 |
|---|---|
| 智能体对话（`/api/chat/stream`、`/api/stream/<task_id>` SSE） | 团队测试台账 `cloud_team` 及各 `api/team/*` 路由 |
| 自动采集 B站/抖音观看记录 | 多使用者切换、隔离（`/api/users`、`/api/admin/users`） |
| 导入记录兜底（`douyin_import.py`） | 技能·工具配置面板（`/api/skills*`） |
| 五维指标计算 + 报告生成 + 下载 | 专家/多智能体角色配置 UI |
| 钥匙填写与真实激活（简化版） | 手动模式 `?mode=classic`、三栏布局 |
| 报告文件卡预览 | 管理页 `/admin*`、`/api/admin/*` |
| B站/抖音 WebView 登录与抓接口 | 桌面快捷方式、`boot.py` 启动器、自动开浏览器 |

## 4. 总体架构

### 4.1 分层

    ┌────────────────────────────────────────────────────────────┐
    │  Android 应用进程（单 APK）                                  │
    │                                                            │
    │  ┌──────────────┐   HTTP(127.0.0.1)   ┌──────────────────┐  │
    │  │ WebView (UI) │ ───────────────────▶│ Python(Chaquo)   │  │
    │  │ 移动前端      │ ◀─── SSE 事件 ─────│ Flask 后端(裁剪)  │  │
    │  └──────┬───────┘                     │  agent/ tools/   │  │
    │         │ JS Bridge                    └────────┬─────────┘  │
    │         ▼                                       │ subprocess │
    │  ┌──────────────┐   复用采集 JS        ┌────────▼─────────┐  │
    │  │ 采集 WebView  │──evaluateJavascript─▶│ engine(arm64)    │  │
    │  │ (B站/抖音)    │◀──records JSON──────│ NDK 重编         │  │
    │  └──────────────┘                      └──────────────────┘  │
    └────────────────────────────────────────────────────────────┘
                   │ HTTPS
                   ▼
            DeepSeek / B站 / 抖音 公开接口

### 4.2 关键设计原则

1. **最大化复用**：后端业务逻辑（`agent/`、`tools/`、`douyin_import.py`）保持不变；前端 API 契约不变。
2. **最小侵入**：桌面版代码路径不破坏。手机端通过「新增精简入口 + 开关」实现，避免大改 4379 行的 `app.py`。
3. **重依赖替换**：仅对无法在 Android 轻量运行的依赖（`openai`/`pydantic`、Windows 专属路径、CDP）做等价替换。

## 5. 技术选型与理由

| 层 | 选型 | 备选 | 理由 |
|---|---|---|---|
| App 外壳 | 原生 Android（Kotlin，单 Activity + 多 WebView） | Capacitor / Flutter | WebView 抓取与 Chaquo 调用在原生层最可控；Capacitor 仍需 Python 运行时 |
| Python 运行时 | Chaquo Python（内嵌 CPython） | BeeWare/Toga、Kivy/p4a | Chaquo 可内嵌 CPython 并复用现有 Flask 代码且与 WebView 架构贴合；Toga/Kivy 需要重写 UI |
| 后端 | 现有 Flask 裁剪版 | 重写为 Kotlin | 业务逻辑庞大，重写成本高 |
| 前端 | 新做轻量移动前端（H5） | 改造桌面 app.js | 桌面前端 4869 行含大量已裁剪功能，改造风险高于新写 |
| 采集 | App 内 WebView + JS 注入 | CDP、官方开放平台 | 手机无桌面浏览器远程调试；WebView 可复用现有采集 JS |
| 指标引擎 | NDK 交叉编译 `main.cpp` → arm64 | 用 Kotlin 重写引擎 | main.cpp 纯计算、无平台依赖，重编最省事、结果口径一致 |

### 5.1 Chaquo 版本约束（重要）

- Chaquo 内嵌的 CPython 版本通常为 **3.8 ~ 3.11**，低于桌面版使用的 3.14。`flask==3.1.3`（要求 Python ≥ 3.9）可装；但 `openai` 依赖 `pydantic v2`（含 native `pydantic-core`），在 Chaquo/arm64 上 pip 可能无可用 wheel 而编译失败。
- **对策**：手机端去掉 `openai` SDK 依赖，改为用 `requests` 直接调用 OpenAI 兼容的 `/chat/completions` 接口（见 8.4）。`flask`/`requests`/`python-dotenv` 均为纯 Python，可正常安装。
- Chaquo Community 版授权：对开源/GPL 友好，闭源商用需确认授权；会增大 APK 体积（Python 运行时 + 依赖，数十 MB）。

## 6. 模块分解与改造清单

| 现有模块 | 手机端处理 | 改动量 |
|---|---|---|
| `minibuddy/app.py` | 新增 `mobile_app.py`（或在 `main()` 加 `--mobile` 开关），只注册保留路由；复用其下的业务函数 | 中 |
| `minibuddy/agent/llm.py` | 新增 requests 直连实现，替换 `openai` SDK（开关 `MOBILE_LLM=1`） | 中 |
| `minibuddy/frontend/*` | 新增 `minibuddy/frontend/mobile/`（`index.html`+`mobile.js`+`mobile.css`），复用后端 API | 新写，中 |
| `minibuddy/bili_live.py` / `douyin_live.py` | 抽出 `BrowserBridge` 接口；桌面实现走 CDP，手机实现走 WebView；解析/JS 逻辑复用 | 中 |
| `minibuddy/douyin_login.py` | 手机端登录改由采集 WebView 承担，本文件手机端不启用 | 低（旁路） |
| `minibuddy/douyin_import.py` | 直接复用（原始 JSON → 9 列 CSV 归一化） | 无 |
| `minibuddy/tools/compute_metrics.py` | 引擎路径改指向 APK 内置 arm64 可执行（注入 `ENGINE` 路径） | 低 |
| `cpp-engine/main.cpp` | NDK 交叉编译为 arm64 可执行，随 APK 打包 | 低 |
| `minibuddy/runtime_paths.py` | 通过 `MINIBUDDY_WORKSPACE` 等环境变量指向 App 私有目录 | 低（已支持覆盖） |
| `build.py`（PyInstaller） | 手机端不用；另建 Gradle 工程 | 保留桌面用途 |

## 7. App 原生层设计（Kotlin）

### 7.1 组件

- `MainActivity`：承载主 WebView（UI），启动 Chaquo Python 并加载 `http://127.0.0.1:<port>/mobile/`。
- `PythonRuntime`：初始化 Chaquo，注入环境变量（`PORT`、`MINIBUDDY_WORKSPACE`、`VIEWSPROUTER_NO_BROWSER=1`、`MOBILE_LLM=1`、`ENGINE=<内置引擎路径>`），在子线程启动 Flask `app.run`。
- `CollectWebViewActivity`：采集专用 WebView（前台展示，供登录与进度），复用采集 JS。
- `JsBridge`：通过 `addJavascriptInterface` 暴露 `window.__vwBridge.collect(platform)`、`window.__vwBridge.ingest(platform, json)` 等给主 UI。
- `EngineInstaller`：首次启动把 `assets/engine/engine`（arm64）复制到私有目录并 `setExecutable(true)`。

### 7.2 端口分配

- 启动时选取一段空闲端口（如 8000~8100 试连），写入 `PORT` 环境变量，再加载 WebView 到该端口，避免占用冲突。

### 7.3 生命周期

- 应用进后台不强制退出 Python；进程被回收时随进程结束。
- 首启需解压 Python 运行时与依赖（Chaquo 内置），做启动计时优化（预置解压、延迟加载工具模块，参考桌面 `app.py` 的按需 import 思路）。

### 7.4 权限（AndroidManifest）

- `INTERNET`（访问 DeepSeek / B站 / 抖音）。
- `usesCleartextTraffic=true` 或 network-security-config 放行 `127.0.0.1`（WebView 访问本地 Flask）。
- 文件读写走 App 私有目录，免 `MANAGE_EXTERNAL_STORAGE`；导入记录用 SAF（`ACTION_OPEN_DOCUMENT`）选择文件。

## 8. Python 后端裁剪设计

### 8.1 路由保留 / 裁剪

保留（约 20 条）：

    保留：/api/ai-status, /api/activate-key, /api/reload-key, /api/key-info, /api/llm-providers,
          /api/confirm, /api/chat/confirm, /api/task, /api/agent/session, /api/stream/<id>,
          /api/chat, /api/chat/stream, /api/artifact/<f>, /api/report/<rid>.docx,
          /api/bilibili/live/collect(改造), /api/douyin/*(改造), /api/collect/progress,
          /api/reports, /api/data-status, /api/report/<rid>(删除), /api/cleanup,
          /, /mobile/

裁剪：/api/skills*, /api/admin/*, /api/users, /api/admin/users*, /api/team/*,
      /admin*, /api/shortcut*, /api/auto-discover, /api/focus, /api/build-info

实现方式：新建 `mobile_app.py`，`from app import app, ...` 复用底层，然后在注册前通过一个 `MOBILE=1` 开关让被裁路由不挂载（或在 `mobile_app` 中用一个全新 Flask 实例，仅 `add_url_rule` 保留路由并绑定到 `app` 中现有处理函数）。

### 8.2 启动入口

- 复用 `app.py:4337 main()` 的 Flask 实例与业务函数；手机端入口改为 `mobile_run()`：
  - 读取 `PORT`（由 Kotlin 注入）。
  - **不**启动 `_open_browser_when_ready`（已有 `VIEWSPROUTER_NO_BROWSER=1` 开关，`app.py:4373`）。
  - `app.run(host="127.0.0.1", port=port, threaded=True)`。
  - 关闭 `/api/shutdown`、`_exit_watchdog` 这类桌面进程管理（手机端无意义），或保留但无副作用。

### 8.3 钥匙

- 现有钥匙文件路径基于 `%APPDATA%`（`app.py:51 _key_file()`），Android 无该变量。手机端改为 `MINIBUDDY_KEY_FILE`（指向 App 私有目录 `filesDir/key.env`）环境变量覆盖。
- 保留「填 key → `/api/activate-key` 真实调 `/models` 验证 → 写文件解锁」的语义，与桌面一致（`index.html:14` 的锁死弹窗逻辑可简化后复用）。

### 8.4 LLM 调用去 openai 化（关键改造）

- 现状：`agent/llm.py` 使用 `openai` SDK（依赖 pydantic v2 native 扩展，Chaquo/arm64 安装风险高）。
- 改造：新增 `agent/llm_http.py`，用 `requests.post(base + "/chat/completions", headers={Authorization}, json={model, messages, stream})` 实现 `chat()` 与流式 `chat_stream()`，保持与现有 `llm.py` 相同的返回契约（含 `reasoning_content` 处理）。通过 `MOBILE_LLM=1` 切换。
- 保留多服务商配置（`LLM_PROVIDERS`，`app.py:64`），只替换传输层。

## 9. 前端移动端设计

### 9.1 策略

不改造桌面 `app.js`（4869 行、含大量已裁功能），而是新建 `minibuddy/frontend/mobile/`：

    mobile/
      index.html      单个对话页（含钥匙锁死弹窗、采集入口、报告区）
      mobile.js       对话（SSE）、采集触发、报告预览、钥匙激活
      mobile.css      移动端样式（窄屏单列、触控目标 ≥44px、安全区适配）

### 9.2 API 契约

完全复用后端接口（相对路径）。示例：

| 场景 | 接口 |
|---|---|
| 查钥匙状态 | `GET /api/ai-status` |
| 激活钥匙 | `POST /api/activate-key` |
| 发起对话/检测 | `POST /api/chat/stream`（SSE）或 `POST /api/task` + `GET /api/stream/<id>` |
| 取报告列表 | `GET /api/reports?session_id=` |
| 预览报告 | `GET /api/artifact/<rid>.html` |
| 下载 Word | `GET /api/report/<rid>.docx` |
| 采集触发（经 JsBridge） | `window.__vwBridge.collect('bili'|'douyin')` |

### 9.3 移动端适配要点

- 单列纵向布局：对话流 → 步骤折叠 → 文件卡 → 报告预览（全屏浮层），替代桌面三栏。
- 视口与安全区：`viewport-fit=cover` + `env(safe-area-inset-*)`。
- SSE：`EventSource` 在 Android WebView 支持；对 `text/event-stream` 的分块更新做节流渲染。
- 触控：按钮/卡片最小 44×44dp；长按替代右键菜单。
- 离线可达性：静态资源由本地 Flask 提供，无需外网。

## 10. 数据采集设计（WebView 抓接口）

### 10.1 核心思路

现有采集真正干活的是「在页面里 fetch 接口」的 JS（`bili_live.py:26 _NAV_JS`、`bili_live.py:41 _PAGE_JS`、`douyin_live.py` 的 `COLLECT_JS`/`NORMALIZE_JS`）。这些 JS 不依赖 CDP 本身，只依赖「在某浏览器页面里执行」。手机端把执行宿主从「CDP 连桌面 Edge」改为「App 内采集 WebView `evaluateJavascript`」，**JS 与解析逻辑原样复用**。

### 10.2 采集编排（Kotlin 主导）

采用「采集由 Kotlin 层主导、结果回灌 Python」：

| 步骤 | 执行方 | 动作 |
|---|---|---|
| 1 | 主 UI(WebView) | 用户点「采集B站/抖音」→ JS 调 `__vwBridge.collect(platform)` |
| 2 | Kotlin | 打开 `CollectWebViewActivity`，加载 bilibili.com 或 douyin.com |
| 3 | 采集 WebView | 若未登录，展示登录页/扫码；登录态留在 WebView CookieStore |
| 4 | Kotlin | `evaluateJavascript` 执行复用的采集 JS（B站历史接口 / 抖音接口），得到 records JSON |
| 5 | Kotlin | 通过 Chaquo 调 Python `ingest_raw(platform, json)` |
| 6 | Python | 复用 `douyin_import.py` 归一化 → 写 9 列 CSV → 注册样本，返回 `path/count` |
| 7 | Python | 后续沿用 `read_records → compute_metrics → make_report` 链路 |

### 10.3 与桌面实现的接口抽象

新增 `BrowserBridge`（Python 侧接口，手机端实现为「回调 Kotlin」；桌面端实现为现有 CDP 逻辑）：

    桌面：BrowserBridge.eval_js(page_js)  → CDP 在用户 Edge 执行
    手机：BrowserBridge.eval_js(page_js)  → Chaquo 反向调 Kotlin WebView.evaluateJavascript

注：Chaquo 支持 Python 调 Java/Kotlin 静态方法（`android` 模块），据此实现反向往返。若往返成本高，可简化为「Kotlin 直接拿到 JSON 后调 Python 落盘」，跳过通用 Bridge。

### 10.4 兜底

- 保留「导入记录」：SAF 选文件 → `douyin_import.py` 归一化。覆盖 WebView 抓取被风控拦截的场景（README 已标注此兜底语义）。

### 10.5 合规与风控

- 采集仅在用户主动操作、用户本人登录态下进行，只读、不外发；与桌面版安全边界声明保持一致（`douyin_live.py:15` 安全边界）。
- 移动端 H5 接口与桌面可能不同，需在阶段 3 实测 B站/抖音移动页面接口可用性。

## 11. C++ 引擎移植

### 11.1 编译

- 用 Android NDK 把 `cpp-engine/main.cpp` 编译为 arm64 可执行：

    $NDK/toolchains/llvm/prebuilt/windows-x86_64/bin/aarch64-linux-android<API>-clang++ \
        -O2 -std=c++17 -static-libstdc++ main.cpp -o engine

### 11.2 打包与执行

- 把 `engine` 放入 `app/src/main/assets/engine/engine`（或 `jniLibs` 以规避部分 noexec 限制）。
- 首启由 `EngineInstaller` 复制到 `context.filesDir/engine`，`setExecutable(true)`。
- Python 侧 `compute_metrics.py` 通过注入 `ENGINE` 环境变量/参数指向该路径，`subprocess.run([engine], stdin=...)`。
- **W^X 风险**：Android 10+ 对 App 私有目录执行原生二进制有限制，阶段 4 实测；若受限，改用 `jniLibs`（`.so` 作为 native lib 可执行）或 `System.load` + JNI 封装。

### 11.3 口径一致性

- 保持与桌面同一份 `main.cpp` 源码，确保五维指标结果口径一致（桌面已有反向验证 `self_check.py:5`）。

## 12. 路径、存储与权限适配

| 项 | 桌面 | 手机端 |
|---|---|---|
| 工作区 | `%LOCALAPPDATA%\Viewsprouter\workspace` | `context.filesDir/workspace`（经 `MINIBUDDY_WORKSPACE` 注入，`runtime_paths.py:66` 已支持） |
| 钥匙 | `%APPDATA%\Viewsprouter\key.env` | `filesDir/key.env`（经 `MINIBUDDY_KEY_FILE` 注入） |
| 引擎 | `cpp-engine/engine.exe` | `filesDir/engine`（assets 复制） |
| 前端静态 | 源码/exe 包内 | Chaquo 内置的 `frontend/mobile` |
| 日志 | `%LOCALAPPDATA%\...\logs` | `filesDir/logs` |
| 导入文件 | 本地文件对话框 | SAF `ACTION_OPEN_DOCUMENT` |

## 13. 接口定义

### 13.1 前端 ↔ 后端（HTTP，同源 127.0.0.1）

沿用现有契约（第 9.2 节），无破坏性变更。移动前端只用保留路由。

### 13.2 Kotlin ↔ Python（Chaquo）

| 函数 | 方向 | 说明 |
|---|---|---|
| `mobile_run(port)` | Kotlin→Py | 启动 Flask 服务 |
| `ingest_raw(platform, json)` | Kotlin→Py | 原始采集 JSON → 归一化落 CSV，返回 path/count |
| `get_collect_js(platform)` | Kotlin→Py | 返回该平台采集 JS 字符串（供 evaluateJavascript） |
| `python_status()` | Kotlin→Py | 返回服务就绪/端口/引擎状态 |

### 13.3 主 UI WebView ↔ Kotlin（JsBridge）

| 方法 | 说明 |
|---|---|
| `__vwBridge.collect(platform)` | 触发采集，回调 `onCollectDone(ok, path, count, err)` |
| `__vwBridge.pickImportFile()` | 打开 SAF 选文件，回调 `onImportDone(ok, path, count)` |
| `__vwBridge.platform()` | 返回 `android`，供前端做移动端条件渲染 |

## 14. 关键时序

### 14.1 冷启动

    用户点图标
      → MainActivity.onCreate
      → PythonRuntime 初始化 Chaquo（解压运行时，首次较慢）
      → 选空闲端口，注入 env
      → 子线程 app.run(127.0.0.1:port)
      → 轮询 /api/ping 就绪
      → 主 WebView.loadUrl(http://127.0.0.1:port/mobile/)
      → mobile.js 查 /api/ai-status
          ├ 无 key → 显示锁死弹窗（填 key → /api/activate-key 验证解锁）
          └ 有 key → 进入对话

### 14.2 对话出报告

    用户在 mobile.js 输入一句话 → POST /api/chat/stream
      → 后端 agent 循环：判断缺数据 → 调 collect 工具
      → 若缺数据：前端收到「去采集」事件 → __vwBridge.collect(platform)
      → 采集完成 → ingest_raw → CSV
      → 后端 read_records → compute_metrics(engine) → make_report
      → SSE 推送「报告文件卡」 → 前端点击 → GET /api/artifact/<rid>.html 预览

### 14.3 采集（详见第 10.2 节）

## 15. 构建与打包

### 15.1 工程结构

    Viewsprouter-Mobile/           (Android Gradle 工程，建议置于仓库 mobile/ 子目录)
      settings.gradle
      build.gradle
      app/
        build.gradle               (apply com.chaquo.python)
        src/main/AndroidManifest.xml
        src/main/java/.../MainActivity.kt, PythonRuntime.kt, CollectWebViewActivity.kt, JsBridge.kt
        src/main/assets/engine/engine      (arm64 可执行)
        src/main/python/           (符号链接或复制 minibuddy/ 裁剪版)
        src/main/res/              (图标、布局)
      gradle/wrapper/

### 15.2 Chaquo 配置要点

- `abiFilters "arm64-v8a"`（可选加 `armeabi-v7a`）。
- `pip { install "flask"; install "requests"; install "python-dotenv" }`（**不装 openai/pydantic**）。
- 指定 `pyc` 与 buildPython 版本（Chaquo 支持的 CPython，如 3.11）。

### 15.3 签名

- 开发阶段用 debug 签名装机验证；发布用 `release` keystore 签名（口令不入库）。

### 15.4 工具链前置（阶段 0，已获授权自动安装）

| 组件 | 版本建议 | 用途 |
|---|---|---|
| JDK | 17 | Gradle/AGP 运行 |
| Android SDK | Build-Tools 34、Platform-Tools、Platform android-34 | 编译与 adb 部署 |
| NDK | r26+ | 交叉编译引擎 |
| Gradle | 8.x（或用 wrapper） | 构建 |

安装方式（Windows，具体以实际网络为准）：通过 `winget`/官方安装包装 JDK 与 cmdline-tools，再用 `sdkmanager "platform-tools" "build-tools;34.0.0" "platforms;android-34" "ndk;26.1.10909125"` 补齐。

## 16. 分阶段计划与里程碑

| 阶段 | 内容 | 产出 / 验收 |
|---|---|---|
| 0 工具链 | 安装 JDK/SDK/NDK/Gradle，建 Gradle 工程骨架 | `./gradlew assembleDebug` 能出国标空壳 APK |
| 1 骨架 | MainActivity + WebView + Chaquo 启动 Flask「hello」页 | 手机 WebView 访问 `127.0.0.1` 出页面（验证最大技术风险） |
| 2 主链路 | 接通对话 + 报告（钥匙、LLM HTTP 化、报告生成） | 文本对话可跑、报告文件卡可预览（无需采集） |
| 3 采集 | 采集 WebView 登录 + JS 抓 B站/抖音 + ingest | 真机采到记录并落 CSV |
| 4 引擎 | NDK 重编 arm64，接入 compute_metrics | 五维指标数值与桌面一致 |
| 5 适配 | 移动 UI 打磨、安全区、触控、导入兜底 | 全链路真机顺畅 |
| 6 打包 | release 签名、体积/启动优化 | 可分发 APK |

## 17. 风险与对策

| 风险 | 影响 | 对策 |
|---|---|---|
| Chaquo CPython 版本 < 3.14 | 依赖需重装 | 锁定可装版本；纯 Python 依赖优先 |
| openai/pydantic native 装不上 | LLM 调用失败 | 去 openai，改 requests 直连（8.4） |
| WebView 抓接口被风控/接口变更 | 采集失败 | 保留导入兜底；阶段 3 实测并适配移动端接口 |
| Android 私有目录执行原生二进制受限 | 引擎跑不起来 | `jniLibs` 方式或 JNI 封装（11.2） |
| WebView `127.0.0.1` 明文被拦 | 页面打不开 | `usesCleartextTraffic` / network-security-config |
| 首次启动慢（Python 解压） | 体验差 | 预置解压、延迟加载、启动动画 |
| APK 体积大 | 分发受限 | 单 ABI arm64-v8a、裁剪依赖 |
| Chaquo 授权 | 商用合规 | 确认项目授权形态再发布 |

## 18. 验收标准

1. 真机安装 APK 后，无电脑依赖，冷启动进入对话页。
2. 填入 DeepSeek key 能真实验证并解锁。
3. 一句话可触发检测；本机无记录时能引导采集并可完成采集（或导入）。
4. 能生成报告并在手机端预览/下载。
5. 五维指标结果与桌面同源引擎一致。
6. 被裁功能（团队/使用者/技能/专家/管理页）在手机端不出现且不影响主链路。
7. 关键异常有友好提示（无网络、无 key、采集失败、引擎缺失）。

## 19. 待确认事项（TBD）

- `[TBD: Chaquo 许可与 CPython 具体版本]`：需在阶段 1 锁定可稳定安装依赖的版本组合。
- `[TBD: B站/抖音移动端 H5 接口可用性]`：阶段 3 实测后回填具体接口与风控策略。
- `[TBD: 目标最低 Android 版本]`：建议 minSdk 24（Android 7.0），maxSdk 不限。
- `[TBD: 发布渠道与签名主体]`：决定 release 签名归属。