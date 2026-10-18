import { useEffect, useState } from 'react';
import { Layout, Menu, Row, Col, Card, Statistic, Skeleton, Button, Tag, Space, message } from 'antd';
import { ProjectOutlined, DashboardOutlined, UserOutlined, ApartmentOutlined, LineChartOutlined, RobotOutlined } from '@ant-design/icons';
import { useNavigate, useLocation, Outlet } from 'react-router-dom';
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip as RechartsTooltip, Legend, ResponsiveContainer, BarChart, Bar } from 'recharts';
import { AdminCopilotPane } from './AdminCopilotPane';
import { AdminProjectWizard, type ProjectDraftPreview } from './AdminProjectWizard';

const { Sider, Content } = Layout;

async function openGrafanaPortal() {
  try {
    const res = await fetch('/api/admin/monitoring');
    const data = await res.json();
    const targetUrl = data.grafana_url || 'https://grafana.lbapps.dev';
    window.open(targetUrl, '_blank', 'noopener,noreferrer');
  } catch {
    window.open('https://grafana.lbapps.dev', '_blank', 'noopener,noreferrer');
  }
}

export function AdminLayout() {
  const navigate = useNavigate();
  const location = useLocation();
  const [agentOpen, setAgentOpen] = useState(false);
  const [draftPreview, setDraftPreview] = useState<ProjectDraftPreview | null>(null);
  const [isApproving, setIsApproving] = useState(false);

  // If we are exactly on /admin, default to project management selection
  const selectedKey = location.pathname;

  const handleApproveDraft = async (projectId: string) => {
    setIsApproving(true);
    try {
      const token = localStorage.getItem('admin-token');
      const headers: Record<string, string> = {
        'Content-Type': 'application/json',
      };
      if (token) headers['Authorization'] = `Bearer ${token}`;

      const res = await fetch('/api/admin/agent/approve-draft', {
        method: 'POST',
        headers,
        credentials: 'include',
        body: JSON.stringify({ project_id: projectId }),
      });

      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data?.detail?.message || 'Failed to approve draft');
      }

      message.success(`Project "${projectId}" approved and published!`);
      setDraftPreview(null);
      window.dispatchEvent(new CustomEvent('portfolio:projects-updated'));
      navigate('/admin/projects');
    } catch (err: any) {
      message.error(err.message || 'Failed to publish draft');
    } finally {
      setIsApproving(false);
    }
  };

  return (
    <Layout style={{ minHeight: '85vh', background: 'transparent' }}>
      <Sider width={250} theme="light" style={{ borderRight: '1px solid #f0f0f0', borderRadius: '8px 0 0 8px' }}>
        <div style={{ padding: '24px', fontSize: '18px', fontWeight: 'bold' }}>Admin Menu</div>
        <Menu
          mode="inline"
          selectedKeys={[selectedKey]}
          onClick={({ key }) => {
            if (key === '/diagrams/index.html') {
              window.location.assign(key);
            } else if (key === 'grafana-monitoring') {
              void openGrafanaPortal();
            } else if (key === 'admin-agent-action') {
              setAgentOpen((prev) => !prev);
            } else {
              navigate(key);
            }
          }}
          items={[
            { key: '/admin/analytics', icon: <DashboardOutlined />, label: 'Dashboard' },
            { key: '/admin/projects', icon: <ProjectOutlined />, label: 'Project Management' },
            { key: 'admin-agent-action', icon: <RobotOutlined style={{ color: '#1677ff' }} />, label: 'Admin AI Agent' },
            { key: '/diagrams/index.html', icon: <ApartmentOutlined />, label: 'Diagram Library' },
            { key: 'grafana-monitoring', icon: <LineChartOutlined />, label: 'System Monitoring (Grafana)' },
            { key: '/admin/profile', icon: <UserOutlined />, label: 'Account Profile' },
          ]}
          style={{ borderRight: 'none' }}
        />
      </Sider>
      <Layout
        style={{
          background: 'transparent',
          minWidth: 0,
          marginRight: agentOpen ? 420 : 0,
          transition: 'margin-right 0.25s cubic-bezier(0.4, 0, 0.2, 1)',
          display: 'flex',
          flexDirection: 'column',
          position: 'relative',
        }}
      >
        <Content
          style={{
            padding: '24px',
            background: '#fff',
            borderRadius: agentOpen ? 0 : '0 8px 8px 0',
            position: 'relative',
            minWidth: 0,
          }}
        >
          {draftPreview ? (
            <AdminProjectWizard
              draft={draftPreview}
              onApprove={handleApproveDraft}
              onReject={() => setDraftPreview(null)}
              saving={isApproving}
            />
          ) : (
            <Outlet />
          )}
        </Content>
      </Layout>

      {agentOpen && (
        <aside
          aria-label="Admin AI Copilot"
          style={{
            position: 'fixed',
            top: 0,
            right: 0,
            bottom: 0,
            width: 420,
            zIndex: 1050,
            background: '#ffffff',
            borderLeft: '2px solid #cbd5e1',
            boxShadow: '-8px 0 28px rgba(0, 0, 0, 0.12), -2px 0 6px rgba(0, 0, 0, 0.05)',
            display: 'flex',
            flexDirection: 'column',
            overflow: 'hidden',
          }}
        >
          <AdminCopilotPane
            onClose={() => setAgentOpen(false)}
            onDraftPreview={(draft) => setDraftPreview(draft)}
            activeDraftId={draftPreview?.project_id}
          />
        </aside>
      )}

      {!agentOpen && (
        <Button
          type="primary"
          shape="round"
          icon={<RobotOutlined />}
          size="large"
          onClick={() => setAgentOpen(true)}
          style={{
            position: 'fixed',
            bottom: 24,
            right: 24,
            zIndex: 1000,
            boxShadow: '0 4px 12px rgba(22, 119, 255, 0.4)',
          }}
        >
          Admin Agent
        </Button>
      )}
    </Layout>
  );
}

