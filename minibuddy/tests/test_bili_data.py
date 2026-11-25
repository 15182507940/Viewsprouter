"""B站数据获取链路验证（离线）：真实接口形状的 payload → 归一化 → CSV → C++ 引擎 → 报告。
不联网、不需要 cookie，验证字段映射、CSV 清洗、指标合理性、端到端报告。
运行：python test_bili_data.py
"""
# --- 测试统一入口：把工作目录和 import 路径切回 minibuddy/ ---
# （脚本放在 tests/ 下，但被测代码在上一层，所有相对路径都以 minibuddy/ 为基准）
import os as _os, sys as _sys
_MB = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path.insert(0, _MB)
_os.chdir(_MB)
# --------------------------------------------------------------

import os, sys, json, random, datetime, csv, subprocess, tempfile
HERE = _MB
sys.path.insert(0, HERE)
os.chdir(HERE)
os.environ["MOCK_MODE"] = "true"
import app as A

# 隔离：测试写到独立临时目录，绝不覆盖用户真实采集的 bilibili_records.csv
A.WORKSPACE = tempfile.mkdtemp(prefix="minibuddy-test-")
A.SAMPLES.pop("bilibili", None)
print(f"[测试工作区] {A.WORKSPACE}")

random.seed(7)
CATS = ["知识", "科技", "游戏", "娱乐", "生活", "影视"]
AUTHORS = ["某UP主A", "某UP主B", "某UP主C", "某UP主D", "某UP主E", "某UP主F", "某UP主G", "某UP主H"]
NOW = int(datetime.datetime(2026, 10, 20, 23, 30).timestamp())

def make_history(n=90, cocoon=True):
    """构造与官方接口一致形状的 history 项：history 子对象 + tag_name + author_name + view_at ..."""
    out = []
    for i in range(n):
        if cocoon:
            cat = random.choices(CATS, weights=[5, 5, 15, 55, 10, 10])[0]
            author = random.choices(AUTHORS, weights=[30, 25, 20, 10, 5, 4, 3, 3])[0]
            hour = random.choices([2, 10, 15, 21, 22, 23, 0, 1], weights=[6, 4, 5, 8, 20, 25, 20, 12])[0]
        else:
            cat = random.choice(CATS)
            author = random.choice(AUTHORS)
            hour = random.choice([9, 12, 14, 16, 19, 20, 21])
        dur = random.choice([120, 300, 600, 900])
        prog = dur if random.random() < (0.3 if cocoon else 0.75) else random.randint(0, dur - 60)
        ts = int(datetime.datetime(2026, 10, random.randint(1, 20), hour,
                                   random.randint(0, 59)).timestamp())
        out.append({
            "title": f"某个视频标题, 含逗号 #{i}",       # 故意带逗号，测 CSV 清洗
            "long_title": "",
            "bvid": f"BV{i:08d}",
            "business": "archive",
            "category": cat,
            "author": author,
            "author_mid": 1000 + len(author),
            "duration": dur,
            "progress": prog,
            "view_at": ts,
            "is_fav": 1 if random.random() < (0.35 if cocoon else 0.1) else 0,
            "device": random.choice([1, 2]),           # 1/3/5/7 手机, 2 网页
            "videos": 1,
        })
    return out

def show(tag, metrics):
    print(f"  {tag}: 熵={metrics.get('entropy')} 多样={metrics.get('diversity')} "
          f"重复={metrics.get('repeat_rate')} 深夜={metrics.get('night_ratio')} "
          f"收藏率={metrics.get('save_rate')}")
    print(f"        品类={metrics.get('category_dist')}")

def engine(path):
    r = subprocess.run([os.path.join("..", "cpp-engine", "engine.exe")], stdin=open(path, "rb"),
                       capture_output=True, timeout=20)
    return json.loads(r.stdout.decode("utf-8"))

