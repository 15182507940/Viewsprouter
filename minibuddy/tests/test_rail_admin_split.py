"""左栏管理入口拆三页（2026-11-26）：数据 / 使用者 / 团队台账。

每个入口打开独立页面（/admin-data / /admin-users / /admin-team），
页面里只有自己的渲染函数，不加载别的功能。/admin 保留兼容指向数据页。
"""
import os
import sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("DEEPSEEK_API_KEY", "sk-test-not-real")
import app


def test():
    c = app.app.test_client()
    idx = c.get("/").get_data(as_text=True)
    js = open(os.path.join(ROOT, "frontend", "app.js"), encoding="utf-8").read()

    cases = [
        ("/admin-data", "本地数据管理", "renderReports", ["renderUsers", "renderTeam"]),
        ("/admin-users", "切换使用者", "renderUsers", ["renderReports", "renderTeam"]),
        ("/admin-team", "团队台账", "renderTeam", ["renderUsers", "renderReports"]),
    ]
    for route, title, own, others in cases:
        key = route.strip("/")
        assert f'data-rail="{key}"' in idx, key
        assert '"/" + go' in js
        assert c.get(route).status_code == 200, route
        h = c.get(route).get_data(as_text=True)
        assert title in h, (route, title)
        assert f"function {own}(" in h, (route, own)
        for fn in others:
            assert f"function {fn}(" not in h, (route, fn)
    assert c.get("/admin").status_code == 200  # 老入口兼容
    print("左栏三入口 + 三独立页面：内容隔离、路由正确、老入口兼容 ✓")


if __name__ == "__main__":
    test()
    print("全部通过")
