"""接口级鉴权 + token 过期（2026-11-26）。默认不启用，不影响原有功能。"""
import os
import sys
HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(HERE)
sys.path.insert(0,ROOT); os.environ.setdefault("DEEPSEEK_API_KEY","sk-test-not-real")
import app
import admin_auth as A

C=app.app.test_client()
def test():
    # 未启用：现有行为不变
    os.environ.pop(A.ENV, None)
    assert not A.enabled()
    assert C.get('/api/admin/overview').status_code != 401
    # 启用：每个 admin 接口都验
    os.environ[A.ENV]="testsecret"
    assert C.get('/api/admin/overview').status_code == 401
    t=C.get('/api/admin/auth/token',headers={'X-Admin-Token':'testsecret'}).get_json()['token']
    assert t and C.get('/api/admin/overview',headers={'X-Admin-Token':t}).status_code == 200
    assert C.get('/api/admin/overview',headers={'X-Admin-Token':t.split('.')[0]+'.AAAA'}).status_code == 401
    assert A.verify(A.issue(ttl=-10)) is None      # 过期
    assert A.verify('testsecret')                   # 口令直用
    # 白名单接口不受影响
    assert C.get('/api/build-info').status_code == 200
    os.environ.pop(A.ENV,None)
    print("接口鉴权：默认不启用 / 401 / 换 token / 坏签名 / 过期 / 白名单 ✓")
if __name__=='__main__':
    test(); print("全部通过")
