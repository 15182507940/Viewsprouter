"""操作审计哈希链（2026-11-26）：篡改可被发现。"""
import json
import os
import sys
import tempfile
HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(HERE)
sys.path.insert(0,ROOT); os.environ.setdefault("DEEPSEEK_API_KEY","sk-test-not-real")
import audit_log as A

T=tempfile.mkdtemp(prefix="vw_audit_")
def test():
    assert A.verify(T)["ok"] and A.verify(T)["count"]==0
    a=A.record(T,"delete_report","rid=20261124-1")
    b=A.record(T,"switch_user","uid=u2")
    c=A.record(T,"team_register","name=张三")
    assert a and b and c
    assert [a["n"],b["n"],c["n"]]==[1,2,3]
    assert b["prev_hash"]==a["hash"] and c["prev_hash"]==b["hash"]
    v=A.verify(T)
    assert v["ok"] and v["count"]==3, v
    # 篡改任意一条的 detail → 链断，且能定位到第几条
    p=os.path.join(T,A.NAME)
    items=json.load(open(p,encoding="utf-8"))
    items[1]["detail"]="被改过"
    with open(p,"w",encoding="utf-8") as f: json.dump(items,f,ensure_ascii=False)
    v=A.verify(T)
    assert not v["ok"] and v["broken_at"]==2, v
    # 改回原始内容 → 链重新完整
    items=json.load(open(p,encoding="utf-8")); items[1]["detail"]="uid=u2"
    with open(p,"w",encoding="utf-8") as f: json.dump(items,f,ensure_ascii=False)
    assert A.verify(T)["ok"]
    # 篡改 prev_hash 也要被发现
    items=json.load(open(p,encoding="utf-8")); items[2]["prev_hash"]="f"*64
    with open(p,"w",encoding="utf-8") as f: json.dump(items,f,ensure_ascii=False)
    assert not A.verify(T)["ok"]
    print("审计哈希链：链式 hash / 篡改定位 / 恢复后通过 ✓")
if __name__=="__main__":
    test(); print("全部通过")
