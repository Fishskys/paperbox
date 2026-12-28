import { Alert, Button, Form, Input, InputNumber, Modal, Progress, Space, Spin, Switch, Table, Tag, Tooltip } from "antd";
import { ArchiveRestore, Download, Plus, RefreshCw, Trash2, Upload } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { authHeaders, errorMessage, post, request, useCredentialRevision } from "../api";
import { Failure, PageHeader } from "../components";

const base = "/api/admin/backups";
const kinds = { manual: "手动", scheduled: "定时", imported: "导入", safety: "恢复前" };
interface Row { id: string; kind: keyof typeof kinds; size: number; version: string; created: string; documents: number }
interface Schedule { enabled: boolean; time: string; keep: number }
interface Inventory { schedule: Schedule; busy: boolean; failed: boolean; message: string; backups: Row[]; server_time: string;
  operation?: string; elapsed_seconds?: number; progress?: { completed: number; total: number; unit: string } | null }

function TaskStatus({ data }: { data: Inventory }) {
  const { busy, failed, message, elapsed_seconds: seconds, progress } = data;
  const percent = progress && Math.min(100, Math.floor(100 * progress.completed / progress.total));
  return <Alert type={failed ? "error" : busy ? "info" : "success"} showIcon icon={busy ? <Spin size="small" /> : undefined}
    title={<Space wrap><strong>{message}</strong>
      {seconds != null && <span>{busy ? "已用时" : "用时"} {Math.floor(seconds / 60)} 分 {seconds % 60} 秒</span>}
    </Space>}
    description={busy && progress && <>
      <span>当前阶段：{progress.completed.toLocaleString()} / {progress.total.toLocaleString()} {progress.unit}</span>
      <Progress percent={percent ?? 0} status="active" />
    </>} />;
}

async function download(row: Row) {
  const url = `${base}/${row.id}/export`;
  const headers = authHeaders();
  if (!Object.keys(headers).length) {
    const link = document.createElement("a"); link.href = url; link.download = `${row.id}.pbbackup`; link.click(); return;
  }
  const picker = (window as Window & { showSaveFilePicker?: (options: { suggestedName: string }) => Promise<FileSystemFileHandle> }).showSaveFilePicker;
  const handle = await picker?.call(window, { suggestedName: `${row.id}.pbbackup` });
  const response = await fetch(url, { headers });
  if (!response.ok || !response.body) throw new Error("无法导出备份，请检查权限和备份状态");
  if (handle) return response.body.pipeTo(await handle.createWritable());
  const link = document.createElement("a"); link.href = URL.createObjectURL(await response.blob());
  link.download = `${row.id}.pbbackup`; link.click(); setTimeout(() => URL.revokeObjectURL(link.href), 60000);
}

