import {
  App as AntApp,
  Button,
  ConfigProvider,
  Drawer,
  Form,
  Grid,
  Input,
  Modal,
  Segmented,
  Tooltip,
} from "antd";
import zhCN from "antd/locale/zh_CN";
import {
  BookOpen,
  ChevronDown,
  Circle,
  Menu,
  Settings,
  ShieldCheck,
  Search,
  Library,
  Upload,
  Files,
  PanelLeft,
} from "lucide-react";
import { lazy, Suspense, useState } from "react";
import { useAppearance } from "./appearance";
import {
  createBrowserRouter,
  RouterProvider,
  Link,
  Navigate,
  NavLink,
  Route,
  Routes,
  useLocation,
} from "react-router-dom";
import { setCredential, useConnection, useCredentialRevision } from "./api";
import { AccessProvider, RequireAccess, useAccess } from "./access";
import Observability from "./pages/Observability";
import { UploadProvider } from "./upload-context";

const SearchPage = lazy(() => import("./pages/Search"));
const LibraryPage = lazy(() => import("./pages/Library"));
const LibraryManagementPage = lazy(() => import("./pages/LibraryManagement"));
const HistoryPage = lazy(() => import("./pages/History"));
const ReaderPage = lazy(() => import("./pages/Reader"));
const ImportsPage = lazy(() => import("./pages/Imports"));
const MetadataImportPage = lazy(() => import("./pages/MetadataImport"));
const JobsPage = lazy(() => import("./pages/Jobs"));
const DataCheckPage = lazy(() => import("./pages/DataCheck"));
const MaintenancePage = lazy(() => import("./pages/Maintenance"));
const CleanupPage = lazy(() => import("./pages/Cleanup"));
const BackupsPage = lazy(() => import("./pages/Backups"));
const SystemSettings = lazy(() => import("./pages/SystemSettings"));

const groups = [
  {
    label: "检索",
    capability: "read" as const,
    icon: Search,
    items: [
      { label: "常规检索", path: "/search/standard" },
      { label: "智能检索", path: "/search" },
      { label: "检索记录", path: "/search/history" },
    ],
  },
  {
    label: "阅读",
    capability: "read" as const,
    icon: Library,
    items: [
      { label: "最近阅读", path: "/reading/recent" },
    ],
  },
  {
    label: "导入",
    capability: "write" as const,
    icon: Upload,
    items: [
      { label: "论文导入", path: "/imports/new" },
      { label: "元数据导入", path: "/imports/metadata" },
    ],
  },
  {
    label: "论文管理",
    capability: "write" as const,
    icon: Files,
    items: [
      { label: "论文库管理", path: "/manage/library" },
      { label: "处理任务", path: "/manage/jobs" },
    ],
  },
  {
    label: "系统管理",
    capability: "admin" as const,
    icon: ShieldCheck,
    items: [
      { label: "数据与日志", path: "/system/observability" },
      { label: "备份与恢复", path: "/system/backups" },
      { label: "数据检查", path: "/system/data" },
      { label: "索引维护", path: "/system/index" },
      { label: "元数据维护", path: "/system/metadata" },
      { label: "系统清理", path: "/system/cleanup" },
      { label: "系统配置", path: "/system/settings" },
    ],
  },
];

function LegacyRoute({ to, library = false }: { to: string; library?: boolean }) {
  const location = useLocation();
  const params = new URLSearchParams(location.search);
  if (library) {
    if (params.get("q") && !params.has("scope")) params.set("scope", "title");
    if (!params.has("sort")) params.set("sort", "newest");
  }
  return <Navigate replace to={{ pathname: to, search: params.toString(), hash: location.hash }} state={location.state} />;
}