# 注：插件那条路（POST /api/bilibili-data）已随「自动采集」上线而删除。
# 这里用同一组内部函数（_bili_rows / _write_bili_csv）复现它的行为，断言一字未改，
# 验证的仍是「字段映射 → CSV 清洗 → 引擎指标」这条链路。
class _Json:
    def __init__(self, d):
        self._d = d
        self.status_code = 200 if d.get("ok") else 400

    def get_json(self):
        return self._d


class _Client:
    """只接管 /api/bilibili-data，其它路由照常走真实 Flask。"""

    def __init__(self, real):
        self._real = real

    def post(self, path, json=None, **kw):
        if path == "/api/bilibili-data":
            body = json or {}
            rows = A._bili_rows(body.get("history") or [], body.get("favorites") or [])
            out = A._write_bili_csv(rows)
            if not out:
                return _Json({"ok": False, "error": "没有可用记录"})
            return _Json({"ok": True, "count": len(rows), "path": out})
        return self._real.post(path, json=json, **kw)

    def get(self, path, **kw):
        return self._real.get(path, **kw)


c = _Client(A.app.test_client())

print("=" * 60)
print("[1] 空 payload 应明确报错、且不写空 CSV")
r = c.post("/api/bilibili-data", json={"history": [], "favorites": []})
print("   ->", r.status_code, r.get_json())
assert r.get_json()["ok"] is False, "空数据必须返回 ok:False"

print("\n[2] 茧房型 payload（娱乐+深夜集中+重复作者）")
favs = [{"title": "某收藏视频", "bvid": "BVFAV0001", "category": "科技",
         "author": "某UP主Z", "fav_time": NOW, "duration": 600}]
r = c.post("/api/bilibili-data", json={"history": make_history(90, True), "favorites": favs})
j = r.get_json()
print("   ->", j)
assert j["ok"] and j["count"] > 0, "应写入成功"
p1 = j["path"]
rows = list(csv.DictReader(open(p1, encoding="utf-8-sig")))
print(f"   CSV 列: {list(rows[0].keys())}")
print(f"   首行: {rows[0]}")
assert "author" in rows[0], "必须有 author 列"
assert "," not in rows[0]["title"], "标题里的逗号必须被清洗"
assert len(rows[0]["watched_at"]) == 19, "watched_at 必须是 YYYY-MM-DD HH:MM:SS"
cats = {r["category"] for r in rows}
print(f"   品类数={len(cats)} 作者数={len({r['author'] for r in rows})}")
m1 = engine(p1); show("茧房型指标", m1)
assert m1["entropy"] > 0, "信息熵不能是 0（说明品类没取到）"
assert m1["night_ratio"] > 0, "深夜占比不能是 0（说明 watched_at 没取到）"
assert m1["repeat_rate"] > 0.3, "重复率应偏高（说明 author 映射成功）"
print(f"   时间跨度={m1['days_span']} 天 ({m1['date_first']}~{m1['date_last']}) 设备={m1['device_dist']}")
assert m1["days_span"] > 1, "应识别出跨多天的记录，而不是只有一天"
assert m1["device_dist"], "应统计出设备分布"

print("\n[3] 均衡型 payload")
r = c.post("/api/bilibili-data", json={"history": make_history(90, False), "favorites": []})
p2 = r.get_json()["path"]
m2 = engine(p2); show("均衡型指标", m2)
assert m2["entropy"] > m1["entropy"], "均衡型信息熵应高于茧房型"
assert m2["night_ratio"] < m1["night_ratio"], "均衡型深夜占比应低于茧房型"

print("\n[4] 旧字段名兼容（插件未更新时传 tname/pubdate 也不能崩）")
old = [{"title": "老字段视频", "tname": "娱乐", "pubdate": NOW, "duration": 600, "progress": 600}]
r = c.post("/api/bilibili-data", json={"history": old, "favorites": []})
print("   ->", r.get_json())
assert r.get_json()["ok"], "旧字段应能兜底"