export default function Backups() {
  const [data, setData] = useState<Inventory>();
  const [refresh, reload] = useState(0);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [pending, setPending] = useState(false);
  const [starting, setStarting] = useState(false);
  const [pollError, setPollError] = useState("");
  const [restore, setRestore] = useState<Row>();
  const [deleting, setDeleting] = useState<Row>();
  const [confirm, setConfirm] = useState("");
  const file = useRef<HTMLInputElement>(null);
  const poll = useRef<AbortController | null>(null);
  const revision = useCredentialRevision();
  const busy = pending || starting || data?.busy || !!pollError;
  useEffect(() => {
    const controller = new AbortController();
    poll.current = controller;
    let timer: number;
    async function load() {
      if (controller.signal.aborted) return;
      try {
        const value = await request<Inventory>(base, { signal: controller.signal });
        if (controller.signal.aborted) return;
        setData(value); setStarting(false); setPollError("");
        timer = window.setTimeout(load, value.busy ? 2000 : 30000);
      } catch (e) {
        if (controller.signal.aborted) return;
        setPollError(`${errorMessage(e)}，正在重新获取备份状态`);
        timer = window.setTimeout(load, 2000);
      }
    }
    void load();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [refresh, revision]);
  async function createBackup() {
    poll.current?.abort();
    setStarting(true); setError(""); setNotice("");
    try { await post(base, {}); }
    catch (e) { setStarting(false); setError(errorMessage(e)); }
    finally { reload(n => n + 1); }
  }
  async function run(action: () => Promise<unknown>, success = "") {
    setPending(true); setError(""); setNotice("");
    try { await action(); setNotice(success); reload(n => n + 1); }
    catch (e) { if (!(e instanceof DOMException && e.name === "AbortError")) setError(errorMessage(e)); }
    finally { setPending(false); }
  }
  return <Space orientation="vertical" size="middle" style={{ width: "100%", display: "flex" }}>
    <PageHeader title="备份与恢复" />
    <Space wrap>
      <Button type="primary" icon={<Plus size={16} />} loading={starting || (data?.busy && data.operation === "manual")} disabled={!data || busy} onClick={() => void createBackup()}>新建备份</Button>
      <Button icon={<Upload size={16} />} disabled={!data || busy} onClick={() => file.current?.click()}>导入备份</Button>
      <input ref={file} type="file" hidden accept=".pbbackup" onChange={event => {
        const body = event.target.files?.[0]; event.target.value = "";
        if (body) void run(() => request(`${base}/import`, { method: "POST", body, headers: { "Content-Type": "application/octet-stream" } }, 7200000), "备份已导入");
      }} />
      <Tooltip title="刷新"><Button aria-label="刷新备份" disabled={starting} icon={<RefreshCw size={16} />} onClick={() => { setError(""); reload(n => n + 1); }} /></Tooltip>
    </Space>
    <Alert type="info" showIcon title="备份包含业务数据库、运行配置、解析产物及全文和向量索引，不含 PDF 原件。备份和恢复期间暂停业务访问。" />
    {error && <Failure message={error} />}
    {notice && <Alert type="success" showIcon title={notice} />}
    {pollError && <Alert type="warning" showIcon title={pollError} />}
    <div role="status">{starting ? <Space><Spin size="small" />正在提交备份任务</Space> : data?.message && <TaskStatus data={data} />}</div>
    {data && <Form layout="inline" initialValues={data.schedule} key={JSON.stringify(data.schedule)} style={{ rowGap: 12 }}
      onFinish={(values: Schedule) => void run(() => post(`${base}/schedule`, values), "定时设置已保存")}>
      <Form.Item name="enabled" label="定时备份" valuePropName="checked"><Switch /></Form.Item>
      <Form.Item name="time" label={`每日（服务器时间 ${data.server_time.slice(-6)}）`} rules={[{ required: true }]}><Input type="time" /></Form.Item>
      <Form.Item name="keep" label="保留份数" rules={[{ required: true }]}><InputNumber min={1} max={365} precision={0} /></Form.Item>
      <Button htmlType="submit" disabled={busy}>保存计划</Button>
    </Form>}
    <Table<Row> rowKey="id" dataSource={data?.backups} scroll={{ x: 840 }} loading={pending || (!data && !error)} locale={{ emptyText: "暂无备份" }}
      columns={[
        { title: "备份日期", render: (_, row) => new Date(row.created).toLocaleString() },
        { title: "类型", render: (_, row) => <Tag>{kinds[row.kind]}</Tag> },
        { title: "版本", dataIndex: "version" }, { title: "索引文档", dataIndex: "documents" },
        { title: "大小", render: (_, row) => `${(row.size / 1048576).toFixed(2)} MiB` },
        { title: "操作", render: (_, row) => <Space>
          <Button icon={<Download size={15} />} disabled={busy} onClick={() => void run(() => download(row))}>导出</Button>
          <Button icon={<ArchiveRestore size={15} />} disabled={busy} onClick={() => { setRestore(row); setConfirm(""); }}>恢复</Button>
          <Button danger icon={<Trash2 size={15} />} disabled={busy} onClick={() => setDeleting(row)}>删除</Button>
        </Space> },
      ]} />
    <Modal title="删除备份" open={!!deleting} cancelText="取消" okText="永久删除" okButtonProps={{ danger: true, disabled: busy }}
      onCancel={() => setDeleting(undefined)} onOk={() => {
        if (deleting) void run(() => request(`${base}/${deleting.id}`, { method: "DELETE" }), "备份已删除");
        setDeleting(undefined);
      }}>
      {deleting && <p>{new Date(deleting.created).toLocaleString()} · {kinds[deleting.kind]}备份 · {(deleting.size / 1048576).toFixed(2)} MiB</p>}
      <p>此操作仅删除服务器上的这份备份，不影响当前论文库，删除后无法撤销。</p>
    </Modal>
    <Modal title="从备份恢复" open={!!restore} cancelText="取消" okText="确认恢复" okButtonProps={{ danger: true, disabled: confirm !== "RESTORE" || busy }}
      onCancel={() => setRestore(undefined)} onOk={() => {
        if (restore) void run(() => post(`${base}/${restore.id}/restore`, { confirm }));
        setRestore(undefined);
      }}>
      <p>将先创建安全备份，再用 {restore && new Date(restore.created).toLocaleString()} 的数据覆盖当前业务库、运行配置、同名解析产物和活动索引。无法找回已永久删除的 PDF。</p>
      <Input aria-label="恢复确认" placeholder="输入 RESTORE 确认" value={confirm} onChange={e => setConfirm(e.target.value)} />
    </Modal>
  </Space>;
}
