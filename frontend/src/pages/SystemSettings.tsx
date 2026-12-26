import { Fragment, useEffect, useState } from "react";
import { useBlocker } from "react-router-dom";
import { Alert, App, Button, Empty, Input, InputNumber, Modal, Select, Spin, Switch, Tooltip } from "antd";
import { RefreshCw, RotateCcw, Save, Search, Undo2 } from "lucide-react";
import { errorMessage, request, useCredentialRevision } from "../api";
import ProviderEditor, { type Deployment, type Provider } from "./ProviderEditor";
import "./system-settings.css";

type Value = string | boolean | number | Provider[] | null;
type Field = {
  key: string; label: string; group: string; value: Value; options: string[];
  kind: "integer" | "number" | "boolean" | "string" | "secret" | "providers" | "provider";
  overridden: boolean; restart: boolean; pending: boolean;
  section?: string; deployment?: Deployment | null;
};
type View = {revision: string; fields: Field[]};
const reset = Symbol("reset");
const names: Record<string,string> = {native:"OpenSearch 原生", python:"Python 融合", length:"按长度", semantic:"语义切块", accurate:"精确", fast:"快速"};

export default function SystemSettings() {
  return <Editor key={useCredentialRevision()} />;
}

function Editor() {
  const { message, modal } = App.useApp();
  const [view, setView] = useState<View>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [version, reload] = useState(0);
  const [category, select] = useState("");
  const [query, search] = useState("");
  const [draft, setDraft] = useState<Record<string, Value | typeof reset>>({});
  const count = Object.keys(draft).length;
  const blocker = useBlocker(count > 0);
  useEffect(() => {
    const controller = new AbortController();
    request<View>("/api/settings", {signal:controller.signal}).then(setView).catch(e => {
      if (!controller.signal.aborted) setError(errorMessage(e));
    });
    return () => controller.abort();
  }, [version]);
  useEffect(() => {
    if (!count) return;
    const prevent = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", prevent);
    return () => window.removeEventListener("beforeunload", prevent);
  }, [count]);

  const fields = view?.fields ?? [];
  const byKey = Object.fromEntries(fields.map(f => [f.key,f]));
  const pending = fields.some(f => f.pending);
  const term = query.trim().toLowerCase();
  const matches = fields.filter(f => {
    const providers = f.kind === "providers" ? (value(f.key) as Provider[]).map(p => `${p.name} ${p.model}`) : [];
    return [f.group, f.section, f.label, f.key, f.deployment?.model, ...providers].join(" ").toLowerCase().includes(term);
  });
  const groups = [...new Set(matches.map(f => f.group))];
  const active = groups.includes(category) ? category : groups[0];
  const visible = matches.filter(f => f.group === active);
  const connection = (f: Field) => f.kind === "providers" || f.kind === "provider" || f.key === "rerank_enabled";
  const section = (f: Field) => active === "模型提供商" && !connection(f) ? `${f.section}参数` : f.section;
  if (active === "模型提供商") visible.sort((a,b) => Number(connection(b)) - Number(connection(a)));
  function value(key: string) {
    const change = draft[key];
    return change === reset || change === undefined ? byKey[key]?.value : change;
  }
  function change(key: string, next?: Value | typeof reset) {
    setDraft(old => {
      const updated = {...old};
      if (next === undefined || next === byKey[key].value) delete updated[key];
      else updated[key] = next;
      return updated;
    });
  }
  async function save() {
    setBusy(true);
    setError("");
    try {
      const result = await request<View>("/api/settings", {
        method:"PATCH", headers:{"Content-Type":"application/json"},
        body:JSON.stringify({ revision:view?.revision, changes:Object.fromEntries(Object.entries(draft).filter(([,v])=>v!==reset)),
          reset:Object.keys(draft).filter(k=>draft[k]===reset) }),
      });
      setView(result);
      setDraft({});
      message.success("系统配置已保存");
    } catch (e) { setError(errorMessage(e)); }
    finally { setBusy(false); }
  }
  function control(f: Field) {
    const {key, kind, label} = f;
    const v = value(key);
    const update = (n: Value) => change(key, n);
    if (draft[key] === reset) return <span>保存后恢复部署值</span>;
    if (kind === "providers") return <ProviderEditor rows={v as Provider[]} vector={key === "embedding_providers"}
      deployment={f.deployment} selected={String(value(key.slice(0,-1)) ?? "")}
      onChange={(rows, previous, next) => {
        update(rows);
        const selector = key.slice(0,-1);
        if (previous && value(selector) === previous) change(selector, next);
      }}/>;
    if (kind === "boolean") return <Switch aria-label={label} checked={!!v} onChange={update}/>;
    if (kind === "integer" || kind === "number") return <InputNumber aria-label={label} min={0} step={kind === "integer" ? 1 : 0.1}
      precision={kind === "integer" ? 0 : undefined} value={v as number} onChange={update}/>;
    if (kind === "secret") return <Input.Password aria-label={label} autoComplete="new-password" placeholder={f.value ? "已配置，留空不变" : "未配置"}
      value={typeof v === "string" ? v : ""} onChange={e => change(key,e.target.value || undefined)}/>;
    if (kind === "provider" || f.options.length) {
      const deployed = byKey[key+"s"]?.deployment;
      const options = kind === "provider" ? [{value:"",label:deployed ? `部署连接 · ${deployed.model}` : "未选择"}, ...(value(key+"s") as Provider[]).map(p => ({value:p.name,label:p.name}))]
        : f.options.map(option => ({value:option, label:names[option] ?? option}));
      return <Select aria-label={label} value={String(v)} options={options} onChange={update}/>;
    }
    return <Input aria-label={label} value={String(v)} onChange={e => update(e.target.value)}/>;
  }
  const refresh = () => { setView(undefined); setDraft({}); setError(""); reload(version+1); };
  return <section className="page runtime-settings">
    <header className="page-header"><div><h1>系统配置</h1>
      {pending && <p>部分配置待重启 API 后生效</p>}</div>
      <div className="page-actions">
        <Tooltip title="重新加载"><Button aria-label="重新加载" disabled={busy} icon={<RefreshCw size={16}/>} onClick={() => count ? modal.confirm({title:"丢弃草稿并重新加载？",onOk:refresh}) : refresh()}/></Tooltip>
        <Button disabled={!count || busy} onClick={() => {setDraft({});setError("");}}>放弃修改</Button>
        <Button type="primary" loading={busy} disabled={!count} icon={<Save size={16}/>} onClick={() =>
          Object.keys(draft).some(k => k.startsWith("cleanup_")) ? modal.confirm({title:"确认更改清理策略？", content:"自动清理会按新的保留期限删除过期数据。",onOk:save}) : save()}>保存</Button>
      </div>
    </header>
    {error && <Alert type="error" showIcon title={error}/>}
    {!view && !error && <Spin/>}
    {view && <div className="settings-layout">
      <aside><Input aria-label="搜索配置" placeholder="搜索配置" allowClear prefix={<Search size={15}/>} value={query} onChange={e=>search(e.target.value)}/>
        <nav aria-label="配置分类">{groups.map(group => {
          const list = matches.filter(f => f.group === group);
          return <button key={group} aria-current={active === group} onClick={() => select(group)}>{group}{list.some(f => f.key in draft) && <span>未保存</span>}</button>;
        })}</nav>
        {groups.length > 0 && <Select aria-label="配置分类" value={active} options={groups.map(value=>({value,label:value}))} onChange={select}/>}
      </aside>
      <div className="settings-fields" inert={busy}>
        {!active ? <Empty description="没有匹配的配置"/> : <h2>{active}</h2>}
        {visible.some(f => f.key === "embedding_providers") && <Alert type="warning" showIcon title="更换模型或维度前，请确认索引兼容性。保存不会自动重建索引。"/>}
        {visible.map((f, i) => {
          const dirty = f.key in draft;
          const action = dirty ? "撤销修改" : "恢复部署值";
          return <Fragment key={f.key}>
            {section(f) && (!i || section(visible[i-1]) !== section(f)) && <h3>{section(f)}</h3>}
            <div className={`setting-row ${dirty ? "dirty" : ""} ${f.kind}`}>
            <div><strong>{f.label}</strong><small>{f.key.toUpperCase()}</small>
              <small>{dirty ? "未保存 · " : f.overridden ? "自定义 · " : ""}{f.pending ? "待重启 API" : f.restart ? "重启 API 后生效" : "保存后生效"}</small></div>
            <div className="setting-input">{control(f)}</div>
            <div>{(dirty || f.overridden) && <Tooltip title={action}><Button type="text" aria-label={`${action} ${f.label}`} icon={dirty ? <Undo2 size={16}/> : <RotateCcw size={16}/>}
              onClick={()=>change(f.key,dirty ? undefined : reset)}/></Tooltip>}</div>
          </div></Fragment>;
        })}
      </div>
    </div>}
    <Modal open={blocker.state === "blocked"} title="放弃未保存的配置？" okText="放弃并离开" onOk={()=>blocker.proceed?.()} onCancel={()=>blocker.reset?.()}/>
  </section>;
}
