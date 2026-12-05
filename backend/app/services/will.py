from __future__ import annotations
from app.db import db
from app.services.common import now, row, rows

# 异常义务轴只许两档：
#   立刻欠义务 —— 异常确认落投递即武装，不经额外步骤就能冲出本主题成功收条
#   挂起待武装 —— 异常确认先欠义务但不武装，武装完成前冲投/半投一律拒，武装后才允许冲成功
OBLIGATION_IMMEDIATE = "立刻欠义务"
OBLIGATION_SUSPENDED = "挂起待武装"
OBLIGATION_MODES = (OBLIGATION_IMMEDIATE, OBLIGATION_SUSPENDED)


def _armed_on_confirm(pol: dict) -> str:
    """异常确认落地时，投递的初始武装态。"""
    return "是" if pol.get("abn_obligation") == OBLIGATION_IMMEDIATE else "否"


def _qualification(d: dict) -> str:
    """冲投资格：待投且已武装才可冲；挂起未武装只能先武装；半投中的笔在途中。"""
    if d["state"] == "半投":
        return "在途中"
    if d["state"] != "待投":
        return "无待投"
    return "可冲" if d.get("armed") == "是" else "待武装"


def overview(device_id: int = 1) -> dict:
    with db() as conn:
        d = row(conn.execute("SELECT * FROM devices WHERE id=?", (device_id,)).fetchone())
        pol = row(conn.execute("SELECT * FROM policy WHERE id=1").fetchone())
        online = conn.execute(
            "SELECT COUNT(*) AS c FROM sessions WHERE device_id=? AND state='在线'",
            (device_id,),
        ).fetchone()["c"]
        pending = conn.execute(
            "SELECT COUNT(*) AS c FROM deliveries WHERE device_id=? AND state='待投'",
            (device_id,),
        ).fetchone()["c"]
        unarmed = conn.execute(
            "SELECT COUNT(*) AS c FROM deliveries WHERE device_id=? AND state='待投' AND armed='否'",
            (device_id,),
        ).fetchone()["c"]
        wills = conn.execute(
            "SELECT COUNT(*) AS c FROM wills WHERE device_id=? AND state='已附着'",
            (device_id,),
        ).fetchone()["c"]
        return {
            "端": d,
            "规钉": pol,
            "在线会话": online,
            "待投条数": pending,
            "待武装条数": unarmed,
            "附着遗言": wills,
        }


def list_devices() -> list[dict]:
    with db() as conn:
        return rows(conn.execute("SELECT * FROM devices ORDER BY id").fetchall())


def list_sessions(device_id: int | None = None) -> list[dict]:
    with db() as conn:
        if device_id is None:
            return rows(conn.execute("SELECT * FROM sessions ORDER BY id DESC LIMIT 60").fetchall())
        return rows(
            conn.execute(
                "SELECT * FROM sessions WHERE device_id=? ORDER BY id DESC LIMIT 60",
                (device_id,),
            ).fetchall()
        )


def open_session(device_id: int, client_id: str) -> dict:
    with db() as conn:
        pol = row(conn.execute("SELECT * FROM policy WHERE id=1").fetchone())
        if pol.get("freeze") == "是":
            return {"结果": "冻结拒开", "说明": "规钉冻结中"}
        cur = conn.execute(
            "INSERT INTO sessions(device_id, client_id, state, attached_will_id, opened_at) VALUES (?,?,?,?,?)",
            (device_id, client_id, "在线", None, now()),
        )
        sid = cur.lastrowid
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (device_id, "开会话", f"{client_id}#{sid}", now()),
        )
        return row(conn.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone())


def list_wills(device_id: int | None = None) -> list[dict]:
    with db() as conn:
        if device_id is None:
            ws = rows(conn.execute("SELECT * FROM wills ORDER BY id DESC LIMIT 60").fetchall())
        else:
            ws = rows(
                conn.execute(
                    "SELECT * FROM wills WHERE device_id=? ORDER BY id DESC LIMIT 60",
                    (device_id,),
                ).fetchall()
            )
        # 遗言旁读：把关联投递的冲投资格带回，旁读只作说明，资格裁决仍以投递廊武装态为准
        for w in ws:
            d = conn.execute(
                "SELECT * FROM deliveries WHERE will_id=? ORDER BY id DESC LIMIT 1",
                (w["id"],),
            ).fetchone()
            if d:
                dd = row(d)
                w["投递状态"] = dd["state"]
                w["冲投资格"] = _qualification(dd)
            else:
                w["投递状态"] = None
                w["冲投资格"] = "无投递"
        return ws


