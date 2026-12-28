import { Tabs } from "antd";
import { useSearchParams } from "react-router-dom";
import { PageHeader } from "../components";
import Status from "./Status";
import SystemLogs from "./SystemLogs";
import Backups from "./Backups";

export default function Observability() {
  const [params, setParams] = useSearchParams();
  const tab = ["logs", "backups"].find(key => key === params.get("tab")) ?? "status";
  return <>
    <PageHeader title="数据与日志" />
    <Tabs activeKey={tab} destroyOnHidden onChange={value => setParams(value === "status" ? {} : { tab: value })}
      items={[{ key: "status", label: "状态", children: <Status /> }, { key: "logs", label: "日志", children: <SystemLogs /> },
        { key: "backups", label: "备份与恢复", children: <Backups /> }]} />
  </>;
}
