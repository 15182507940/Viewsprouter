#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把 ES6/现代 CSS 的前端，生成一份 IE11 能跑的版本。

输入（真源，不要直接改产物）：
    ie_src/app.js       前端脚本（ES6）
    ie_src/style.css    样式（含 CSS 变量 / gap / inset / min()）
    ie_src/index.html   页面骨架
    ie_src/polyfills.js 补丁入口（core-js + whatwg-fetch + shims.js）

输出（打包吃这一份）：
    minibuddy/frontend/app.js           Babel 转 ES5
    minibuddy/frontend/ie-polyfills.js  core-js 等补丁，必须最先加载
    minibuddy/frontend/style.css        CSS 变量已展开、gap/inset/min() 已降级
    minibuddy/frontend/index.html       插入 ie-polyfills.js

用法：python build_ie.py
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "ie_src")
FRONT = os.path.join(ROOT, "minibuddy", "frontend")
TMP = os.path.join(ROOT, "_ie_build")
NPX = "npx.cmd" if os.name == "nt" else "npx"


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def write(p, s):
    d = os.path.dirname(p)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(s)


# --------------------------------------------------------------------------
# 1) CSS 变量展开：IE11 完全不支持 var()，不展开的话颜色/间距/圆角全部失效
# --------------------------------------------------------------------------
DECL_RE = re.compile(r"(--[A-Za-z0-9_-]+)\s*:\s*([^;{}]+);")
VAR_RE = re.compile(r"var\(\s*(--[A-Za-z0-9_-]+)\s*(?:,([^()]*))?\)")


def collect_vars(css):
    out = {}
    for m in DECL_RE.finditer(css):
        out[m.group(1)] = m.group(2).strip()
    return out


def resolve_var(name, table, seen=None):
    seen = seen or set()
    if name in seen:
        return None
    seen.add(name)
    val = table.get(name)
    if val is None:
        return None
    return substitute_vars(val, table, seen)


def substitute_vars(text, table, seen=None):
    def rep(m):
        v = resolve_var(m.group(1), table, set(seen or ()))
        if v is None:
            fb = (m.group(2) or "").strip()
            return fb if fb else m.group(0)
        return v

    out = text
    for _ in range(8):
        new = VAR_RE.sub(rep, out)
        if new == out:
            break
        out = new
    return out


# --------------------------------------------------------------------------
# 3) color-mix() → rgba/hex（IE11 不认这个函数，整条 background/border 会被丢掉）
# --------------------------------------------------------------------------
COLOR_MIX_RE = re.compile(r"color-mix\(\s*in\s+srgb\s*,\s*([^,()]+?)\s+([0-9.]+)%\s*,\s*([^,()]+?)\s*\)")


def _parse_color(v):
    """只认构建期能算准的几种：6/3 位 hex、rgb()、transparent、white/black 关键字。"""
    v = v.strip().lower()
    if v in ("transparent", "rgba(0,0,0,0)", "rgba(0, 0, 0, 0)"):
        return None                      # 透明：只取 alpha
    if v == "white":
        return (255, 255, 255)
    if v == "black":
        return (0, 0, 0)
    m = re.match(r"#([0-9a-f]{6})$", v)
    if m:
        h = m.group(1)
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    m = re.match(r"#([0-9a-f]{3})$", v)
    if m:
        h = m.group(1)
        return tuple(int(c * 2, 16) for c in h)
    m = re.match(r"rgba?\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)", v)
    if m:
        return (int(m.group(1)), int(m.group(2)), int(m.group(3)))
    return "?"


def fix_color_mix(css):
    """把 color-mix 直接算成静态颜色。

    color-mix(in srgb, C P%, transparent) 等价于 rgba(C, P%)；
    和实色混就按百分比线性插值。算不出来（比如 C 还是个变量）就原样留着。
    """
    hit = [0]

    def rep(m):
        c1, pct, c2 = m.group(1), float(m.group(2)) / 100.0, m.group(3)
        a = _parse_color(c1)
        b = _parse_color(c2)
        if a == "?" or b == "?":
            return m.group(0)
        if b is None:                                   # 和透明混 → 只改 alpha
            r, g, bl = a
            hit[0] += 1
            return "rgba(%d, %d, %d, %s)" % (r, g, bl, round(pct, 3))
        if a is None:
            r, g, bl = b
            hit[0] += 1
            return "rgba(%d, %d, %d, %s)" % (r, g, bl, round(1 - pct, 3))
        out = tuple(int(round(a[i] * pct + b[i] * (1 - pct))) for i in range(3))
        hit[0] += 1
        return "#%02x%02x%02x" % out

    out = COLOR_MIX_RE.sub(rep, css)
    return out, hit[0]