export function AnalyticsDashboard() {
  const [stats, setStats] = useState<any>(null);
  const [monitoringConfig, setMonitoringConfig] = useState<{ grafana_url?: string; media_storage_mode?: string }>({});
  
  useEffect(() => {
    fetch('/api/analytics/stats', {
      headers: { 'Authorization': `Bearer ${localStorage.getItem('admin-token')}` }
    })
    .then(res => res.json())
    .then(setStats)
    .catch(() => alert('Unauthorized'));

    fetch('/api/admin/monitoring')
      .then(res => res.json())
      .then(setMonitoringConfig)
      .catch(() => {});
  }, []);
  
  if (!stats) return <Skeleton active paragraph={{ rows: 10 }} />;

  // Enrich post_stats with short readable labels (truncate long slugs)
  const postData = (stats.post_stats || []).map((p: any, i: number) => ({
    ...p,
    rank: i + 1,
    short_label: p.label.replace(/-/g, ' ').replace(/\b\w/g, (c: string) => c.toUpperCase()),
  }));
  
  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 24 }}>
        <h2 style={{ margin: 0 }}>Access Dashboard</h2>
        <Space>
          <Tag color={monitoringConfig.media_storage_mode === 's3' ? 'blue' : 'green'}>
            Media Storage: {monitoringConfig.media_storage_mode === 's3' ? 'AWS S3 / CDN' : 'Local Repository'}
          </Tag>
          <Button type="primary" icon={<LineChartOutlined />} onClick={() => void openGrafanaPortal()}>
            Open Grafana Portal
          </Button>
        </Space>
      </div>

      
      <Row gutter={16} style={{ marginBottom: '32px' }}>
        <Col span={12}>
          <Card><Statistic title="Total Page Views" value={stats.total_views} /></Card>
        </Col>
        <Col span={12}>
          <Card><Statistic title="Unique Visitors (IPs)" value={stats.unique_visitors} /></Card>
        </Col>
      </Row>
      
      <div style={{ marginBottom: 48 }}>
        <h3>User Access Trend (Daily Unique Visitors)</h3>
        <div style={{ height: 300, width: '100%', marginTop: 16 }}>
          <ResponsiveContainer>
            <LineChart data={stats.daily_views} margin={{ top: 5, right: 30, left: 20, bottom: 5 }}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="date" />
              <YAxis allowDecimals={false} />
              <RechartsTooltip />
              <Legend />
              <Line type="monotone" dataKey="views" name="Unique Visitors" stroke="#1890ff" activeDot={{ r: 8 }} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div style={{ marginBottom: 48 }}>
        <h3>Most Viewed Posts</h3>
        {postData.length === 0 ? (
          <p style={{ color: '#999' }}>No post views recorded yet.</p>
        ) : (
          <>
            <div style={{ height: Math.max(300, postData.length * 60), width: '100%', marginTop: 16 }}>
              <ResponsiveContainer>
                <BarChart
                  data={postData}
                  layout="vertical"
                  margin={{ top: 5, right: 40, left: 20, bottom: 5 }}
                >
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis type="number" allowDecimals={false} />
                  <YAxis
                    type="category"
                    dataKey="short_label"
                    width={220}
                    tick={{ fontSize: 12 }}
                  />
                  <RechartsTooltip
                    labelFormatter={(label) => `Post: ${label}`}
                  />
                  <Legend />
                  <Bar dataKey="total_views" name="Total Views" fill="#1890ff" />
                  <Bar dataKey="unique_visitors" name="Unique Visitors" fill="#52c41a" />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <table style={{ width: '100%', borderCollapse: 'collapse', marginTop: 24, fontSize: 14 }}>
              <thead>
                <tr style={{ background: '#fafafa', borderBottom: '2px solid #f0f0f0' }}>
                  <th style={{ padding: '10px 12px', textAlign: 'left', width: 40 }}>#</th>
                  <th style={{ padding: '10px 12px', textAlign: 'left' }}>Post</th>
                  <th style={{ padding: '10px 12px', textAlign: 'right', width: 120 }}>Total Views</th>
                  <th style={{ padding: '10px 12px', textAlign: 'right', width: 140 }}>Unique Visitors</th>
                </tr>
              </thead>
              <tbody>
                {postData.map((p: any) => (
                  <tr key={p.path} style={{ borderBottom: '1px solid #f0f0f0' }}>
                    <td style={{ padding: '10px 12px', color: '#999' }}>{p.rank}</td>
                    <td style={{ padding: '10px 12px', fontWeight: 500 }}>{p.short_label}</td>
                    <td style={{ padding: '10px 12px', textAlign: 'right' }}>{p.total_views}</td>
                    <td style={{ padding: '10px 12px', textAlign: 'right', color: '#52c41a' }}>{p.unique_visitors}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
      </div>

      <div>
        <h3>Visitors by Country</h3>
        <div style={{ height: 300, width: '100%', marginTop: 16 }}>
          <ResponsiveContainer>
            <BarChart data={stats.countries} margin={{ top: 5, right: 30, left: 20, bottom: 5 }}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="country" />
              <YAxis allowDecimals={false} />
              <RechartsTooltip />
              <Legend />
              <Bar dataKey="views" name="Unique Visitors" fill="#faad14" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}
