"""回归：手动模式强制出报告 + 一句话范围解析（不前置拦截） + 可改范围重跑。"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("MOCK_MODE", "true")


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def _check_frontend(check):
    js = _read("frontend/app.js")
    check("同一句话解析范围", "function inferScope(t)" in js)
    check("识别近7/30/90天", "近7天" in js and "近30天" in js and "近90天" in js)
    check("识别抖音/B站", "抖音|douyin" in js and "B站|b站|哔哩|bilibili" in js)
    check("显式平台/范围也算检测诉求", "inf.explicitDays || inf.explicitPlat" in js)
    check("不再前置弹范围卡拦路",
          'pushCard("scope", { platform: plat, days: biliDays || 0, text: text })' not in js)
    check("只留轻量状态卡", 'kind === "scope-inline"' in js)
    check("完整卡只在点「改」时展开", 'pushCard("scope", { platform: p.platform, days: p.days' in js)
    check("范围偏好持久化", 'localStorage.setItem("vw_scope_days"' in js)
    check("运行中改范围完成后重跑", "pendingScopeChange" in js and "await runWithScope(c.text" in js)
    check("快捷问题带平台前缀", "用抖音数据：" in js and "用B站数据：" in js)
    check("force_report 传给后端", "force_report: scopeForceReport" in js)


def _check_style(check):
    print("\n[4] 样式")
    css = _read("frontend/style.css")
    check("范围卡选中态样式", ".ac-btn.ac-seg.on" in css)
    check("轻量状态条样式", ".ac-scope-inline" in css and ".ac-inline-scope" in css)
    check("平台切换样式", ".quick-plat-btn.on" in css)


def main():
    ok = 0
    fail = 0

    def check(name, cond):
        nonlocal ok, fail
        if cond:
            ok += 1
            print("  ✓ " + name)
        else:
            fail += 1
            print("  ✗ " + name)

    print("\n[1] 主循环 force_report 与 days")
    loop = _read("agent/loop.py")
    check("run() 接受 force_report 参数", "force_report=False" in loop)
    check("wants_report 纳入 force_report", "bool(force_report)" in loop)
    check("意图词表扩了自然说法", "盯着一类" in loop and "跳出来" in loop)
    check("回答长度不再死卡 3 行 80 字", "3 行以内、80 字左右" not in loop)
    check("采集 days 不再写死 0", "别一律写死 days=0" in loop)

    print("\n[2] 后端透传")
    app = _read("app.py")
    check("/api/task 读取 force_report", 'data.get("force_report")' in app)
    check("run_agent 签名带 force_report", "uid=\"\", force_report=False" in app)
    check("loop 调用传入 force_report", "force_report=force_report" in app)

    print("\n[3] 前端：范围即参数，一句话直接跑")
    # win7-compat 分支的前端是 IE11 重写版，没有「范围卡 / 快捷问题」这套 UI，
    # 这两节断言的是现代前端实现。按 index.html 是否加载 ie-polyfills 判断当前是哪个前端：
    # 是 IE11 版就明确跳过并说明原因，不让它伪装成失败；主线照旧全量校验。
    _ie11 = "ie-polyfills" in _read("frontend/index.html")
    if _ie11:
        print("  - 跳过：当前是 IE11 前端（无范围卡 UI，兼容版有意未实现）")
        print("  - 跳过：[4] 样式（同上，范围卡样式只在现代前端存在）")
    else:
        _check_frontend(check)
        _check_style(check)

    print("\n[5] 超时修复：工具内部走快模型")
    llm = _read("agent/llm.py")
    check("辅助模型常量存在", "AUX_LLM_MODEL" in app and "deepseek-flash" in app)
    check("检测走快模型/聊天走强模型", "DETECT_LLM_MODEL" in app and "CHAT_LLM_MODEL" in app)
    check("主循环按 force_report 选模型", "CHAT_LLM_MODEL if not force_report else DETECT_LLM_MODEL" in app)
    check("工具装配用 aux_llm", "build_tools(aux_llm" in app)
    check("辅助模型失败会退回主模型", "退回主模型" in app)
    check("推理模型超时放宽到 90s", "default_timeout = 90.0" in llm)
    check("超时可用环境变量覆盖", 'os.getenv("LLM_TIMEOUT"' in llm)

    print("\n[6] 第三方网关（北邮 key）模型白名单兼容")
    check("有 role_models 解析函数", "def role_models()" in app)
    check("非官方 base 统一用激活时选的模型", '"api.deepseek.com" not in base' in app)
    check("每次任务重新解析模型", "(DETECT_LLM_MODEL, CHAT_LLM_MODEL, AUX_LLM_MODEL," in app)
    check("key-info 暴露各角色模型", '"role_models": dict(zip(' in app)
    # 动态验证：模拟北邮网关配置，五个角色必须全部落在白名单模型上
    import app as mod
    old = {k: os.environ.get(k) for k in
           ("LLM_PROVIDER", "LLM_BASE_URL", "LLM_MODEL",
            "DETECT_LLM_MODEL", "CHAT_LLM_MODEL", "AUX_LLM_MODEL")}
    try:
        os.environ.update({
            "LLM_PROVIDER": "bupt",
            "LLM_BASE_URL": "https://myai.bupt.edu.cn/llm-gw/v1",
            "LLM_MODEL": "deepseek-v4-flash",
        })
        for k in ("DETECT_LLM_MODEL", "CHAT_LLM_MODEL", "AUX_LLM_MODEL"):
            os.environ.pop(k, None)
        got = mod.role_models()
        check("北邮 key 五个角色统一用白名单内的非推理模型",
              got == ("qwen3.8-27b",) * 5)
        check("第三方网关超时放宽到 240s", "default_timeout = 240.0" in llm)
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    print("\n[7] 报告对比度 + 辅助模型提速")
    vis = _read("tools/make_visuals.py")
    rep = _read("tools/make_report.py")
    check("浅底辅助字提到 #64748b", "--faint:#64748b" in vis)
    check("深色卡片保留亮灰变量", "--faint-dark:#94a3b8" in vis)
    check("深色区域四处改用 faint-dark", rep.count("color:var(--faint-dark)") >= 4)
    check("浅底硬编码灰也提亮", "#9aa4b2" not in rep and "#8a94a3" not in rep)
    check("标签不再是浅绿字浅绿底", "background:#10b98133" not in rep)
    check("辅助模型第三方网关 12s 降级", "aux_llm.timeout = min(aux_llm.timeout, 12.0)" in app)
    check("每次请求使用实例级 timeout", "timeout=self._req_timeout" in llm)
    check("请求级超时的 connect 单独压短", "connect=min(8.0" in llm)

    print("\n[8] 慢网关快速通道 + 报告可读性")
    check("存在固定流水线快速通道函数", "def _run_fast_track(" in app)
    check("快速通道只在第三方网关启用",
          '_is_third_party = "api.deepseek.com" not in' in app)
    check("快速通道要求 force_report 且数据就绪且非追问",
          "and bool(force_report)" in app and "and not need_collect" in app
          and "and not followup" in app)
    check("快速通道仍走 Executor 保留兜底", "result = exe.run(name, args" in app)
    check("快速通道复用主循环回调（产物卡/done）",
          "on_step(i, name, args, result, duration_ms)" in app
          and "on_done(\"检测报告已生成\"" in app)
    check("浅底绿字改深墨绿变量", "color:var(--teal-ink)" in rep and "--teal-ink:#0b6b5c" in vis)
    check("封面深色渐变底标题改浅色", ".hero h1{color:var(--on-dark-2)" in rep)
    check("绿底白字背景加深", "background:var(--teal-ink);color:#fff" in rep)
    check("浅灰底上的灰字加深", "background:#f1f5f9;color:#526071" in rep)

    print("\n[12] 2026-12-05 三处修复")
    # ① 报告章节分界与阅读定位
    check("章节条 CSS 与脚本常量存在", "SECTION_CSS" in rep and "SECTION_JS = r" in rep)
    check("章节序号徽标与第 N/M 节", "sec-no" in rep and "第 '+(i+1)+' / '+total+' 节" in rep)
    check("顶部固定目录 + 滚动高亮", "sec-nav" in rep and "a.classList.toggle('on'" in rep)
    check("章节增强不打印", "@media print" in rep and ".sec-nav{display:none!important}" in rep)
    check("章节脚本已注入 HTML", "{SECTION_JS}" in rep and '""" + SECTION_CSS' in rep)
    check("当前章节自动滚到导航正中", "function center(n, instant)" in rep
          and "nav.scrollTo({left:left" in rep and "center(cur, !!instant)" in rep)
    check("首尾章节也能居中（左右留白）", "sec-nav-pad" in rep
          and "pads[0].style.width" in rep and "pads[1].style.width" in rep)
    check("目录点击跳转后立即居中", "center(n, false)" in rep)
    check("窗口尺寸变化重算留白", "addEventListener('resize'" in rep)
    check("跳转标题不被固定导航遮挡", "scroll-margin-top:96px" in rep)
    # ② 多智能体第三卡不卡住
    check("评审员异常也发 done", '"note": "评审跳过"' in loop and "_emit_role(\"reviewer\", \"done\"" in loop)
    # 前端这两条与范围卡无关（IE11 版也已实现），所以单独取一次 js，不依赖 [3] 的跳过分支
    js = _read("frontend/app.js")
    check("前端任务收尾收敛角色状态", "function finish()" in js and "window.__vwAgentsFinish" in js)
    check("done/failed/error 均调用 finish", js.count("__vwAgentsFinish") >= 4)
    # ③ 插件池试跑注入真实依赖
    check("技能试跑注入默认数据路径", '"default_path": _chat_data_path({})' in app)
    check("技能试跑注入双采集器", '"collector": _make_agent_collector' in app
          and '"douyin_collector": _make_agent_douyin_collector' in app)
    check("缺依赖给人话提示", "缺少运行条件" in app)

    print("\n结果：%d 通过 / %d 失败" % (ok, fail))
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