def attach_will(session_id: int, topic: str, payload: str, qos: int = 1, retain: str = "否") -> dict:
    with db() as conn:
        pol = row(conn.execute("SELECT * FROM policy WHERE id=1").fetchone())
        if pol.get("freeze") == "是":
            return {"结果": "冻结拒附", "说明": "规钉冻结中"}
        sess = row(conn.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone())
        if not sess:
            return {"结果": "无会话", "说明": f"会话{session_id}不存在"}
        if sess["state"] != "在线":
            return {"结果": "拒附", "说明": "仅在线会话可附着遗言"}
        cur = conn.execute(
            "INSERT INTO wills(device_id, session_id, topic, payload, qos, retain, state, at) VALUES (?,?,?,?,?,?,?,?)",
            (sess["device_id"], session_id, topic, payload, qos, retain, "已附着", now()),
        )
        wid = cur.lastrowid
        conn.execute("UPDATE sessions SET attached_will_id=? WHERE id=?", (wid, session_id))
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (sess["device_id"], "附着", f"会话{session_id}->遗言{wid}:{topic}", now()),
        )
        return row(conn.execute("SELECT * FROM wills WHERE id=?", (wid,)).fetchone())


def mark_offline(session_id: int, abnormal: bool = True) -> dict:
    with db() as conn:
        pol = row(conn.execute("SELECT * FROM policy WHERE id=1").fetchone())
        if pol.get("freeze") == "是":
            return {"结果": "冻结拒断", "说明": "规钉冻结中"}
        sess = row(conn.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone())
        if not sess:
            return {"结果": "无会话", "说明": f"会话{session_id}不存在"}
        if sess["state"] != "在线":
            return {"结果": "已离线", "会话": sess}
        reason = "异常断开" if abnormal else "主动卸线"
        conn.execute(
            "UPDATE sessions SET state=?, closed_at=? WHERE id=?",
            ("离线", now(), session_id),
        )
        delivery = None
        # 异常义务：自动投递负责确认时是否落投递义务；落投递后的武装态由异常义务档裁决，
        # 自动投递与冻结开闭都顶替不了这根轴。
        if abnormal and pol.get("auto_fire") == "是" and sess.get("attached_will_id"):
            will = row(
                conn.execute("SELECT * FROM wills WHERE id=?", (sess["attached_will_id"],)).fetchone()
            )
            if will and will["state"] == "已附着":
                armed = _armed_on_confirm(pol)
                cur = conn.execute(
                    "INSERT INTO deliveries(will_id, session_id, device_id, topic, payload, state, armed, reason, at) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (
                        will["id"],
                        session_id,
                        sess["device_id"],
                        will["topic"],
                        will["payload"],
                        "待投",
                        armed,
                        reason,
                        now(),
                    ),
                )
                did = cur.lastrowid
                conn.execute(
                    "UPDATE wills SET state=? WHERE id=?",
                    ("待武装" if armed == "否" else "待投", will["id"]),
                )
                delivery = row(conn.execute("SELECT * FROM deliveries WHERE id=?", (did,)).fetchone())
                delivery["冲投资格"] = _qualification(delivery)
        elif not abnormal and sess.get("attached_will_id"):
            # 旁证 vol-abn-hand：主动卸线不欠投递义务，两档都不得推进到可冲成功
            conn.execute(
                "UPDATE wills SET state=? WHERE id=?",
                ("卸线作废", sess["attached_will_id"]),
            )
        # 事件读把「异常确认」与「武装」分开：确认落地只记异常确认，武装另有独立事件
        kind = "异常确认" if abnormal else "离线"
        detail = f"会话{session_id}:{reason}"
        if delivery is not None:
            detail += f";投递{delivery['id']};武装={delivery['armed']};义务档={pol.get('abn_obligation')}"
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (sess["device_id"], kind, detail, now()),
        )
        sess2 = row(conn.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone())
        return {
            "结果": "已离线",
            "会话": sess2,
            "投递": delivery,
            "原因": reason,
            "异常义务": pol.get("abn_obligation"),
        }


def list_deliveries(device_id: int | None = None) -> list[dict]:
    with db() as conn:
        if device_id is None:
            ds = rows(conn.execute("SELECT * FROM deliveries ORDER BY id DESC LIMIT 80").fetchall())
        else:
            ds = rows(
                conn.execute(
                    "SELECT * FROM deliveries WHERE device_id=? ORDER BY id DESC LIMIT 80",
                    (device_id,),
                ).fetchall()
            )
        for d in ds:
            d["冲投资格"] = _qualification(d)
        return ds


