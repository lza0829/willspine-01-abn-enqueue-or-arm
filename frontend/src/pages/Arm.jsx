import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { formatResult } from "../format";

export default function Arm() {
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
  const arm = async () => {
    setMsg(formatResult(await api.arm({ 投递ID: tid })));
    await load();
  };
  return (
    <div>
      <h1>武装页</h1>
      <p className="lead">
        挂起待武装档的产品步骤：把待武装的待投投递推到可冲。武装是可提交动作，完成前后冲投资格会当场翻转。
        立刻欠义务档的投递确认时已武装，无需再走这里。
      </p>
      <div className="panel" style={{ marginBottom: 12 }}>
        规钉旁读 · 当前异常义务档：<b>{pol?.abn_obligation || "-"}</b>
        （旁读代替不了<Link to="/policy">规钉页拨位</Link>）·
        <Link to="/deliveries"> 回投递廊</Link>
      </div>
      <div className="row">
        <label>端ID<input type="number" value={did} onChange={(e) => setDid(+e.target.value || 1)} /></label>
        <label>投递ID<input type="number" value={tid} onChange={(e) => setTid(+e.target.value || 1)} /></label>
        <button onClick={arm}>提交武装</button>
        <button className="secondary" onClick={load}>刷新</button>
      </div>
      <div className="panel">
        <table>
          <thead>
            <tr><th>ID</th><th>主题</th><th>状态</th><th>武装</th><th>冲投资格</th><th>原因</th><th>时间</th></tr>
          </thead>
          <tbody>
            {list.map((d) => (
              <tr key={d.id}>
                <td>{d.id}</td><td>{d.topic}</td><td>{d.state}</td>
                <td>{d.armed}</td><td>{d.冲投资格}</td><td>{d.reason}</td><td>{d.at}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {msg && <div className="msg">{msg}</div>}
    </div>
  );
}
