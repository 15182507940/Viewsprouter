# -*- coding: utf-8 -*-
"""固化两条行为：
   ① 报告一旦打开，浏览器返回/前进切视图都不能把它收起（只有明确收起/新对话才关）；
   ② 报告生成后自动打开预览（延续上一轮行为，不能被本轮改动碰掉）。
   纯源码断言，不依赖浏览器。
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
JS = os.path.join(HERE, "..", "frontend", "app.js")
with open(JS, encoding="utf-8") as f:
    src = f.read()


def flat(text):
    """去掉空白再比对。

    IE11 兼容版是 Babel 从 ES6 源转出来的，同一个调用的换行会被重排
    （closeDrawer({ silent: true }) 会被折成三行）。断言的意图是"有没有这个调用"，
    不该被换行写法判死。
    """
    return re.sub(r"\s+", "", text)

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


close_fn = block("function closeDrawer", "function applyMode")
restore_fn = block("function restore(st)", "window.addEventListener(\"popstate\"")
artifact = block('es.addEventListener("artifact"', "// 后端提示")
done = block('es.addEventListener("done"', 'es.addEventListener("failed"')
new_session = src[src.index('id="newSessionBtn"') - 200:src.index('id="newSessionBtn"') + 60] if 'id="newSessionBtn"' in src else ""

check("closeDrawer 支持 silent 模式", "function closeDrawer(opts)" in close_fn)
check("silent 模式直接返回不动抽屉",
      "if (opts && opts.silent) return;" in close_fn)
check("silent 判断在 setDrawer(false) 之前",
      close_fn.index("if (opts && opts.silent) return;") < close_fn.index("setDrawer(false)"))
check("明确收起仍会关闭抽屉", "setDrawer(false)" in close_fn)
check("明确收起仍记 work 导航", '__vwPush("work")' in close_fn)

check("popstate 回首页不收报告", "closeDrawer({silent:true})" in flat(restore_fn))
check("popstate 回工作台不收报告", flat(restore_fn).count("closeDrawer({silent:true})") >= 2)
check("popstate 无裸 closeDrawer() 调用",
      "closeDrawer()" not in restore_fn)
check("前进回报告仍能重新打开", "openDrawer(st.rid)" in restore_fn)

check("报告生成后仍自动打开（artifact）", "openDrawer(d.rid)" in artifact)
check("done 分支补卡后仍自动打开", "openDrawer(d.report_id)" in done)


def _chat_answer_branch(code):
    """取出「报告追问已回答」那条提前返回的分支。

    源码里是 if (d.chat_answer) {…return;}；转成 ES5 后 regenerator 会把它翻成
    if (!d.chat_answer) { 跳下一步 } 的形式（语义完全一样）。两种写法都要认。
    """
    for head, tail_mark in (("if (d.chat_answer)", "return;"),
                            ("if (!d.chat_answer)", "break;")):
        if head in code:
            return code.split(head)[1].split(tail_mark)[0]
    return ""


check("追问回答分支不碰报告抽屉",
      "closeDrawer" not in _chat_answer_branch(done))

print("\n结果：%d 通过 / %d 失败" % (PASS[0], len(FAIL)))
sys.exit(1 if FAIL else 0)
