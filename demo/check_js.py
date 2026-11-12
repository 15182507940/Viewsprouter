import esprima, io, sys, re

errors = []
for f in ["app.js"]:
    src = io.open(f, encoding="utf-8").read()
    try:
        ast = esprima.parseScript(src)
        n = len(esprima.tokenize(src))
        print(f"{f}: JS PARSE OK, tokens={n}")
    except Exception as e:
        errors.append(f"{f}: {e}")
        print(f"{f}: JS PARSE ERROR: {e}", file=sys.stderr)

html = io.open("index.html", encoding="utf-8").read()
css = io.open("style.css", encoding="utf-8").read()

for sym in ["id=\"chatLog\"", "id=\"timeline\"", "id=\"reportArea\"", "id=\"startBtn\"", "id=\"downloadBtn\"", "app.js", "style.css"]:
    assert sym in html, f"index.html missing {sym}"
print("index.html: referenced ids/scripts OK")

for left, right in [("(", ")"), ("{", "}"), ("[", "]")]:
    if css.count(left) != css.count(right):
        errors.append(f"style.css unbalanced {left}{right}: {css.count(left)} vs {css.count(right)}")
print("style.css: brace balance OK")

required = ["SAMPLES", "runDemo", "radarSVG", "reportHTML", "downloadReport", "addStep", "pushMsg"]
for r in required:
    assert r in src, f"app.js missing symbol {r}"
print("app.js: required symbols present")

if errors:
    print("FAILED:", errors, file=sys.stderr)
    sys.exit(1)
print("ALL CHECKS PASSED")