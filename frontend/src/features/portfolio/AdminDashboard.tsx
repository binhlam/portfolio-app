import { useEffect, useState } from "react";
import { Alert, Card, Select, Skeleton, Statistic } from "antd";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  BarChart,
  Bar,
} from "recharts";
export type Dashboard = {
  id: string;
  title: string;
  description: string;
  path_filter: string;
  widgets: {
    id: string;
    title: string;
    metric: string;
    chart: string;
    width: string;
  }[];
};
export function DashboardCanvas({
  dashboard,
  stats,
}: {
  dashboard: Dashboard;
  stats: Record<string, any> | null;
}) {
  return (
    <section className="admin-dashboard">
      <h2>{dashboard.title}</h2>
      <p>{dashboard.description}</p>
      {dashboard.path_filter && <p>Page: {dashboard.path_filter}</p>}
      <div className="admin-dashboard-widgets">
        {dashboard.widgets.map((w) => {
          const raw = stats?.[w.metric];
          const name =
            w.metric === "daily_views"
              ? "date"
              : w.metric === "countries"
                ? "country"
                : "label";
          const value = w.metric === "post_stats" ? "total_views" : "views";
          const rows = Array.isArray(raw)
            ? w.metric === "post_stats" || w.metric === "countries"
              ? [...raw].sort(
                  (a, b) =>
                    b[value] - a[value] ||
                    String(a[name]).localeCompare(String(b[name])),
                )
              : raw
            : [];
          return (
            <Card
              key={w.id}
              className={`admin-widget admin-widget--${w.width}`}
              title={w.chart === "stat" ? undefined : w.title}
            >
              {!stats ? (
                <Skeleton active paragraph={{ rows: 2 }} />
              ) : w.chart === "stat" ? (
                <Statistic
                  title={w.title}
                  value={typeof raw === "number" ? raw : 0}
                />
              ) : !rows.length ? (
                <p>No data for this view yet.</p>
              ) : w.chart === "table" ? (
                <div className="admin-table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>{name}</th>
                        <th>{value.replace("_", " ")}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {rows.map((r, i) => (
                        <tr key={i}>
                          <td>{String(r[name])}</td>
                          <td>{r[value]}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <div className="admin-chart">
                  <ResponsiveContainer width="100%" height="100%">
                    {w.chart === "line" ? (
                      <LineChart data={rows}>
                        <CartesianGrid strokeDasharray="3 3" />
                        <XAxis dataKey={name} />
                        <YAxis allowDecimals={false} />
                        <Tooltip />
                        <Line dataKey={value} stroke="#24802b" />
                      </LineChart>
                    ) : (
                      <BarChart data={rows}>
                        <CartesianGrid strokeDasharray="3 3" />
                        <XAxis dataKey={name} />
                        <YAxis allowDecimals={false} />
                        <Tooltip />
                        <Bar dataKey={value} fill="#24802b" />
                      </BarChart>
                    )}
                  </ResponsiveContainer>
                </div>
              )}
            </Card>
          );
        })}
      </div>
    </section>
  );
}
export function AnalyticsDashboard() {
  const [dashboards, setDashboards] = useState<Dashboard[]>([]);
  const [selected, setSelected] = useState("");
  const [stats, setStats] = useState<any>(null);
  const [error, setError] = useState("");
  const [loaded, setLoaded] = useState(false);
  useEffect(() => {
    let alive = true;
    const load = () =>
      fetch("/api/admin/dashboards")
        .then(async (r) => {
          if (!r.ok) throw new Error("Could not load dashboards");
          return r.json();
        })
        .then((d: Dashboard[]) => {
          if (alive) {
            setDashboards(d);
            setLoaded(true);
            setSelected((s) =>
              d.some((x) => x.id === s) ? s : d[0]?.id || "",
            );
          }
        })
        .catch((e) => {
          if (alive) setError(e.message);
        });
    void load();
    window.addEventListener("portfolio:admin-updated", load);
    return () => {
      alive = false;
      window.removeEventListener("portfolio:admin-updated", load);
    };
  }, []);
  const dashboard = dashboards.find((d) => d.id === selected);
  useEffect(() => {
    if (!dashboard) return;
    const controller = new AbortController();
    setStats(null);
    fetch(
      "/api/analytics/stats" +
        (dashboard.path_filter
          ? "?path=" + encodeURIComponent(dashboard.path_filter)
          : ""),
      { signal: controller.signal },
    )
      .then(async (r) => {
        if (!r.ok) throw new Error("Could not load dashboard statistics");
        return r.json();
      })
      .then(setStats)
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message);
      });
    return () => controller.abort();
  }, [dashboard]);
  return (
    <div>
      {error && <Alert type="error" title={error} />}
      <div className="admin-page-toolbar">
        <Select
          aria-label="Select dashboard"
          value={selected || undefined}
          onChange={setSelected}
          options={dashboards.map((d) => ({ value: d.id, label: d.title }))}
          style={{ minWidth: 200 }}
        />
        <span>Ask Admin Agent to add or edit a dashboard.</span>
      </div>
      {dashboard ? (
        <DashboardCanvas dashboard={dashboard} stats={stats} />
      ) : loaded ? (
        <p>No dashboards yet. Ask Admin Agent to create one.</p>
      ) : (
        <Skeleton active />
      )}
    </div>
  );
}
export function AdminResourcePage({
  kind,
}: {
  kind: "diagrams" | "monitoring" | "observability";
}) {
  const [error, setError] = useState("");
  useEffect(() => {
    let alive = true;
    setError("");
    fetch("/api/admin/" + kind)
      .then(async (r) => {
        if (!r.ok) throw new Error("Could not load this admin resource");
        return r.json();
      })
      .then((d) => {
        if (!alive) return;
        const destination = { diagrams: d.library_url, monitoring: d.grafana_url, observability: d.langfuse_url }[kind];
        if (typeof destination !== "string" || !destination.trim()) {
          throw new Error("This admin resource has no configured destination");
        }
        // Replace the intermediate route so Back returns to the previous admin page.
        window.location.replace(destination);
      })
      .catch((e) => {
        if (alive) setError(e.message);
      });
    return () => {
      alive = false;
    };
  }, [kind]);
  return (
    <section>
      <h2>{{ diagrams: "Diagram Library", monitoring: "System Monitoring", observability: "Agent Observability" }[kind]}</h2>
      {error ? <Alert type="error" title={error} /> : <p role="status">Opening…</p>}
    </section>
  );
}
