# -*- coding: utf-8 -*-
"""固化两条界面行为：
   ① 产物卡永远贴在对话流最下面（不被「检测完成」等后续文字挤到中间）；
   ② 报告生成后自动打开右栏预览，不用用户再点产物卡。
   纯源码断言，不启浏览器，避免打包环境缺依赖。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
JS = os.path.join(HERE, "..", "frontend", "app.js")
with open(JS, encoding="utf-8") as f:
    src = f.read()

PASS = [0]
FAIL = []


def check(name, cond, detail=""):
    if cond:
        PASS[0] += 1
        print("  ✓ " + name)
    else:
        FAIL.append(name)
        print("  ✗ " + name + (" | " + str(detail) if detail else ""))


def block(start, end):
    i = src.index(start)
    j = src.index(end, i) if end else len(src)
    return src[i:j]


artifact = block('es.addEventListener("artifact"', "// 后端提示")
done = block('es.addEventListener("done"', 'es.addEventListener("failed"')
recover = block("function startReportWatch", "function restorePendingReport")

# ① 产物卡在最后
check("artifact 事件不再直接贴产物卡", 'pushCard("artifact"' not in artifact)
check("artifact 事件暂存本轮产物", "pendingArtifact = d" in artifact)
check("done 事件产物卡在结束文案之后",
      done.index('pushCard("artifact", pendingArtifact)') > done.index('AGENT_TALK.done'))
check("done 事件补卡分支也走同一张卡", 'pushCard("artifact", pendingArtifact)' in done)
check("断线接回时先推文字再贴产物卡",
      recover.index('pushCard("artifact"') > recover.index('pushMsg("agent", agentMode'))
check("产物卡仍追加到对话流容器", "el.chatLog.appendChild(card)" in src)

# ② 报告生成后自动打开
check("artifact 事件自动打开右栏", "openDrawer(d.rid)" in artifact)
check("done 事件补卡时同样自动打开", "openDrawer(d.report_id)" in done)
check("断线接回的报告也自动打开", "openDrawer(fresh.rid)" in recover)
check("打开后收起把手（右栏已展开）", "h.hidden = true" in done)
check("打开动作在贴卡之前（先看报告再看卡）",
      done.index("openDrawer(d.report_id)") < done.index('pushCard("artifact", pendingArtifact)'))

print("\n结果：%d 通过 / %d 失败" % (PASS[0], len(FAIL)))
sys.exit(1 if FAIL else 0)