# --------------------------------------------------------------------------
# 4) inset: 0  →  top/right/bottom/left（IE11 不认 inset 简写）
# --------------------------------------------------------------------------
INSET_RE = re.compile(r"(?<![\w-])inset\s*:\s*([^;}]+)([;}])")


def fix_inset(css):
    def rep(m):
        parts = m.group(1).split()
        if len(parts) == 1:
            t = r = b = l = parts[0]
        elif len(parts) == 2:
            t = b = parts[0]
            l = r = parts[1]
        elif len(parts) == 3:
            t, l, b = parts
            r = l
        elif len(parts) == 4:
            t, r, b, l = parts
        else:
            return m.group(0)
        return "top:%s;right:%s;bottom:%s;left:%s%s" % (t, r, b, l, m.group(2))

    return INSET_RE.sub(rep, css)


# --------------------------------------------------------------------------
# 3) min() / max() → 前面补一条静态值（IE11 不认识这两个函数，整条声明会被丢掉）
# --------------------------------------------------------------------------
MM_RE = re.compile(r"([-a-zA-Z]+)\s*:\s*(min|max)\(")


def fix_minmax(css):
    out = []
    last = 0
    for m in MM_RE.finditer(css):
        # 找配对的右括号
        i = m.end()
        depth = 1
        while i < len(css) and depth:
            if css[i] == "(":
                depth += 1
            elif css[i] == ")":
                depth -= 1
            i += 1
        if depth:
            continue
        inner = css[m.end():i - 1]
        # 只取第一层逗号前的第一个参数当兜底
        depth = 0
        first = inner
        for k, ch in enumerate(inner):
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            elif ch == "," and depth == 0:
                first = inner[:k]
                break
        first = first.strip()
        if not first or "(" in first and "calc(" not in first:
            continue
        prop = m.group(1)
        out.append(css[last:m.start()])
        out.append("%s:%s;" % (prop, first))   # IE11 认这一条
        last = m.start()
    out.append(css[last:])
    return "".join(out) if out else css


# --------------------------------------------------------------------------
# 4) gap → 子元素外边距（IE11 的 flexbox 没有 gap）
# --------------------------------------------------------------------------
def split_rules(css):
    """极简 CSS 切分：返回 [(selector, body)]，@media 里的规则会被展开。"""
    out = []
    depth = 0
    sel = None
    body_start = 0
    for i, ch in enumerate(css):
        if ch == "{":
            if depth == 0:
                sel = css[body_start:i].strip()
                body_start = i + 1
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                body = css[body_start:i]
                if sel is not None:
                    if sel.startswith("@media") or sel.startswith("@supports"):
                        for s2, b2 in split_rules(body):
                            out.append((s2, b2))
                    else:
                        out.append((sel, body))
                body_start = i + 1
    return out


def build_gap_block(css):
    rows = []
    seen = set()
    for sel, body in split_rules(css):
        m = re.search(r"(?<![\w-])gap\s*:\s*([0-9.]+)px", body)
        if not m:
            continue
        val = m.group(1)
        if val in ("0", "0.0"):
            continue
        if "::" in sel or sel.startswith("@") or "%" in sel:
            continue
        # 判断主轴：纵向排列用 margin-top，横向用 margin-left
        vertical = bool(re.search(r"flex-direction\s*:\s*column", body)) or \
                   bool(re.search(r"display\s*:\s*grid", body)) or \
                   bool(re.search(r"grid-template", body))
        if vertical:
            rule = "%s > * + * { margin-top: %spx; }" % (sel, val)
        else:
            rule = "%s > * + * { margin-left: %spx; }" % (sel, val)
        key = (sel, vertical, val)
        if key in seen:
            continue
        seen.add(key)
        rows.append(rule)
    if not rows:
        return ""
    head = ("/* ===== IE11：flexbox 没有 gap，用相邻兄弟外边距替代 =====\n"
            "   只对 IE 生效（-ms-high-contrast 是 IE10/11 专属特性）。\n"
            "   现代浏览器读不到这一段，gap 保持原样。 */\n")
    return ("\n" + head +
            "@media all and (-ms-high-contrast: none), (-ms-high-contrast: active) {\n  "
            + "\n  ".join(rows) + "\n}\n")