def arm_delivery(delivery_id: int) -> dict:
    """挂起档的武装产品步骤：把待武装的待投投递推到可冲。可提交、留事件。"""
    with db() as conn:
        pol = row(conn.execute("SELECT * FROM policy WHERE id=1").fetchone())
        if pol.get("freeze") == "是":
            return {"结果": "冻结拒武", "说明": "规钉冻结中"}
        d = row(conn.execute("SELECT * FROM deliveries WHERE id=?", (delivery_id,)).fetchone())
        if not d:
            return {"结果": "无投递", "说明": f"投递{delivery_id}不存在"}
        if d["state"] != "待投":
            return {"结果": "不可武装", "投递": d}
        if d.get("armed") == "是":
            return {"结果": "已武装", "投递": d}
        conn.execute("UPDATE deliveries SET armed=? WHERE id=?", ("是", delivery_id))
        conn.execute("UPDATE wills SET state=? WHERE id=?", ("待投", d["will_id"]))
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (
                d["device_id"],
                "武装",
                f"投递{delivery_id}:挂起待武装->已武装;主题{d['topic']}",
                now(),
            ),
        )
        out = row(conn.execute("SELECT * FROM deliveries WHERE id=?", (delivery_id,)).fetchone())
        out["冲投资格"] = _qualification(out)
        return {"结果": "已武装", "投递": out}


def flush_delivery(delivery_id: int) -> dict:
    with db() as conn:
        pol = row(conn.execute("SELECT * FROM policy WHERE id=1").fetchone())
        if pol.get("freeze") == "是":
            return {"结果": "冻结拒投", "说明": "规钉冻结中"}
        d = row(conn.execute("SELECT * FROM deliveries WHERE id=?", (delivery_id,)).fetchone())
        if not d:
            return {"结果": "无投递", "说明": f"投递{delivery_id}不存在"}
        if d["state"] != "待投":
            return {"结果": "不可投", "投递": d}
        if d.get("armed") != "是":
            # 挂起未武装：确认后到武装完成前，冲投失败（拒绝冲出成功收条）
            conn.execute(
                "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
                (d["device_id"], "冲投拒", f"投递{delivery_id}:未武装不可冲", now()),
            )
            d["冲投资格"] = _qualification(d)
            return {"结果": "未武装拒投", "说明": "挂起待武装档须先武装才能冲成功", "投递": d}
        conn.execute("UPDATE deliveries SET state=? WHERE id=?", ("已投", delivery_id))
        conn.execute(
            "UPDATE wills SET state=? WHERE id=?",
            ("已投", d["will_id"]),
        )
        cur = conn.execute(
            "INSERT INTO receipts(delivery_id, code, detail, at) VALUES (?,?,?,?)",
            (delivery_id, "OK", f"主题{d['topic']}", now()),
        )
        rid = cur.lastrowid
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (d["device_id"], "投递", f"投递{delivery_id}->收条{rid}", now()),
        )
        return {
            "结果": "已投",
            "投递": row(conn.execute("SELECT * FROM deliveries WHERE id=?", (delivery_id,)).fetchone()),
            "收条": row(conn.execute("SELECT * FROM receipts WHERE id=?", (rid,)).fetchone()),
        }


def void_delivery(delivery_id: int, reason: str = "作废") -> dict:
    with db() as conn:
        d = row(conn.execute("SELECT * FROM deliveries WHERE id=?", (delivery_id,)).fetchone())
        if not d:
            return {"结果": "无投递"}
        if d["state"] not in ("待投", "半投"):
            return {"结果": "不可作废", "投递": d}
        conn.execute(
            "UPDATE deliveries SET state=?, reason=? WHERE id=?",
            ("作废", reason, delivery_id),
        )
        conn.execute("UPDATE wills SET state=? WHERE id=?", ("作废", d["will_id"]))
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (d["device_id"], "作废投递", f"投递{delivery_id}:{reason}", now()),
        )
        return {
            "结果": "已作废",
            "投递": row(conn.execute("SELECT * FROM deliveries WHERE id=?", (delivery_id,)).fetchone()),
        }


def list_receipts(device_id: int | None = None) -> list[dict]:
    with db() as conn:
        if device_id is None:
            return rows(
                conn.execute(
                    """
                    SELECT r.* FROM receipts r
                    JOIN deliveries d ON d.id = r.delivery_id
                    ORDER BY r.id DESC LIMIT 80
                    """
                ).fetchall()
            )
        return rows(
            conn.execute(
                """
                SELECT r.* FROM receipts r
                JOIN deliveries d ON d.id = r.delivery_id
                WHERE d.device_id=?
                ORDER BY r.id DESC LIMIT 80
                """,
                (device_id,),
            ).fetchall()
        )


