import React, { useEffect, useState } from "react";
import { api } from "../api";
import { formatResult } from "../format";

export default function Policy() {
  const [pol, setPol] = useState(null);
  const [ttl, setTtl] = useState(300);
  const [auto, setAuto] = useState("是");
  const [voidR, setVoidR] = useState("否");
  const [obligation, setObligation] = useState("立刻欠义务");
  const [freeze, setFreeze] = useState("否");
  const [msg, setMsg] = useState("");
  const load = async () => {
    const p = await api.policy();
    setPol(p);
    setTtl(p.ttl_sec);
    setAuto(p.auto_fire);
    setVoidR(p.void_on_reconnect);
    setObligation(p.abn_obligation || "立刻欠义务");
    setFreeze(p.freeze);
  };
  useEffect(() => { load().catch(console.error); }, []);
  const save = async () => {
    setMsg(formatResult(await api.setPolicy({
      TTL秒: ttl, 自动投递: auto, 重连作废: voidR, 异常义务: obligation, 冻结: freeze,
    })));
    await load();
  };
  return (
    <div>
      <h1>规钉页</h1>
      <p className="lead">
        遗嘱 TTL、异常是否自动投递、重连是否作废、全局冻结，以及异常义务轴。
        半投途会把当时快照钉住。自动投递、冻结开闭顶替不了异常义务拨位。
      </p>
      <div className="row">
        <label>TTL秒<input type="number" value={ttl} onChange={(e) => setTtl(+e.target.value || 0)} /></label>
        <label>自动投递
          <select value={auto} onChange={(e) => setAuto(e.target.value)}>
            <option value="是">是</option><option value="否">否</option>
          </select>
        </label>
        <label>重连作废
          <select value={voidR} onChange={(e) => setVoidR(e.target.value)}>
            <option value="否">否</option><option value="是">是</option>
          </select>
        </label>
        <label>异常义务
          <select value={obligation} onChange={(e) => setObligation(e.target.value)}>
            <option value="立刻欠义务">立刻欠义务</option>
            <option value="挂起待武装">挂起待武装</option>
          </select>
        </label>
        <label>冻结
          <select value={freeze} onChange={(e) => setFreeze(e.target.value)}>
            <option value="否">否</option><option value="是">是</option>
          </select>
        </label>
        <button onClick={save}>保存</button>
        <button className="secondary" onClick={load}>刷新</button>
      </div>
      <div className="panel" style={{ marginTop: 12 }}>
        <strong>异常义务（只许两档，混用会让冲投成败乱）：</strong>
        <ul style={{ margin: "8px 0 0 18px" }}>
          <li><b>立刻欠义务</b>：异常确认落投递即武装，不经额外步骤就能冲出本主题成功收条。</li>
          <li><b>挂起待武装</b>：确认后先欠义务但不武装，武装完成前冲投/半投一律拒；武装是可提交的产品步骤，武装后才允许冲成功。</li>
        </ul>
      </div>
      {pol && (
        <div className="kpi">
          <div className="cell"><div className="n">{pol.ttl_sec}</div><div className="l">TTL秒</div></div>
          <div className="cell"><div className="n">{pol.auto_fire}</div><div className="l">自动投递</div></div>
          <div className="cell"><div className="n">{pol.void_on_reconnect}</div><div className="l">重连作废</div></div>
          <div className="cell"><div className="n">{pol.abn_obligation || "-"}</div><div className="l">异常义务</div></div>
          <div className="cell"><div className="n">{pol.freeze}</div><div className="l">冻结</div></div>
        </div>
      )}
      {msg && <div className="msg">{msg}</div>}
    </div>
  );
}