function Workspace() {
  const { context, can } = useAccess();
  const revision = useCredentialRevision();
  const [collapsed, setCollapsed] = useState(false);
  const [navigationState, setNavigationState] = useState<{ revision: number; expanded: string[] }>({ revision, expanded: [] });
  const [mobile, setMobile] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const desktop = Grid.useBreakpoint().md;
  const settingsButton = <Tooltip title="连接与外观设置">
    <Button aria-label="连接与外观设置" type="text" icon={<Settings size={18} />} onClick={() => setSettingsOpen(true)} />
  </Tooltip>;
  const { appearance, change, config } = useAppearance();
  const [apiKey, setApiKey] = useState("");
  const [keyChanged, setKeyChanged] = useState(false);
  const connection = useConnection();
  const location = useLocation();
  const expanded = navigationState.revision === revision ? navigationState.expanded : [];
  function toggleSidebar() {
    setCollapsed(value => !value);
    setNavigationState({ revision, expanded: [] });
  }
  function toggleGroup(label: string, compact: boolean) {
    if (compact) {
      setCollapsed(false);
      setNavigationState({ revision, expanded: [label] });
      return;
    }
    setNavigationState({ revision, expanded: expanded.includes(label)
      ? expanded.filter(value => value !== label) : [...expanded, label] });
  }
  const navigation = (compact = false, inDrawer = false) => (
    <>
      <Link to="/search/standard" className="brand" aria-label="Paperbox 首页" onClick={() => setMobile(false)}>
        <span className="brand-icon">
          <BookOpen size={23} />
        </span>
        <span className="brand-copy">
          Paperbox<small>论文工作台</small>
        </span>
      </Link>
      <div className="nav-groups">
        {groups
          .filter((group) => can(group.capability))
          .map((group, index) => {
            const open = !compact && expanded.includes(group.label);
            const current = group.items.some(item => item.path === location.pathname)
              || (location.pathname.startsWith("/reading/papers/") && group.label === "阅读");
            const id = `${inDrawer ? "mobile" : "desktop"}-nav-${index}`;
            return (
              <div className={`nav-group ${current ? "is-current" : ""}`} key={group.label}>
                <Tooltip title={compact ? group.label : ""} placement="right">
                  <button type="button" className="nav-group-title" aria-label={group.label}
                    aria-expanded={open} aria-controls={id} onClick={() => toggleGroup(group.label, compact)}>
                    <group.icon size={18} aria-hidden="true" />
                    <span className="nav-group-label">{group.label}</span>
                    <ChevronDown size={14} aria-hidden="true" className={`nav-group-chevron ${open ? "is-open" : ""}`} />
                  </button>
                </Tooltip>
                <div className={`nav-group-items ${open ? "is-open" : ""}`} id={id} aria-hidden={!open} inert={!open}>
                  <div className="nav-group-links">
                  {group.items.map((item) => (
                  <NavLink
                    key={item.path}
                    to={item.path}
                    end
                    className="nav-item"
                    onClick={() => setMobile(false)}
                  >
                    <span>{item.label}</span>
                  </NavLink>
                  ))}
                  </div>
                </div>
              </div>
            );
          })}
      </div>
      {!inDrawer && <div className="sidebar-bottom">
        {desktop && !compact && settingsButton}
        <Tooltip title={collapsed ? "展开侧栏" : "收起侧栏"} placement="right">
          <Button className="desktop-toggle" aria-label={collapsed ? "展开侧栏" : "收起侧栏"}
            aria-expanded={!collapsed} type="text" icon={<PanelLeft size={20} />} onClick={toggleSidebar} />
        </Tooltip>
      </div>}
    </>
  );
  const connectionText = connection === "online" ? "API 已连接" : connection === "offline" ? "API 不可达" : "等待连接";
  const connectionContent = <><Circle size={12} fill="currentColor" aria-hidden="true" className={`connection-${connection}`} /><span>{connectionText}</span></>;
  const current = location.pathname.startsWith("/reading/papers/")
    ? "阅读"
    : groups.flatMap((g) => g.items).find((i) => i.path === location.pathname)
        ?.label || "Paperbox";
  return (
    <ConfigProvider
      tooltip={{ trigger: "focus" }}
      locale={zhCN}
      theme={config}
    >
      <AntApp>
          <div className={`workspace ${collapsed ? "sidebar-collapsed" : ""}`}>
            <aside className="sidebar" aria-label="主导航">{navigation(collapsed)}</aside>
            <Drawer
              title="Paperbox"
              placement="left"
              open={mobile}
              onClose={() => setMobile(false)}
              styles={{
                body: { padding: 0, display: "flex", flexDirection: "column" },
              }}
            >
              {navigation(false, true)}
            </Drawer>
            <div className="workspace-main">
              <div className="topbar">
                <Button
                  className="mobile-toggle"
                  type="text"
                  aria-label="打开导航"
                  icon={<Menu size={20} />}
                  onClick={() => setMobile(true)}
                />
                <span className="breadcrumb">
                  <span className="breadcrumb-root">工作台 <span>/</span></span><strong>{current}</strong>
                </span>
                <div className="topbar-controls">
                  {can("admin") ? <Link className="connection" to="/system/observability">{connectionContent}</Link>
                    : <span className="connection" role="status">{connectionContent}</span>}
                  {!desktop && settingsButton}
                </div>
              </div>
              <main
                className={`page ${location.pathname.startsWith("/reading/papers/") ? "reader-page" : ""}`}
              >
                <UploadProvider key={revision}>
                  <Suspense fallback={<div className="blank">正在加载…</div>}>
                    <Routes>
                      <Route element={<RequireAccess capability="read" />}>
                        <Route path="/search" element={<SearchPage />} />
                        <Route path="/search/standard" element={<LibraryPage title="常规检索" conventional />} />
                        <Route
                          path="/search/history"
                          element={
                            <HistoryPage key="searches" kind="searches" />
                          }
                        />
                        <Route path="/library" element={<LegacyRoute to="/search/standard" library />} />
                        <Route
                          path="/reading/recent"
                          element={
                            <HistoryPage key="readings" kind="readings" />
                          }
                        />
                        <Route
                          path="/reading/papers/:paperId"
                          element={<ReaderPage />}
                        />
                      </Route>
                      <Route element={<RequireAccess capability="write" />}>
                        <Route
                          path="/manage/library"
                          element={<LibraryManagementPage />}
                        />
                        <Route path="/imports/new" element={<ImportsPage />} />
                        <Route
                          path="/imports/metadata"
                          element={<MetadataImportPage />}
                        />
                        <Route path="/manage/jobs" element={<JobsPage />} />
                        <Route path="/imports/jobs" element={<LegacyRoute to="/manage/jobs" />} />
                      </Route>
                      <Route element={<RequireAccess capability="admin" />}>
                        <Route path="/system/index" element={<MaintenancePage key="index" kind="index" />} />
                        <Route path="/system/metadata" element={<MaintenancePage key="metadata" kind="metadata" />} />
                        <Route path="/system/cleanup" element={<CleanupPage />} />
                        <Route path="/system/backups" element={<BackupsPage />} />
                        <Route path="/system/settings" element={<SystemSettings />} />
                        <Route path="/system/observability" element={<Observability />} />
                        <Route path="/system/status" element={<LegacyRoute to="/system/observability" />} />
                        <Route
                          path="/system/data"
                          element={<DataCheckPage />}
                        />
                      </Route>
                      <Route
                        path="*"
                        element={<Navigate to="/search" replace />}
                      />
                    </Routes>
                  </Suspense>
                </UploadProvider>
              </main>
            </div>
          </div>
        <Modal
          title="连接与外观"
          open={settingsOpen}
          onCancel={() => {
            setSettingsOpen(false);
            setApiKey("");
            setKeyChanged(false);
          }}
          onOk={() => {
            if (keyChanged) setCredential(apiKey);
            setApiKey("");
            setKeyChanged(false);
            setSettingsOpen(false);
          }}
          okText="应用"
          cancelText="取消"
          destroyOnHidden
        >
          <Form layout="vertical">
            <Form.Item label="外观 · 即时生效">
              <Segmented
                aria-label="外观"
                value={appearance}
                options={[
                  { label: "跟随系统", value: "system" },
                  { label: "浅色", value: "light" },
                  { label: "深色", value: "dark" },
                ]}
                onChange={change}
              />
            </Form.Item>
            <section className="settings-section">
            <h3>服务连接</h3>
            <p className="muted">
              当前权限：
              {context
                ? `${{ read: "只读", write: "读写", admin: "管理员" }[context.role]} · ${context.prefix}${context.auth_enabled ? "" : "（鉴权关闭）"}`
                : "尚未验证"}
            </p>
            <Form.Item label="API key" htmlFor="api-key">
              <Input.Password
                id="api-key"
                value={apiKey}
                placeholder="输入以更新当前凭证"
                onChange={(e) => {
                  setApiKey(e.target.value);
                  setKeyChanged(true);
                }}
                autoComplete="off"
              />
              <Button
                type="link"
                onClick={() => {
                  setApiKey("");
                  setKeyChanged(true);
                }}
              >
                清除凭证
              </Button>
            </Form.Item>
            {keyChanged && <span role="status">{apiKey.trim() ? "凭证更改尚未应用" : "应用后将清除凭证"}</span>}
            </section>
          </Form>
        </Modal>
      </AntApp>
    </ConfigProvider>
  );
}

const router = createBrowserRouter([{ path: "*", element: <AccessProvider><Workspace /></AccessProvider> }]);

export default function App() {
  return (
    <RouterProvider router={router} />
  );
}
