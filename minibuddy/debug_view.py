import os, sys, tempfile
sys.path.insert(0, ".")
import app as A
c = A.app.test_client()
ws = os.path.join(tempfile.gettempdir(), "minibuddy-workspace")
with open(os.path.join(ws, "view_test.html"), "w", encoding="utf-8") as f:
    f.write("<h1>test report</h1>")
r1 = c.get("/api/artifact/view_test.html")
print("内联:", r1.status_code, r1.headers.get("Content-Disposition", "无"))
r2 = c.get("/api/artifact/view_test.html?download=1")
print("下载:", r2.status_code, r2.headers.get("Content-Disposition", "无")[:50])