import { useState } from "react";
import { App, Button, Checkbox, Form, Input, InputNumber, Modal, Popconfirm, Select, Space, Switch, Tooltip } from "antd";
import { Pencil, Plus, ScanLine, Trash2 } from "lucide-react";
import { errorMessage, request } from "../api";

export type Provider = {
  name: string; url: string; model: string; dimension?: number;
  health_mode?: string; send_title?: boolean; has_key?: boolean; api_key?: string;
};

export type Deployment = {model: string; url: string; dimension?: number | null};

export default function ProviderEditor({ rows, vector, deployment, selected, onChange }: {
  deployment?: Deployment | null; selected: string;
  rows: Provider[]; vector: boolean; onChange: (rows: Provider[], old?: string, next?: string) => void;
}) {
  const [index, edit] = useState<number>();
  const [form] = Form.useForm();
  const [probing, setProbing] = useState(false);
  const {message} = App.useApp();
  async function detect() {
    const valid = await form.validateFields(["url", "model"]).catch(() => null);
    if (!valid) return;
    const {name, url, model, api_key, clear} = form.getFieldsValue();
    setProbing(true);
    try {
      const result = await request<{dimension:number}>("/api/settings/embedding/dimension", {
        method:"POST", headers:{"Content-Type":"application/json"},
        body:JSON.stringify({name:name || "probe", url, model, api_key:clear ? "" : api_key || (name ? undefined : "")}),
      });
      form.setFieldValue("dimension", result.dimension);
      message.success(`检测到 ${result.dimension} 维`);
    } catch (error) { message.error(errorMessage(error)); }
    finally { setProbing(false); }
  }
  const current = index === undefined ? undefined : rows[index];
  const required = [{ required: true, pattern: /^\S+$/, message: "不能为空或包含空格" }];
  return <div className="provider-editor">
    {deployment && <div className="provider-item">
      <div><strong>{deployment.model}</strong>{deployment.dimension && ` · ${deployment.dimension} 维`}
        <small>{deployment.url}</small><small>部署连接 · 只读</small></div>
      {!selected && <span className="provider-selected">已选择</span>}
    </div>}
    {!deployment && !rows.length && <span className="muted">暂无提供商</span>}
    {rows.map((row, i) => <div key={row.name} className="provider-item">
      <div><strong>{row.name}</strong> · {row.model}{vector && ` · ${row.dimension} 维`}<small>{row.url}</small></div>
      {selected === row.name && <span className="provider-selected">已选择</span>}
      <Tooltip title="编辑提供商"><Button type="text" aria-label={`编辑 ${row.name}`} icon={<Pencil size={16}/>} onClick={() => edit(i)} /></Tooltip>
      <Popconfirm title={`移除 ${row.name}？`} onConfirm={() => onChange(rows.filter((_, n) => n !== i), row.name, "")}>
        <Button type="text" danger aria-label={`移除 ${row.name}`} icon={<Trash2 size={16}/>} />
      </Popconfirm>
    </div>)}
    <Button icon={<Plus size={16}/>} onClick={() => edit(rows.length)}>新增提供商</Button>
    <Modal open={index !== undefined} destroyOnHidden title={`${current ? "编辑" : "新增"}${vector ? "向量" : "精排"}提供商`}
      onCancel={() => !probing && edit(undefined)} cancelButtonProps={{disabled:probing}} okText="确定" okButtonProps={{disabled:probing, htmlType:"submit", form:"provider-form"}}>
      <Form form={form} clearOnDestroy disabled={probing} id="provider-form" layout="vertical" initialValues={current ?? {send_title:true, health_mode:"container"}}
        onFinish={({clear, ...data}) => {
          const next = [...rows];
          const item = {...data};
          if (clear) item.api_key = "";
          else if (!item.api_key) delete item.api_key;
          if (current?.name === item.name && current?.url === item.url) item.has_key = current?.has_key;
          next[index!] = item;
          onChange(next, current?.name, item.name);
          edit(undefined);
        }}>
        <Form.Item label="提供商名称" name="name" rules={[...required, {validator: (_, name) => rows.some((r,i) => i !== index && r.name === name) ? Promise.reject(new Error("名称已存在")) : Promise.resolve()}]}><Input/></Form.Item>
        <Form.Item label="服务地址" name="url" rules={[{required:true, pattern:/^https?:\/\/[^\s?#@]+$/, message:"请填写不含凭证和查询参数的 HTTP(S) 地址"}]}><Input placeholder="https://"/></Form.Item>
        <Form.Item label="模型名称" name="model" rules={required}><Input/></Form.Item>
        {vector && <>
          <Form.Item label="向量维度" required htmlFor="provider-form-dimension">
            <Space wrap>
              <Form.Item noStyle name="dimension" rules={[{required:true, message:"请填写或检测向量维度"}]}><InputNumber id="provider-form-dimension" min={1} precision={0}/></Form.Item>
              <Button loading={probing} icon={<ScanLine size={16}/>} onClick={detect}>自动检测</Button>
            </Space>
          </Form.Item>
          <Form.Item label="健康检查" name="health_mode"><Select options={[{value:"container",label:"容器接口"},{value:"openai_compatible",label:"OpenAI 兼容接口"}]}/></Form.Item>
          <Form.Item label="发送标题" name="send_title" valuePropName="checked"><Switch/></Form.Item>
        </>}
        <Form.Item name="api_key" label="API 密钥" extra={current?.has_key ? "已配置；更换名称或地址后需重新填写" : null}><Input.Password autoComplete="new-password" placeholder="可选"/></Form.Item>
        {current?.has_key && <Form.Item name="clear" valuePropName="checked"><Checkbox>清除已有密钥</Checkbox></Form.Item>}
      </Form>
    </Modal>
  </div>;
}
