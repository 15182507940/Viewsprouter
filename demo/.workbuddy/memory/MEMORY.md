# 项目长期约定 · MiniWorkBuddy 信息茧房检测 Agent

> 2 人小组课程作业 ｜ 截止 2026-12-10 18:00 ｜ 需现场答辩并被个人追问核实贡献

## 已定案的关键决策

1. **抖音渠道 = 导入，不做自动采集**（2026-10-22 定案，经 4 轮论证）
   - 第三方工具 `DouyinDataReview`（`新增工具/`，勿删，仅本地演示用）
     内置 A-Bogus 签名伪造器（`nativeSignature.mjs`），**禁止复制其源码、禁止进分发物**。
   - 开放平台无个人观看历史接口；个人开发者仅能建"小玩法"，网站应用需企业资质。
   - 折中方案：`importers/douyin_page_capture.js` 页面内采集（不伪造签名，只读页面已收响应），
     作为**可选加分项**，主路径始终是导入。
2. **B站 = 自动采集**（SESSDATA），是"自动采集"能力的展示渠道。
3. **禁止使用 LangChain 等 Agent 编排框架**，plan-execute 主循环必须自研（提交红线）。
4. 技术栈：Python 内核 + 单个 C++ 统计引擎（subprocess + JSON）+ Flask/SSE + 原生前端。

## 统一记录格式（各渠道对齐用）

```
part, video_id, title, author, author_id, url, occurred_at, duration, category
```
`part` 取值：watch / like / favorite。时间在导入阶段统一为 `YYYY-MM-DD HH:MM:SS`（东八区）。

## 真实工程位置（重要！别只看 demo/）

**`demo/` 只是早期界面 MOCK（约 1100 行），真实工程在仓库根目录：**

```
信息破茧/
├── minibuddy/      ★主程序：app.py(1033行 Flask+SSE) + agent/(loop/planner/executor/memory/llm)
│                     + tools/(9个) + frontend/ + 8个test_*.py + self_check.py
├── cpp-engine/     main.cpp(168行) + engine.exe（已编译）
├── samples/        demo_cocoon.csv / demo_balanced.csv（各 180 条）
├── bilibili-extension/  Chrome 插件（MV3）
└── demo/           早期 MOCK，仅供参考
```
2026-10-22 实测：`python self_check.py` → **33/33 全通过**。git 65 条提交。

**教训（我自己犯过）：判断进度前必须先全仓库 `find`，只看一个子目录会得出完全相反的结论。**

## 进度基线（2026-10-22）

已完成：自研主循环、9 个工具、C++ 引擎、Flask+SSE 后端、三栏前端、B站采集（Cookie+插件）、
附件上传、多轮记忆、失败重试、危险操作二次确认。自检 33/33。

真正未闭环的：
- **抖音**：解析 JSON→CSV 这一步没接（方案早已定：14:24 记录）
- **B站 history API**：改 `max` 游标后未复验（影响现场演示）
- **提交物三缺**（任务书明文要求，评分项）：README 运行说明 / 测试用例表 / 分工说明
  → 分工说明只有用户自己能写，AI 代不了
- 文档里仍是「六维」，代码已改五维，待统一
- 换机双击 run.bat 未实测；答辩彩排未做

## 已完成的重要决策（别再重新讨论）

- **完播率已删除，六维→五维**（10-21 21:49 提交 9f1e447）。
  五维 = 视野广度(熵) / 内容多样(辛普森) / 作者多元(1-重复率) / 时段健康(1-深夜) / 收藏克制(1-收藏率)。
  只依赖 分类/作者/观看时间/是否收藏 —— 两个平台都能稳定拿到。**不要再提"完播率缺口"。**
- **抖音网页版无观看历史入口**，DOM/插件采集方案已判死（13:25）。
- **用户原话"真没人用电脑刷抖音"**（13:30）→ 网页端/PC 端采集方案一律作废。
  唯一路径：手机 App 官方导出包 → 传电脑 → 导入。演示用提前导好的包离线复现。
- **导入功能已做完**（13:58 提交 563ae8f）：`/api/import-records` + 前端接线 +
  UTF-8/GBK 自动解码 + 下载模板 + test_import.py。自检 33/33。

## 字段契约（接抖音/新数据源必须知道）

`tools/read_records.py` 要求 CSV 必须有 9 列，缺一列直接 fatal：
`title, platform, category, duration_sec, watched_sec, watched_at, liked, saved, finished`

抖音第三方工具导出 JSON（schemaVersion 2）字段：
`records.watch_history / liked_videos / favorite_videos`，每条含
`title / author / occurredAt / url / videoId / authorId / durationSeconds / topics / watchCompleted`。
注意：**liked_videos 811 条里 809 条 occurredAt 为空**，时间不可用，只能算兴趣广度/作者。
话题标签 386 个、Top20 只覆盖 26% → **不能直接当分类**，需映射 8 大类，否则熵虚高。
