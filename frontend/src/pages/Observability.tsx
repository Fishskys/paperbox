import { Tabs } from "antd";
import { Navigate, useSearchParams } from "react-router-dom";
import { PageHeader } from "../components";
import Status from "./Status";
import SystemLogs from "./SystemLogs";

export default function Observability() {
  const [params, setParams] = useSearchParams();
  if (params.get("tab") === "backups") return <Navigate to="/system/backups" replace />;
  const tab = params.get("tab") === "logs" ? "logs" : "status";
  return <>
    <PageHeader title="数据与日志" />
    <Tabs activeKey={tab} destroyOnHidden onChange={value => setParams(value === "status" ? {} : { tab: value })}
      items={[{ key: "status", label: "状态", children: <Status /> }, { key: "logs", label: "日志", children: <SystemLogs /> }]} />
  </>;
}
