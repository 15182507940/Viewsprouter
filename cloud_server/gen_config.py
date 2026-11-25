# -*- coding: utf-8 -*-
"""生成云端台账的 config.json（含随机管理员口令与邀请码）。

队友 clone 仓库后没有这个文件，跑一次本脚本即可自建服务端：
    python gen_config.py
生成的 config.json 不进 git，也不随 exe 分发。
"""
import json
import os
import secrets

HERE = os.path.dirname(os.path.abspath(__file__))
path = os.path.join(HERE, "config.json")
if os.path.exists(path):
    print("config.json 已存在，未改动。需要重新生成请先手动删除它。")
else:
    d = {
        "admin_key": "vp-admin-" + secrets.token_urlsafe(12),
        "invite": "vp-team-" + secrets.token_hex(4),
        "_说明": "仅服务端本地保存；勿进 git、勿随 exe 分发。可用环境变量 VP_ADMIN_KEY / VP_INVITE_CODE 覆盖。",
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    print("已生成 config.json")
    print("  团队邀请码（给测试者）：", d["invite"])
    print("  管理员口令（只给分发者）：", d["admin_key"])
    print("  请记好这两项，之后不再显示。")