def reconnect(session_id: int, new_client_id: str | None = None) -> dict:
    with db() as conn:
        pol = row(conn.execute("SELECT * FROM policy WHERE id=1").fetchone())
        if pol.get("freeze") == "是":
            return {"结果": "冻结拒连", "说明": "规钉冻结中"}
        sess = row(conn.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone())
        if not sess:
            return {"结果": "无会话"}
        void_flag = pol.get("void_on_reconnect") == "是"
        pending = rows(
            conn.execute(
                "SELECT * FROM deliveries WHERE session_id=? AND state='待投'",
                (session_id,),
            ).fetchall()
        )
        actions = []
        if void_flag:
            for p in pending:
                conn.execute(
                    "UPDATE deliveries SET state=?, reason=? WHERE id=?",
                    ("作废", "重连作废", p["id"]),
                )
                conn.execute("UPDATE wills SET state=? WHERE id=?", ("作废", p["will_id"]))
                actions.append({"投递ID": p["id"], "动作": "作废"})
        else:
            # 不用重连清待投：武装态原样保留，重连不改变冲投资格
            for p in pending:
                actions.append(
                    {"投递ID": p["id"], "动作": "仍待投", "武装": p.get("armed", "是")}
                )
        cid = new_client_id or sess["client_id"]
        cur = conn.execute(
            "INSERT INTO sessions(device_id, client_id, state, attached_will_id, opened_at) VALUES (?,?,?,?,?)",
            (sess["device_id"], cid, "在线", None, now()),
        )
        new_sid = cur.lastrowid
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (
                sess["device_id"],
                "重连",
                f"旧{session_id}->新{new_sid};void={void_flag};pending={len(pending)}",
                now(),
            ),
        )
        return {
            "结果": "已重连",
            "旧会话": session_id,
            "新会话": row(conn.execute("SELECT * FROM sessions WHERE id=?", (new_sid,)).fetchone()),
            "规钉作废": "是" if void_flag else "否",
            "待投处置": actions,
        }


def get_policy() -> dict:
    with db() as conn:
        return row(conn.execute("SELECT * FROM policy WHERE id=1").fetchone())


def set_policy(**kwargs) -> dict:
    allowed = {"ttl_sec", "auto_fire", "void_on_reconnect", "abn_obligation", "freeze"}
    fields = {k: v for k, v in kwargs.items() if k in allowed and v is not None}
    if "abn_obligation" in fields and fields["abn_obligation"] not in OBLIGATION_MODES:
        return {"结果": "拒拨", "说明": f"异常义务只许两档：{'/'.join(OBLIGATION_MODES)}"}
    if not fields:
        return get_policy()
    sets = ", ".join(f"{k}=?" for k in fields)
    with db() as conn:
        conn.execute(f"UPDATE policy SET {sets} WHERE id=1", tuple(fields.values()))
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (1, '规钉', ?, ?)",
            (str(fields), now()),
        )
        return row(conn.execute("SELECT * FROM policy WHERE id=1").fetchone())


def list_inflight(device_id: int | None = None) -> list[dict]:
    with db() as conn:
        if device_id is None:
            return rows(conn.execute("SELECT * FROM inflight ORDER BY id DESC LIMIT 40").fetchall())
        return rows(
            conn.execute(
                """
                SELECT i.* FROM inflight i
                JOIN sessions s ON s.id = i.session_id
                WHERE s.device_id=?
                ORDER BY i.id DESC LIMIT 40
                """,
                (device_id,),
            ).fetchall()
        )


def half_start(session_id: int, kind: str = "投递") -> dict:
    with db() as conn:
        pol = row(conn.execute("SELECT * FROM policy WHERE id=1").fetchone())
        if pol.get("freeze") == "是":
            return {"结果": "冻结拒半投", "说明": "规钉冻结中"}
        sess = row(conn.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone())
        if not sess:
            return {"结果": "无会话"}
        snap = (
            f"ttl={pol['ttl_sec']};auto={pol['auto_fire']};void={pol['void_on_reconnect']};"
            f"abn={pol.get('abn_obligation')}"
        )
        pending = row(
            conn.execute(
                "SELECT * FROM deliveries WHERE session_id=? AND state='待投' ORDER BY id LIMIT 1",
                (session_id,),
            ).fetchone()
        )
        if pending and pending.get("armed") != "是":
            # 挂起未武装时在途不得因本笔抬头：半投同样受武装门槛约束
            return {
                "结果": "未武装拒半投",
                "说明": "挂起待武装档须先武装，未武装投递不得进入在途",
                "投递": {**pending, "冲投资格": _qualification(pending)},
            }
        target = f"delivery:{pending['id']}" if pending else f"session:{session_id}"
        if pending:
            conn.execute("UPDATE deliveries SET state=? WHERE id=?", ("半投", pending["id"]))
        cur = conn.execute(
            "INSERT INTO inflight(session_id, kind, target, state, policy_snap, at) VALUES (?,?,?,?,?,?)",
            (session_id, kind, target, "进行中", snap, now()),
        )
        hid = cur.lastrowid
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (sess["device_id"], "半投起", f"inflight{hid}:{target}", now()),
        )
        return row(conn.execute("SELECT * FROM inflight WHERE id=?", (hid,)).fetchone())


