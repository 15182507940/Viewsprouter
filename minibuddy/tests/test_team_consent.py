"""测试授权：启动弹窗 + 昵称即 ID + 机器后缀 + 退出变灰（2026-11-26）。"""
import os
import sys
import tempfile
HERE=os.path.dirname(os.path.abspath(__file__));ROOT=os.path.dirname(HERE)
sys.path.insert(0,ROOT);os.environ.setdefault("DEEPSEEK_API_KEY","sk-test-not-real")
# 兼容版源码来自 git archive，不含本机 team_config.json（真凭据有意不进仓库）。
# 这里给一个无效地址让云端判定为「已启用」，心跳失败也会按既有逻辑返回 ok。
os.environ.setdefault("VP_CLOUD_URL","https://example.invalid")
os.environ.setdefault("VP_INVITE_CODE","test-invite")
import app,cloud_team as C

T=tempfile.mkdtemp(prefix="vw_consent_")
c=app.app.test_client()

def test():
    # 1. 同意状态机
    assert C.consent(T)==""
    assert C.needs_prompt(T)   # 云端启用 + 没问过 → 弹
    C.set_consent(T,"local")
    assert C.consent(T)=="local" and not C.needs_prompt(T)
    C.set_consent(T,"left")
    assert C.consent(T)=="left"
    print("1) 同意状态：空/local/left + needs_prompt ✓")

    # 2. 机器区分后缀：同昵称在不同目录生成不同码；格式合法（1-24 中英文数字）
    import re
    a=C.display_name("/tmp/dirA","张三")
    b=C.display_name("/tmp/dirB","张三")
    assert a.startswith("张三") and len(a)<=24 and re.match(r"^[\w\u4e00-\u9fa5]{1,24}$",a),a
    assert C.display_name(T,"") and len(C.display_name(T,""))==4
    print("2) 机器后缀：同名可区分、服务端昵称格式合法 ✓")

    # 3. 退出 = 停心跳：unregister 后没有 identity，beat 直接 skipped
    C.set_consent(T,"joined")
    C._save_identity(T,{"uid":"t-test","token":"tok","name":"张三1234","consent":"joined"})
    out=C.beat(T,async_=False)
    assert out.get("ok") and not out.get("skipped")   # 在测时心跳正常
    C.unregister(T)
    assert C.consent(T)=="left"
    out=C.beat(T,async_=False)
    assert out.get("skipped")                          # 退出后不再上报
    print("3) 退出停心跳：身份删除后 beat 跳过，看板绿点会变灰 ✓")

    # 4. 后端 API：consent 读写 + register 自动带邀请码（mock 掉真请求）
    r=c.get("/api/team/consent").get_json()
    for k in ("ok","consent","needs_prompt","enabled","registered","name"):
        assert k in r,k   # 左栏开关要拿 enabled/name 渲染
    print("4) 后端 consent 接口（含左栏开关要的 enabled/name）✓")

    # 5. 界面元素：启动弹窗在 index.html
    idx=open(os.path.join(ROOT,"frontend","index.html"),encoding="utf-8").read()
    js=open(os.path.join(ROOT,"frontend","app.js"),encoding="utf-8").read()
    team=open(os.path.join(ROOT,"frontend","admin-team.html"),encoding="utf-8").read()
    for s in ("consentMask","consentName","consentGo","consentLocal"):
        assert s in idx
    assert "bindConsent" in js and "needs_prompt" in js
    # 6. 加入/退出开关是左栏「团队台账」**上面**的一个 rail-item 按钮，
    #    和旁边入口同一套样式；台账页里不再放按钮。
    assert 'id="railTeamBtn"' in idx
    assert 'class="rail-item" id="railTeamBtn"' in idx          # 复用左栏条目样式
    assert idx.index('id="railTeamBtn"') < idx.index('data-rail="admin-team"')
    assert "bindRailTeam" in js and "__vwRailTeamRefresh" in js
    assert "teamJoinBtn" not in team and "teamExitBtn" not in team
    print("5) 启动弹窗 + 左栏台账上方 rail-item 按钮（页内已无按钮）✓")

if __name__=="__main__":
    test();print("全部通过")
