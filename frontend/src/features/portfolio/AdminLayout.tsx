import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useEffect, useState, type CSSProperties } from "react";
import { useResizableAdminChat, useAdminViewportHeight } from "./ResizableAdminChat";
import { Alert, Button, Spin } from "antd";
import {
  ProjectOutlined,
  DashboardOutlined,
  UserOutlined,
  ApartmentOutlined,
  LineChartOutlined,
  RobotOutlined,
  MessageOutlined,
  RadarChartOutlined,
} from "@ant-design/icons";
import { AdminCopilotPane } from "./AdminCopilotPane";
import { AdminProjectWizard } from "./AdminProjectWizard";
import { useAdminAgent } from "./adminAgentState";
import { excludeAdminTraffic } from "../../shared/api/client";
import "./admin.css";
export { AnalyticsDashboard } from "./AdminDashboard";

export function AdminLayout() {
  const agent = useAdminAgent();
  const [trafficFilter, setTrafficFilter] = useState<'loading' | 'ready' | 'error'>('loading');
  const registerTraffic = async () => {
    setTrafficFilter('loading');
    try {
      await excludeAdminTraffic();
      setTrafficFilter('ready');
    } catch { setTrafficFilter('error'); }
  };
  useEffect(() => { void registerTraffic(); }, []);
  const split = useResizableAdminChat('portfolio-admin-chat-width', width => (width >= 1280 ? 220 : 72) + 400);
  const viewportHeight = useAdminViewportHeight();
  const navigate = useNavigate();
  // The post editor needs the width; the agent stays one click away on the launcher.
  const editing = /^\/admin\/projects\/(new|[^/]+\/edit)$/.test(useLocation().pathname);
  const { setOpen } = agent;
  useEffect(() => { if (editing) setOpen(false); }, [editing, setOpen]);
  const signOut = async () => {
    const res = await fetch("/api/analytics/logout", { method: "POST" });
    if (res.ok) {
      localStorage.removeItem("admin-token");
      sessionStorage.removeItem("portfolio-admin-workspace");
      navigate("/admin/login");
    }
  };
  const items = [
    ["/admin/analytics", "Dashboard", <DashboardOutlined />],
    ["/admin/projects", "Projects", <ProjectOutlined />],
    ["/admin/visitor-chat", "Visitor Chat", <MessageOutlined />],
    ["/admin/diagrams", "Diagram Library", <ApartmentOutlined />],
    ["/admin/monitoring", "System Monitoring", <LineChartOutlined />],
    ["/admin/observability", "Agent Observability", <RadarChartOutlined />],
    ["/admin/profile", "Account Profile", <UserOutlined />],
  ] as const;
  // External tools (Grafana, Langfuse) open in a new tab so the admin page and its chat stay put.
  const external = new Set<string>(["/admin/monitoring", "/admin/observability"]);
  return (
    <div
      ref={split.containerRef}
      style={{ ...split.style, '--admin-viewport-height': `${viewportHeight}px` } as CSSProperties}
      className={`admin-shell${agent.open && !agent.wizardOpen ? " admin-shell--chat-open" : ""}`}
    >
      <aside className="admin-sidebar">
        <h2>Admin Menu</h2>
        <nav aria-label="Admin navigation">
          {items.map(([to, label, icon]) => (
            <NavLink key={to} to={to} title={label} aria-label={label}
              target={external.has(to) ? "_blank" : undefined}
              rel={external.has(to) ? "noopener noreferrer" : undefined}
              onClick={() => { if (!external.has(to) && window.matchMedia('(max-width: 900px)').matches) agent.setOpen(false); }}>
              {icon}
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>
        <Button
          type="text"
          className="admin-sign-out"
          onClick={() => void signOut()}
        >
          Sign out
        </Button>
      </aside>
      <section className="admin-page" aria-label="Administration">
        {trafficFilter === 'loading' ? <Spin tip="Preparing admin workspace…"><div style={{ minHeight: 100 }} /></Spin> : <>
          {trafficFilter === 'error' && <Alert type="warning" showIcon title="Your connection could not be excluded from visitor tracking."
            action={<Button onClick={() => void registerTraffic()}>Retry</Button>} />}
          <Outlet />
        </>}
      </section>
      {agent.open && !agent.wizardOpen && (
        <>
          <div className="admin-chat-resizer" {...split.handle} aria-controls="admin-agent-dock"><span /></div>
          <aside className="admin-chat-dock" id="admin-agent-dock">
            <AdminCopilotPane agent={agent} />
          </aside>
        </>
      )}
      {!agent.open && !agent.wizardOpen && (
        <Button
          className="admin-agent-launcher"
          aria-label="Admin Agent"
          type="primary"
          icon={<RobotOutlined />}
          onClick={() => agent.setOpen(true)}
        >
          Admin Agent{agent.proposal?.status === "pending" ? " · Draft" : ""}
        </Button>
      )}
      <AdminProjectWizard agent={agent} />
    </div>
  );
}