def build_ie_extra():
    """几条只对 IE 生效的收尾修正。"""
    return """
/* ===== IE11 收尾修正 ===== */
@media all and (-ms-high-contrast: none), (-ms-high-contrast: active) {
  /* 列向 flex 里带滚动的子项，IE11 不会自己收缩，会给它 min-height:0 才肯收 */
  .app > * { min-height: 0; min-width: 0; }
  /* 全屏点击涟漪遮罩靠 clip-path 藏起来；IE11 没有 clip-path，
     万一把它画出来就会糊住整个界面，直接不要 */
  .circle-veil { display: none !important; }
}
"""


def build_css():
    css = read(os.path.join(SRC, "style.css"))
    table = collect_vars(css)
    css = substitute_vars(css, table)
    css, mixed = fix_color_mix(css)
    css = fix_inset(css)
    css = fix_minmax(css)
    gap_block = build_gap_block(css)
    extra = build_ie_extra()
    css = css + gap_block + extra
    left = VAR_RE.findall(css)
    write(os.path.join(FRONT, "style.css"), css)
    print("[css] 变量 %d 个已展开；color-mix 算掉 %d 处；残留 var(): %d；gap 补丁 %d 条"
          % (len(table), mixed, len(left), gap_block.count("margin-")))


# --------------------------------------------------------------------------
# 5) JS：Babel 转 ES5 + 补丁包
# --------------------------------------------------------------------------
def build_js():
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    app_out = os.path.join(TMP, "app.es5.js")
    run([NPX, "babel", os.path.join(SRC, "app.js"), "--out-file", app_out])
    poly_out = os.path.join(TMP, "polyfills.js")
    run([NPX, "esbuild", os.path.join(SRC, "polyfills.js"),
         "--bundle", "--outfile=" + poly_out,
         "--target=ie11", "--format=iife", "--minify"])
    app = read(app_out)
    write(os.path.join(FRONT, "app.js"), app)
    write(os.path.join(FRONT, "ie-polyfills.js"), read(poly_out))
    print("[js] app.js %d KB（残留 const %d / 箭头 %d），ie-polyfills.js %d KB"
          % (len(app) // 1024,
             len(re.findall(r"\bconst\s", app)),
             app.count("=>"),
             os.path.getsize(poly_out) // 1024))


def run(cmd):
    p = subprocess.run(cmd, cwd=ROOT, shell=(os.name == "nt"),
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if p.returncode != 0:
        sys.stderr.write((p.stdout or b"").decode("utf-8", "replace"))
        raise SystemExit("命令失败：%s" % " ".join(cmd))


# --------------------------------------------------------------------------
# 6) HTML：补丁包必须在 motion.js / app.js 之前
# --------------------------------------------------------------------------
def build_html():
    html = read(os.path.join(SRC, "index.html"))
    if "X-UA-Compatible" not in html:
        html = html.replace('<meta charset="UTF-8">',
                            '<meta charset="UTF-8">\n'
                            '  <meta http-equiv="X-UA-Compatible" content="IE=edge">', 1)
    tag = '<script src="ie-polyfills.js?v=20261202ie"></script>\n  '
    if "ie-polyfills.js" not in html:
        html = html.replace('<script src="motion.js', tag + '<script src="motion.js', 1)
    write(os.path.join(FRONT, "index.html"), html)
    print("[html] ie-polyfills 在 motion.js 之前: %s"
          % (html.index("ie-polyfills.js") < html.index("motion.js")))


if __name__ == "__main__":
    build_css()
    build_js()
    build_html()
    print("完成：minibuddy/frontend 已是一份 IE11 可跑的前端")
