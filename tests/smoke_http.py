"""对活起来的 uvicorn 做真实 HTTP 冒烟（与 TestClient 链路分开验）。"""
import json
import sys

import httpx

BASE = "http://127.0.0.1:13799/api"
ok = 0


def ck(name, cond, extra=""):
    global ok
    assert cond, f"{name} {extra}"
    ok += 1
    print("  ok -", name)


def post(path, body):
    r = httpx.post(BASE + path, json=body, timeout=10)
    r.raise_for_status()
    return r.json()


def get(path, **params):
    r = httpx.get(BASE + path, params=params, timeout=10)
    r.raise_for_status()
    return r.json()


# 抄在线态与主题
sess = {s["id"]: s for s in get("/会话簿")["列表"]}
wills = {w["id"]: w for w in get("/遗言格")["列表"]}
ck("甲乙在线同主题", sess[1]["state"] == sess[2]["state"] == "在线"
   and wills[1]["topic"] == wills[2]["topic"] == "edge/jia/lwt-abn")
yi_before = get("/遗言格", 端ID=2)["列表"][0]

# 档一：立刻欠义务
ck("缺省立刻档", get("/规钉页")["abn_obligation"] == "立刻欠义务")
r = post("/离线槌", {"会话ID": 1, "异常": True})
d1 = r["投递"]["id"]
ck("确认即武装可冲", r["投递"]["armed"] == "是" and r["投递"]["冲投资格"] == "可冲")
f = post("/投递廊/冲", {"投递ID": d1})
ck("直接冲出收条", f["结果"] == "已投" and f["收条"]["code"] == "OK")

# 拨位换面
post("/规钉页", {"异常义务": "挂起待武装"})
ck("第三档拒拨", post("/规钉页", {"异常义务": "乱来"})["结果"] == "拒拨")
s = post("/会话簿/开", {"端ID": 1, "客户端号": "http-smoke"})
post("/附着条", {"会话ID": s["id"], "主题": "edge/jia/lwt-abn", "载荷": "x"})
r = post("/离线槌", {"会话ID": s["id"], "异常": True})
d2 = r["投递"]["id"]
ck("挂起确认未武装", r["投递"]["armed"] == "否" and r["投递"]["冲投资格"] == "待武装")
ck("未武装冲投拒", post("/投递廊/冲", {"投递ID": d2})["结果"] == "未武装拒投")
ck("未武装半投拒", post("/半投途/起", {"会话ID": s["id"]})["结果"] == "未武装拒半投")
a = post("/投递廊/武装", {"投递ID": d2})
ck("武装后可冲", a["投递"]["armed"] == "是" and a["投递"]["冲投资格"] == "可冲")
f = post("/投递廊/冲", {"投递ID": d2})
ck("武装后冲成功", f["结果"] == "已投" and f["收条"]["detail"] == "主题edge/jia/lwt-abn")

# 事件读分流
kinds = {}
for e in get("/事件读")["列表"]:
    kinds.setdefault(e["kind"], 0)
    kinds[e["kind"]] += 1
ck("异常确认与武装分开成事件", kinds.get("异常确认", 0) >= 2 and kinds.get("武装", 0) == 1)

# 乙旁读不变
yi_after = {w["id"]: w for w in get("/遗言格", 端ID=2)["列表"]}[2]
ck("乙主题旁读前后相同", yi_before["topic"] == yi_after["topic"] == "edge/jia/lwt-abn"
   and yi_after["state"] == "已附着")

# 互证、收条、总览口径
v = get("/互证屏", 端ID=1)
ck("互证在途回落且含两收条", v["在途"] == 0 and v["待武装"] == 0 and v["收条数"] == 2)
ov = get("/总览", 端ID=1)
ck("总览带待武装单元", "待武装条数" in ov)
ck("收条栏两条", len(get("/收条栏")["列表"]) == 2)

print(f"\nHTTP 冒烟通过：{ok} 项")