print("\n[5] 端到端：B站数据 → 检测任务 → 报告（MOCK 路径，快）")
r = c.post("/api/bilibili-data", json={"history": make_history(90, True), "favorites": favs})
assert r.get_json()["ok"]
print("   已注册数据源: bilibili ->", A.SAMPLES.get("bilibili"))

r = c.post("/api/task", json={"identity": "大三学生，想学新技能", "sample": "bilibili"})
print("   提交任务:", r.status_code, r.get_json())
assert r.status_code == 200, "bilibili 数据源必须能被 /api/task 接受"
tid = r.get_json()["task_id"]

r = c.get("/api/stream/" + tid)
events, tools, report_id = [], [], None
for line in r.data.decode("utf-8").split("\n"):
    if line.startswith("event:"):
        events.append(line.split(":", 1)[1].strip())
    elif line.startswith("data:"):
        d = json.loads(line[5:].strip())
        if "tool" in d:
            tools.append((d["tool"], (d.get("summary") or "")[:60]))
        if d.get("report_id"):
            report_id = d["report_id"]
print("   事件:", events)
for i, (t, s) in enumerate(tools, 1):
    print(f"     {i}. {t}  {s}")
assert "done" in events, "应有 done 事件"
assert report_id, "应生成报告"
rp = os.path.join(A.WORKSPACE, report_id + ".html")
html = open(rp, encoding="utf-8").read()
assert "信息茧房检测报告" in html
print(f"   报告: {rp}  {len(html)} bytes")
# 报告里品类不应是"其他"独占（说明 category 真的进了管线）
import re
m = re.search(r"品类分布：([^<]+)", html)
print("   报告品类行:", (m.group(1).strip() if m else "未找到")[:120])
assert m and "其他 100%" not in m.group(1), "品类不应全为其他"

print("\n[6] 完播率已删除：时长/进度缺失不再影响任何指标")
no_dur = []
for i in range(40):
    ts = int(datetime.datetime(2026, 10, random.randint(1, 20), random.choice([10, 15, 21])).timestamp())
    no_dur.append({"title": f"无时长条目{i}", "bvid": f"BVND{i:06d}", "business": "archive",
                   "category": "知识", "author": f"作者{i%5}", "duration": 0,
                   "progress": -1, "view_at": ts, "is_fav": 0})
r = c.post("/api/bilibili-data", json={"history": no_dur, "favorites": []})
m6 = engine(r.get_json()["path"])
print("   全部无时长/无进度:", {k: m6[k] for k in ("entropy", "save_rate", "total")})
assert "finish_rate" not in m6, "引擎不应再输出完播率"
assert "save_watch_gap" not in m6, "依赖完播率的收藏观看差也应移除"
assert m6["total"] == 40 and m6["entropy"] >= 0, "五维指标应照常计算"
assert abs(m6["save_rate"]) < 1e-9, "都没收藏时收藏率应为 0"

print("\n[7] 收藏夹：与历史去重，且不污染时段与收藏率")
hist, favs = [], []
for i in range(10):
    ts = int(datetime.datetime(2026, 10, 20, 14, i).timestamp())
    hist.append({"title": f"历史{i}", "bvid": f"BVH{i:06d}", "business": "archive",
                 "category": "知识", "author": "同一UP", "duration": 300, "progress": 30,
                 "view_at": ts, "is_fav": 0})
for i in range(3):                      # 3 条与历史重复
    favs.append({"title": f"历史{i}", "bvid": f"BVH{i:06d}", "category": "知识",
                 "author": "同一UP", "fav_time": 1790000000 + i, "duration": 300})
for i in range(5):                      # 5 条只收藏没看过
    favs.append({"title": f"纯收藏{i}", "bvid": f"BVF{i:06d}", "category": "娱乐",
                 "author": f"收藏UP{i}", "fav_time": 1790000000 + i, "duration": 120})