def half_finish(inflight_id: int, success: bool = True) -> dict:
    with db() as conn:
        inf = row(conn.execute("SELECT * FROM inflight WHERE id=?", (inflight_id,)).fetchone())
        if not inf:
            return {"结果": "无半投"}
        if inf["state"] != "进行中":
            return {"结果": "不可收", "半投": inf}
        sess = row(conn.execute("SELECT * FROM sessions WHERE id=?", (inf["session_id"],)).fetchone())
        new_state = "完成" if success else "失败回退"
        conn.execute("UPDATE inflight SET state=? WHERE id=?", (new_state, inflight_id))
        if inf["target"].startswith("delivery:"):
            did = int(inf["target"].split(":")[1])
            if success:
                conn.execute("UPDATE deliveries SET state=? WHERE id=?", ("已投", did))
                d = row(conn.execute("SELECT * FROM deliveries WHERE id=?", (did,)).fetchone())
                if d:
                    conn.execute("UPDATE wills SET state=? WHERE id=?", ("已投", d["will_id"]))
                    conn.execute(
                        "INSERT INTO receipts(delivery_id, code, detail, at) VALUES (?,?,?,?)",
                        (did, "OK", "半投收口", now()),
                    )
            else:
                conn.execute("UPDATE deliveries SET state=? WHERE id=?", ("待投", did))
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (sess["device_id"] if sess else 1, "半投收", f"inflight{inflight_id}:{new_state}", now()),
        )
        return {
            "结果": new_state,
            "半投": row(conn.execute("SELECT * FROM inflight WHERE id=?", (inflight_id,)).fetchone()),
        }


def list_events(device_id: int | None = None) -> list[dict]:
    with db() as conn:
        if device_id is None:
            return rows(conn.execute("SELECT * FROM events ORDER BY id DESC LIMIT 100").fetchall())
        return rows(
            conn.execute(
                "SELECT * FROM events WHERE device_id=? ORDER BY id DESC LIMIT 100",
                (device_id,),
            ).fetchall()
        )


def get_verify(device_id: int = 1) -> dict:
    with db() as conn:
        proj = rows(
            conn.execute(
                "SELECT * FROM verify_proj WHERE device_id=? ORDER BY id DESC LIMIT 20",
                (device_id,),
            ).fetchall()
        )
        online = conn.execute(
            "SELECT COUNT(*) AS c FROM sessions WHERE device_id=? AND state='在线'",
            (device_id,),
        ).fetchone()["c"]
        # 在途只认已武装、真正能冲的投递；挂起未武装的笔停在义务侧，不抬在途
        pending = conn.execute(
            "SELECT COUNT(*) AS c FROM deliveries WHERE device_id=? AND state IN ('待投','半投') AND armed='是'",
            (device_id,),
        ).fetchone()["c"]
        unarmed = conn.execute(
            "SELECT COUNT(*) AS c FROM deliveries WHERE device_id=? AND state='待投' AND armed='否'",
            (device_id,),
        ).fetchone()["c"]
        receipts = conn.execute(
            """
            SELECT COUNT(*) AS c FROM receipts r
            JOIN deliveries d ON d.id = r.delivery_id
            WHERE d.device_id=?
            """,
            (device_id,),
        ).fetchone()["c"]
        measured = f"在线{online}/在途{pending}/待武装{unarmed}/收条{receipts}"
        return {
            "投影列表": proj,
            "实测": measured,
            "在线": online,
            "在途": pending,
            "待武装": unarmed,
            "收条数": receipts,
        }


def set_verify(device_id: int, kind: str, projection: str) -> dict:
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO verify_proj(device_id, kind, projection, at) VALUES (?,?,?,?)",
            (device_id, kind, projection, now()),
        )
        vid = cur.lastrowid
        conn.execute(
            "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
            (device_id, "互证投影", f"{kind}:{projection}", now()),
        )
        return row(conn.execute("SELECT * FROM verify_proj WHERE id=?", (vid,)).fetchone())
