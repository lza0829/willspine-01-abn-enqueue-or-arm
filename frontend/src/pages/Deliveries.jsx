import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { formatResult } from "../format";

export default function Deliveries() {
  const [did, setDid] = useState(1);
  const [list, setList] = useState([]);
  const [tid, setTid] = useState(1);
  const [pol, setPol] = useState(null);
  const [msg, setMsg] = useState("");
  const load = async () => {
    const [d, p] = await Promise.all([api.deliveries(did), api.policy()]);
    setList(d.列表 || []);
    setPol(p);
  };
  useEffect(() => { load().catch(console.error); }, [did]);
  const flush = async () => {
    setMsg(formatResult(await api.flush({ 投递ID: tid })));
    await load();
  };
  const arm = async () => {
    setMsg(formatResult(await api.arm({ 投递ID: tid })));
    await load();
  };
  const voidD = async () => {
    setMsg(formatResult(await api.voidD({ 投递ID: tid, 原因: "人工作废" })));
    await load();
  };
  return (
    <div>
      <h1>投递廊</h1>
      <p className="lead">异常断开触发的遗言投递队列。可冲成已投，也可作废；挂起待武装档须先武装才能冲成功。</p>
      <div className="panel" style={{ marginBottom: 12 }}>
        规钉旁读 · 当前异常义务档：<b>{pol?.abn_obligation || "-"}</b>
        （旁读只展示当前档，拨位本身在<Link to="/policy">规钉页</Link>；另可进
        <Link to="/arm"> 武装页</Link>处理待武装投递）
      </div>
      <div className="row">
        <label>端ID<input type="number" value={did} onChange={(e) => setDid(+e.target.value || 1)} /></label>
        <label>投递ID<input type="number" value={tid} onChange={(e) => setTid(+e.target.value || 1)} /></label>
        <button onClick={flush}>冲投</button>
        <button onClick={arm}>武装</button>
        <button className="secondary" onClick={voidD}>作废</button>
        <button className="secondary" onClick={load}>刷新</button>
      </div>
      <div className="panel">
        <table>
          <thead>
            <tr><th>ID</th><th>遗言</th><th>会话</th><th>主题</th><th>状态</th><th>武装</th><th>冲投资格</th><th>原因</th><th>时间</th></tr>
          </thead>
          <tbody>
            {list.map((d) => (
              <tr key={d.id}>
                <td>{d.id}</td><td>{d.will_id}</td><td>{d.session_id}</td>
                <td>{d.topic}</td><td>{d.state}</td><td>{d.armed}</td>
                <td>{d.冲投资格}</td><td>{d.reason}</td><td>{d.at}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {msg && <div className="msg">{msg}</div>}
    </div>
  );
}
