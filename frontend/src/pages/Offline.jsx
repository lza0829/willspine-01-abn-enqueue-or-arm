import React, { useEffect, useState } from "react";
import { api } from "../api";
import { formatResult } from "../format";

export default function Offline() {
  const [sid, setSid] = useState(1);
  const [abn, setAbn] = useState("是");
  const [pol, setPol] = useState(null);
  const [msg, setMsg] = useState("");
  useEffect(() => { api.policy().then(setPol).catch(console.error); }, []);
  const go = async () => {
    setMsg(formatResult(await api.offline({ 会话ID: sid, 异常: abn === "是" })));
  };
  return (
    <div>
      <h1>离线槌</h1>
      <p className="lead">
        标记会话离线。异常断开且规钉允许自动投递时，会把附着遗言推进投递廊并欠下投递义务；
        主动卸线则遗言作废，两档都不推进可冲成功。
      </p>
      <div className="panel" style={{ marginBottom: 12 }}>
        规钉旁读 · 当前异常义务档：<b>{pol?.abn_obligation || "-"}</b>
        （立刻欠义务确认即武装可直接冲；挂起待武装确认后须先武装，事件读会分开记异常确认与武装）
      </div>
      <div className="row">
        <label>会话ID<input type="number" value={sid} onChange={(e) => setSid(+e.target.value || 1)} /></label>
        <label>异常断开
          <select value={abn} onChange={(e) => setAbn(e.target.value)}>
            <option value="是">是</option>
            <option value="否">否（主动卸线）</option>
          </select>
        </label>
        <button onClick={go}>打离线</button>
      </div>
      {msg && <div className="msg">{msg}</div>}
    </div>
  );
}