r = c.post("/api/bilibili-data", json={"history": hist, "favorites": favs})
p7 = r.get_json()["path"]
with open(p7, encoding="utf-8-sig") as fh:
    rows7 = list(csv.DictReader(fh))
m7 = engine(p7)
print(f"   CSV {len(rows7)} 行 | 历史={m7.get('history_count')} 收藏={m7.get('fav_count')} "
      f"收藏率={m7.get('save_rate'):.2f} 深夜={m7.get('night_ratio'):.2f}")
assert len(rows7) == 15, f"10 历史 + 5 纯收藏 = 15 行，重复的 3 条不该重复计入，实际 {len(rows7)}"
assert m7["history_count"] == 10 and m7["fav_count"] == 5
# 历史里的第 0~2 条同时出现在收藏夹 → 这 3 条算「收藏过」；分母仍是 10 条历史
assert abs(m7["save_rate"] - 0.3) < 0.01, f"收藏率应为 3/10，实际 {m7['save_rate']}"
assert m7["night_ratio"] == 0, "历史都在 14 点，收藏夹条目不能把深夜占比带起来"
assert set(r["source"] for r in rows7) == {"history", "fav"}, "应标记数据来源"

print("\n[8] 画像/方案必须引用真实记录，不得残留模板；判定按短板优先")
from tools.search_resources import SearchResources
from tools.profile_psych import ProfilePsych
from tools.make_report import MakeReport

src = A.SAMPLES["bilibili"]
metrics_one = engine(src)
sr = SearchResources(llm=None).run(metrics=metrics_one, identity="大三学生", path=src)
sr_text = json.dumps(sr["data"], ensure_ascii=False)
real_authors = {r["author"] for r in csv.DictReader(open(src, encoding="utf-8-sig"))}
cited = [a for a in real_authors if a in sr_text]
print(f"   方案引用真实UP主: {cited[:3]}  来源={sr['data']['source']}")
assert "规则排布动作" in sr["data"]["source"], "无模型时应走规则生成（来源标注须如实写规则排布）"
assert cited, "方案必须引用至少一位真实 UP 主"
for bad in ["沙盘上的战争", "半拿铁", "硬核科技观察", "地球脉动"]:
    assert bad not in sr_text, f"不应残留模板文案: {bad}"
assert "保持现有节奏" not in sr_text, "不应残留旧模板句"

pp = ProfilePsych(llm=None).run(metrics=metrics_one, identity="大三学生", path=src)
print(f"   画像: {pp['data']['psych'][:70]}…")
assert pp["data"]["evidence_used"] is True, "画像应使用真实记录证据"
assert any(a in pp["data"]["psych"] for a in real_authors), "画像应引用真实 UP 主"

# 短板优先：连刷 8 条（连刷克制 0 分）时不能判「信息均衡」
bad_metrics = dict(metrics_one, streak_best=8, entropy=0.95, diversity=0.9,
                   repeat_rate=0.05, night_ratio=0.05)
rep = MakeReport(workspace=A.WORKSPACE).run(metrics=bad_metrics, psych="x",
                                            resources=[], plan=[], identity="t", task_id="worstcase")
html_bad = open(rep["data"]["report_path"], encoding="utf-8").read()
print("   连刷全部失衡时的判定:", "信息失衡" if "信息失衡" in html_bad else
      ("信息亚健康" if "信息亚健康" in html_bad else "信息均衡"))
assert "信息均衡" not in html_bad, "单项崩掉时不能判「信息均衡」"
# 报告改版后最短板的标法是维度行上的 <span class="worst">（不再是「最短板：<b>…</b>」一句）
assert '<span class="worst">最短板</span>' in html_bad, "报告应给最差维度打「最短板」标"
assert "数据来源：" in html_bad, "报告应标注数据来源"

print("\n" + "=" * 60)
print("全部通过：字段映射 / 五维指标 / 端到端报告 / 完播率已移除 / 真实引用 / 短板判定")
