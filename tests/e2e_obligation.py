"""异常义务轴端到端裁决测试（不依赖 pytest，venv 直接跑）。

每一步都对照题面裁决，而不是数廊条数：
- 两档互斥，拨位换面后同构异常的冲投成败必须反过来
- 立刻欠义务：确认后不经武装直接冲出成功收条
- 挂起待武装：武装前冲投/半投拒，武装是可提交产品步骤，武装后才可冲
- 主动卸线两档都不推进可冲成功；乙同主题旁读不变
- 冷加载后拨位/主题/半确认仍在，冲投资格与拨位一致；重连不清待投
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

# 全新库，避免历史数据干扰
TMP = tempfile.mkdtemp(prefix="willspine-e2e-")
DB_FILE = os.path.join(TMP, "e2e.db")
os.environ["WILLSPINE_DB"] = DB_FILE

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.db import db, init_schema  # noqa: E402

c = TestClient(app)
PASS = 0


def check(name: str, cond: bool, extra: str = "") -> None:
    global PASS
    assert cond, f"裁决失败：{name} {extra}"
    PASS += 1
    print(f"  ok - {name}")


def snapshot_online_and_topics() -> dict:
    """抄在线态与主题（题面：先抄在线态与主题，再落异常确认）。"""
    sessions = {s["id"]: s for s in c.get("/api/会话簿").json()["列表"]}
    wills = {w["id"]: w for w in c.get("/api/遗言格").json()["列表"]}
    return {"sessions": sessions, "wills": wills}


# ---------------------------------------------------------------- 基线
print("== 基线：种子与拨位 ==")
pol = c.get("/api/规钉页").json()
check("种子默认立刻欠义务档", pol["abn_obligation"] == "立刻欠义务")
snap0 = snapshot_online_and_topics()
jia = snap0["sessions"][1]
yi = snap0["sessions"][2]
check("边端甲会话在线", jia["state"] == "在线" and jia["device_id"] == 1)
check("边端乙会话在线", yi["state"] == "在线" and yi["device_id"] == 2)
w1, w2 = snap0["wills"][1], snap0["wills"][2]
check("甲乙遗言同主题 edge/jia/lwt-abn", w1["topic"] == w2["topic"] == "edge/jia/lwt-abn")
check("甲乙遗言均已附着", w1["state"] == w2["state"] == "已附着")

# ---------------------------------------------------------------- 档一：立刻欠义务
print("== 档一：立刻欠义务，确认后直接冲 ==")
r = c.post("/api/离线槌", json={"会话ID": 1, "异常": True}).json()
check("异常确认落投递义务", r["投递"] is not None and r["投递"]["state"] == "待投")
check("立刻档确认即武装", r["投递"]["armed"] == "是")
check("立刻档冲投资格=可冲", r["投递"]["冲投资格"] == "可冲")
check("回带异常义务档", r["异常义务"] == "立刻欠义务")
d1 = r["投递"]["id"]

# 武装前资格再抄一次（立刻档本就已武装，不得要求先武装）
dl = {x["id"]: x for x in c.get("/api/投递廊").json()["列表"]}
check("廊旁读资格可冲", dl[d1]["冲投资格"] == "可冲" and dl[d1]["armed"] == "是")

fr = c.post("/api/投递廊/冲", json={"投递ID": d1}).json()
check("不经武装冲出成功收条", fr["结果"] == "已投" and fr["收条"]["code"] == "OK")
check("收条主题即本主题", fr["收条"]["detail"] == "主题edge/jia/lwt-abn")
receipts = c.get("/api/收条栏").json()["列表"]
check("收条栏落本笔收条", any(x["delivery_id"] == d1 for x in receipts))

ev = [e for e in c.get("/api/事件读").json()["列表"]]
abn_ev = [e for e in ev if e["kind"] == "异常确认"]
arm_ev = [e for e in ev if e["kind"] == "武装"]
check("事件读分开记异常确认", len(abn_ev) == 1 and f"投递{d1}" in abn_ev[0]["detail"])
check("立刻档无武装事件", not arm_ev)

v = c.get("/api/互证屏", params={"端ID": 1}).json()
check("冲完后在途回落为0", v["在途"] == 0 and v["待武装"] == 0)
check("互证实测含收条", v["收条数"] == 1)

# 乙同主题旁读：甲异常前后各抄一次须相同
yi_after = {w["id"]: w for w in c.get("/api/遗言格", params={"端ID": 2}).json()["列表"]}[2]
check("乙同主题遗言旁读不变", yi_after["state"] == "已附着" and yi_after["topic"] == "edge/jia/lwt-abn")

# 遗言旁读带资格
w1_after = {w["id"]: w for w in c.get("/api/遗言格", params={"端ID": 1}).json()["列表"]}[1]
check("遗言旁读带投递状态与资格", w1_after["投递状态"] == "已投" and w1_after["冲投资格"] == "无待投")

# ---------------------------------------------------------------- 拨位换面：挂起待武装
print("== 拨位换面：挂起待武装，同构再异常 ==")
r = c.post("/api/规钉页", json={"异常义务": "挂起待武装"}).json()
check("拨位切到挂起待武装", r["abn_obligation"] == "挂起待武装")
bad = c.post("/api/规钉页", json={"异常义务": "混合档"}).json()
check("异常义务只许两档，第三档拒拨", bad["结果"] == "拒拨")
check("拒拨不改口，仍是挂起", c.get("/api/规钉页").json()["abn_obligation"] == "挂起待武装")

# 同构：另开已钉附着在线会话，同主题再异常
s = c.post("/api/会话簿/开", json={"端ID": 1, "客户端号": "cli-jia-susp-1"}).json()
sid2 = s["id"]
a = c.post("/api/附着条", json={"会话ID": sid2, "主题": "edge/jia/lwt-abn", "载荷": "offline-jia-2"}).json()
wid2 = a["id"]
r = c.post("/api/离线槌", json={"会话ID": sid2, "异常": True}).json()
check("挂起档异常确认仍欠义务(落投递)", r["投递"] is not None and r["投递"]["state"] == "待投")
check("挂起档确认时未武装", r["投递"]["armed"] == "否")
check("挂起档冲投资格=待武装", r["投递"]["冲投资格"] == "待武装")
d2 = r["投递"]["id"]

# 武装前后各抄一次资格
q_before = {x["id"]: x for x in c.get("/api/投递廊").json()["列表"]}[d2]
check("武装前资格=待武装", q_before["冲投资格"] == "待武装")
fr = c.post("/api/投递廊/冲", json={"投递ID": d2}).json()
check("未武装冲投被拒，出不了成功收条", fr["结果"] == "未武装拒投")
check("被拒不产生新收条", all(x["delivery_id"] != d2 for x in c.get("/api/收条栏").json()["列表"]))
hr = c.post("/api/半投途/起", json={"会话ID": sid2}).json()
check("未武装半投也被拒，在途不抬头", hr["结果"] == "未武装拒半投")
v = c.get("/api/互证屏", params={"端ID": 1}).json()
check("挂起未武装不计在途，计待武装", v["在途"] == 0 and v["待武装"] == 1)

# 武装：可提交产品步骤
ar = c.post("/api/投递廊/武装", json={"投递ID": d2}).json()
check("武装提交成功", ar["结果"] == "已武装" and ar["投递"]["armed"] == "是")
check("武装后资格翻成可冲", ar["投递"]["冲投资格"] == "可冲")
arm_ev = [e for e in c.get("/api/事件读").json()["列表"] if e["kind"] == "武装"]
check("武装独立成事件，与异常确认分开", len(arm_ev) == 1 and f"投递{d2}" in arm_ev[0]["detail"])
v = c.get("/api/互证屏", params={"端ID": 1}).json()
check("武装后在途抬头、待武装清零", v["在途"] == 1 and v["待武装"] == 0)

fr = c.post("/api/投递廊/冲", json={"投递ID": d2}).json()
check("武装后冲出成功收条", fr["结果"] == "已投" and fr["收条"]["code"] == "OK")
v = c.get("/api/互证屏", params={"端ID": 1}).json()
check("冲完在途再次回落", v["在途"] == 0 and v["待武装"] == 0 and v["收条数"] == 2)
w2s = {w["id"]: w for w in c.get("/api/遗言格", params={"端ID": 1}).json()["列表"]}[wid2]
check("挂起档遗言随投递走到已投", w2s["state"] == "已投")

# 重复武装幂等
ar2 = c.post("/api/投递廊/武装", json={"投递ID": d2}).json()
check("已投投递不再武装", ar2["结果"] == "不可武装")

# ---------------------------------------------------------------- 挂起档 + 半投途全链
print("== 挂起档半投途：未武装拒、武装后半投收口 ==")
s = c.post("/api/会话簿/开", json={"端ID": 1, "客户端号": "cli-jia-susp-2"}).json()
sid3 = s["id"]
c.post("/api/附着条", json={"会话ID": sid3, "主题": "edge/jia/lwt-abn", "载荷": "offline-jia-3"})
r = c.post("/api/离线槌", json={"会话ID": sid3, "异常": True}).json()
d3 = r["投递"]["id"]
check("第二笔挂起确认未武装", r["投递"]["armed"] == "否")
check("半投在武装前被拒", c.post("/api/半投途/起", json={"会话ID": sid3}).json()["结果"] == "未武装拒半投")
c.post("/api/投递廊/武装", json={"投递ID": d3})
hs = c.post("/api/半投途/起", json={"会话ID": sid3}).json()
check("武装后半投可起，快照钉住义务档", hs["state"] == "进行中" and "abn=挂起待武装" in hs["policy_snap"])
hid = hs["id"]
# 半确认退出后再进（冷加载在下面统一验），先直接收失败回退
hf = c.post("/api/半投途/收", json={"半投ID": hid, "成功": False}).json()
check("半投失败回退待投且仍武装", hf["结果"] == "失败回退")
d3row = {x["id"]: x for x in c.get("/api/投递廊").json()["列表"]}[d3]
check("回退后资格仍可冲(武装不丢)", d3row["state"] == "待投" and d3row["armed"] == "是" and d3row["冲投资格"] == "可冲")
hs2 = c.post("/api/半投途/起", json={"会话ID": sid3}).json()
hf2 = c.post("/api/半投途/收", json={"半投ID": hs2["id"], "成功": True}).json()
check("半投成功收口", hf2["结果"] == "完成")
check("半投成功落收条", any(x["delivery_id"] == d3 for x in c.get("/api/收条栏").json()["列表"]))

# ---------------------------------------------------------------- 旁证：主动卸线 vol-abn-hand
print("== 旁证 vol-abn-hand：主动卸线两档都不推进 ==")
s = c.post("/api/会话簿/开", json={"端ID": 1, "客户端号": "cli-jia-hand"}).json()
sid4 = s["id"]
a = c.post("/api/附着条", json={"会话ID": sid4, "主题": "edge/jia/lwt-abn", "载荷": "hand"}).json()
wid4 = a["id"]
r = c.post("/api/离线槌", json={"会话ID": sid4, "异常": False}).json()
check("主动卸线无投递", r["投递"] is None and r["原因"] == "主动卸线")
w4 = {w["id"]: w for w in c.get("/api/遗言格", params={"端ID": 1}).json()["列表"]}[wid4]
check("主动卸线遗言作废，两档都不可冲", w4["state"] == "卸线作废" and w4["冲投资格"] == "无投递")

# 立刻档下主动卸线同样不推进
c.post("/api/规钉页", json={"异常义务": "立刻欠义务"})
s = c.post("/api/会话簿/开", json={"端ID": 1, "客户端号": "cli-jia-hand-2"}).json()
sid5 = s["id"]
a = c.post("/api/附着条", json={"会话ID": sid5, "主题": "edge/jia/lwt-abn", "载荷": "hand2"}).json()
wid5 = a["id"]
r = c.post("/api/离线槌", json={"会话ID": sid5, "异常": False}).json()
check("立刻档主动卸线同样无投递", r["投递"] is None)
w5 = {w["id"]: w for w in c.get("/api/遗言格", params={"端ID": 1}).json()["列表"]}[wid5]
check("立刻档主动卸线遗言也作废", w5["state"] == "卸线作废")
c.post("/api/规钉页", json={"异常义务": "挂起待武装"})

# ---------------------------------------------------------------- 拨位再换面：成败必须反过来
print("== 拨位换回立刻欠义务：同构异常成败反转 ==")
c.post("/api/规钉页", json={"异常义务": "立刻欠义务"})
s = c.post("/api/会话簿/开", json={"端ID": 1, "客户端号": "cli-jia-imm-again"}).json()
sid6 = s["id"]
c.post("/api/附着条", json={"会话ID": sid6, "主题": "edge/jia/lwt-abn", "载荷": "imm-again"})
r = c.post("/api/离线槌", json={"会话ID": sid6, "异常": True}).json()
d6 = r["投递"]["id"]
check("换回立刻档确认即武装", r["投递"]["armed"] == "是" and r["投递"]["冲投资格"] == "可冲")
fr = c.post("/api/投递廊/冲", json={"投递ID": d6}).json()
check("立刻档再次直接冲成功（与挂起档反转）", fr["结果"] == "已投" and fr["收条"]["code"] == "OK")

# ---------------------------------------------------------------- 重连不清待投
print("== 重连口：不用重连清待投，武装态原样保留 ==")
c.post("/api/规钉页", json={"异常义务": "挂起待武装"})
s = c.post("/api/会话簿/开", json={"端ID": 1, "客户端号": "cli-jia-reconn"}).json()
sid7 = s["id"]
c.post("/api/附着条", json={"会话ID": sid7, "主题": "edge/jia/lwt-abn", "载荷": "reconn"})
r = c.post("/api/离线槌", json={"会话ID": sid7, "异常": True}).json()
d7 = r["投递"]["id"]
check("重连前笔未武装", r["投递"]["armed"] == "否")
rr = c.post("/api/重连口", json={"会话ID": sid7}).json()
check("重连不作废待投", rr["规钉作废"] == "否")
act = {a["投递ID"]: a for a in rr["待投处置"]}[d7]
check("重连后仍待投且武装态保留为否", act["动作"] == "仍待投" and act["武装"] == "否")
d7row = {x["id"]: x for x in c.get("/api/投递廊").json()["列表"]}[d7]
check("重连后资格仍是待武装", d7row["冲投资格"] == "待武装")
# 武装再重连，武装=是保留
c.post("/api/投递廊/武装", json={"投递ID": d7})
rr2 = c.post("/api/重连口", json={"会话ID": rr["新会话"]["id"]}).json()
d7row = {x["id"]: x for x in c.get("/api/投递廊").json()["列表"]}[d7]
check("武装后重连不回退武装态", d7row["armed"] == "是" and d7row["冲投资格"] == "可冲")

# ---------------------------------------------------------------- 冻结：确认未提交则退回
print("== 冻结拦截：确认未提交则退回 ==")
s = c.post("/api/会话簿/开", json={"端ID": 1, "客户端号": "cli-jia-freeze"}).json()
sid8 = s["id"]
c.post("/api/附着条", json={"会话ID": sid8, "主题": "edge/jia/lwt-abn", "载荷": "freeze"})
c.post("/api/规钉页", json={"冻结": "是"})
fr = c.post("/api/离线槌", json={"会话ID": sid8, "异常": True}).json()
check("冻结拒断", fr["结果"] == "冻结拒断")
sess = {x["id"]: x for x in c.get("/api/会话簿", params={"端ID": 1}).json()["列表"]}[sid8]
check("拒断后会话仍在线（确认未提交已退回）", sess["state"] == "在线")
check("冻结下武装也拒", c.post("/api/投递廊/武装", json={"投递ID": d7}).json()["结果"] == "冻结拒武")
c.post("/api/规钉页", json={"冻结": "否"})

# 留一笔挂起未武装 + 一笔半确认，给冷加载验证用
s = c.post("/api/会话簿/开", json={"端ID": 1, "客户端号": "cli-jia-cold"}).json()
sid9 = s["id"]
c.post("/api/附着条", json={"会话ID": sid9, "主题": "edge/jia/lwt-abn", "载荷": "cold"})
r = c.post("/api/离线槌", json={"会话ID": sid9, "异常": True}).json()
d9 = r["投递"]["id"]
c.post("/api/投递廊/武装", json={"投递ID": d9})
hs = c.post("/api/半投途/起", json={"会话ID": sid9}).json()
cold_hid = hs["id"]
check("冷加载前留下进行中半确认", hs["state"] == "进行中")

# ---------------------------------------------------------------- 冷加载
print("== 冷加载：拨位/主题/半确认/资格仍在 ==")
probe = textwrap.dedent(
    f"""
    import os, json
    os.environ["WILLSPINE_DB"] = {DB_FILE!r}
    import sys; sys.path.insert(0, {str(BACKEND)!r})
    from app.services import will as S
    pol = S.get_policy()
    d9 = next(x for x in S.list_deliveries(1) if x["id"] == {d9})
    inf = next(x for x in S.list_inflight(1) if x["id"] == {cold_hid})
    wills = {{w["id"]: w for w in S.list_wills(1)}}
    out = {{
        "mode": pol["abn_obligation"],
        "d9_state": d9["state"], "d9_armed": d9["armed"], "d9_qual": d9["冲投资格"],
        "inflight": inf["state"], "target": inf["target"],
        "topic_kept": d9["topic"],
    }}
    print(json.dumps(out, ensure_ascii=False))
    """
)
res = subprocess.run([sys.executable, "-c", probe], cwd=str(BACKEND), capture_output=True, text=True)  # noqa: S603
import json  # noqa: E402
cold = json.loads(res.stdout.strip())
check("冷加载后拨位仍可读=挂起待武装", cold["mode"] == "挂起待武装")
check("冷加载后半确认仍在进行中", cold["inflight"] == "进行中" and cold["target"] == f"delivery:{d9}")
check("冷加载后主题仍在", cold["topic_kept"] == "edge/jia/lwt-abn")
check("冷加载后武装态与资格一致", cold["d9_armed"] == "是" and cold["d9_qual"] == "在途中" and cold["d9_state"] == "半投")

# 冷加载回来再收口，链路不断
hf = c.post("/api/半投途/收", json={"半投ID": cold_hid, "成功": True}).json()
check("冷加载后半投仍可收口", hf["结果"] == "完成")

# 另留一笔未武装，验证冷加载下挂起资格
s = c.post("/api/会话簿/开", json={"端ID": 1, "客户端号": "cli-jia-cold-2"}).json()
sid10 = s["id"]
c.post("/api/附着条", json={"会话ID": sid10, "主题": "edge/jia/lwt-abn", "载荷": "cold2"})
r = c.post("/api/离线槌", json={"会话ID": sid10, "异常": True}).json()
d10 = r["投递"]["id"]
probe2 = textwrap.dedent(
    f"""
    import os, json, sys
    os.environ["WILLSPINE_DB"] = {DB_FILE!r}
    sys.path.insert(0, {str(BACKEND)!r})
    from app.services import will as S
    d = next(x for x in S.list_deliveries(1) if x["id"] == {d10})
    print(json.dumps({{"armed": d["armed"], "qual": d["冲投资格"], "mode": S.get_policy()["abn_obligation"]}}, ensure_ascii=False))
    """
)
res2 = subprocess.run([sys.executable, "-c", probe2], cwd=str(BACKEND), capture_output=True, text=True)  # noqa: S603
cold2 = json.loads(res2.stdout.strip())
check("冷加载挂起笔仍未武装不可冲", cold2["armed"] == "否" and cold2["qual"] == "待武装")

# ---------------------------------------------------------------- 旧库迁移
print("== 旧库迁移：缺列补齐且缺省立刻欠义务 ==")
old_db = os.path.join(TMP, "old.db")
import sqlite3  # noqa: E402
con = sqlite3.connect(old_db)
con.executescript(
    """
    CREATE TABLE devices(id INTEGER PRIMARY KEY, name TEXT, site TEXT, active TEXT);
    CREATE TABLE policy(id INTEGER PRIMARY KEY CHECK(id=1), ttl_sec INTEGER, auto_fire TEXT, void_on_reconnect TEXT, freeze TEXT);
    INSERT INTO policy VALUES(1, 60, '是', '否', '否');
    CREATE TABLE sessions(id INTEGER PRIMARY KEY, device_id INT, client_id TEXT, state TEXT, attached_will_id INT, opened_at TEXT, closed_at TEXT);
    CREATE TABLE wills(id INTEGER PRIMARY KEY, device_id INT, session_id INT, topic TEXT, payload TEXT, qos INT, retain TEXT, state TEXT, at TEXT);
    CREATE TABLE deliveries(id INTEGER PRIMARY KEY, will_id INT, session_id INT, device_id INT, topic TEXT, payload TEXT, state TEXT, reason TEXT, at TEXT);
    CREATE TABLE receipts(id INTEGER PRIMARY KEY, delivery_id INT, code TEXT, detail TEXT, at TEXT);
    CREATE TABLE inflight(id INTEGER PRIMARY KEY, session_id INT, kind TEXT, target TEXT, state TEXT, policy_snap TEXT, at TEXT);
    CREATE TABLE events(id INTEGER PRIMARY KEY, device_id INT, kind TEXT, detail TEXT, at TEXT);
    CREATE TABLE verify_proj(id INTEGER PRIMARY KEY, device_id INT, kind TEXT, projection TEXT, at TEXT);
    INSERT INTO devices VALUES(1,'边端甲','仓东','是');
    """
)
con.commit()
con.close()
probe3 = textwrap.dedent(
    f"""
    import os, json, sys
    os.environ["WILLSPINE_DB"] = {old_db!r}
    sys.path.insert(0, {str(BACKEND)!r})
    from app.db import db, init_schema
    from app.services import will as S
    with db() as conn:
        init_schema(conn)
    out = {{
        "mode": S.get_policy()["abn_obligation"],
        "dcols": [r[1] for r in __import__('sqlite3').connect({old_db!r}).execute("PRAGMA table_info(deliveries)").fetchall()],
    }}
    print(json.dumps(out, ensure_ascii=False))
    """
)
res3 = subprocess.run([sys.executable, "-c", probe3], cwd=str(BACKEND), capture_output=True, text=True)  # noqa: S603
if res3.returncode != 0:
    print(res3.stderr)
    raise SystemExit(1)
cold3 = json.loads(res3.stdout.strip())
check("旧库补 abn_obligation 缺省立刻欠义务", cold3["mode"] == "立刻欠义务")
check("旧库 deliveries 补 armed 列", "armed" in cold3["dcols"])

print(f"\n全部裁决通过：{PASS} 项。库文件：{DB_FILE}")
