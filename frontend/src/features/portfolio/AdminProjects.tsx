import { useEffect, useRef, useState } from 'react';
import { Table, Button, Space, Tag, message, Switch } from 'antd';
import { ArrowUpOutlined, ArrowDownOutlined, HolderOutlined } from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';
import type { Project } from '../../shared/api/client';
import { orderedProjects, moveVisibleProject } from '../../shared/api/projectOrder';

type Props = {
  onProjectSaved?: (project: Project) => void;
  onProjectsReordered?: (projects: Project[]) => void;
};
const categories = ['Academic project', 'Professional project'];
const categoryOf = (project: Project) => project.project_type || 'Academic project';

export function AdminProjects({ onProjectSaved, onProjectsReordered }: Props) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [busy, setBusy] = useState(false);
  const [showArchived,setShowArchived]=useState(false);
  const [loading, setLoading] = useState(true);
  const [dropTarget, setDropTarget] = useState<string | null>(null);
  const dragging = useRef<string | null>(null);
  const saving = useRef(false);
  const navigate = useNavigate();

  useEffect(() => {
    let alive = true;
    const loadProjects = () => {
      fetch('/api/projects?status=&include_archived=true', {
        headers: { Authorization: `Bearer ${localStorage.getItem('admin-token')}` }
      }).then(res => {
        if (!res.ok) {
          if (res.status === 401) navigate('/admin/login');
          throw new Error('Could not load projects');
        }
        return res.json();
      }).then(data => {
        if (alive && Array.isArray(data)) setProjects(data);
      }).catch(() => { if (alive) message.error('Could not load projects. Please refresh.'); })
        .finally(() => { if (alive) setLoading(false); });
    };

    loadProjects();

    const handleUpdate = () => {
      if (alive) loadProjects();
    };
    window.addEventListener('portfolio:projects-updated', handleUpdate);

    return () => {
      alive = false;
      window.removeEventListener('portfolio:projects-updated', handleUpdate);
    };
  }, [navigate]);

  useEffect(() => {
    let mounted = true;
    const releasePointer = () => {
      if (dragging.current !== null) {
        dragging.current = null;
        if (mounted) setDropTarget(null);
      }
    };
    if (typeof window !== 'undefined') {
      window.addEventListener('pointerup', releasePointer);
    }
    return () => {
      mounted = false;
      if (typeof window !== 'undefined') {
        window.removeEventListener('pointerup', releasePointer);
      }
    };
  }, []);

  const setArchive = async (record: Project) => {
    if (saving.current) return;
    saving.current = true;
    setBusy(true);
    try {
      const response = await fetch(`/api/projects/${encodeURIComponent(record.id)}`, {
        method: 'PUT', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...record, revision: record.revision ?? 0, archive: !record.archive })
      });
      if (!response.ok) throw new Error('Could not update archive state');
      const saved: Project = await response.json();
      setProjects(items => items.map(item => item.id === saved.id ? saved : item));
      onProjectSaved?.(saved);
      message.success(saved.archive ? 'Post archived' : 'Post restored');
    } catch {
      message.error('Could not update archive state. Please try again.');
    } finally { saving.current = false; setBusy(false); }
  };

  const setPublished = async (record: Project) => {
    if (saving.current) return;
    const status = record.status?.toLowerCase() === 'published' ? 'draft' : 'published';
    if (status === 'published' && record.archive) return;
    saving.current = true;
    setBusy(true);
    try {
      const response = await fetch(`/api/projects/${encodeURIComponent(record.id)}`, {
        method: 'PUT', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...record, revision: record.revision ?? 0, status })
      });
      if (!response.ok) {
        if (response.status === 401) navigate('/admin/login');
        throw new Error(response.status === 409
          ? 'This post changed. Refresh before publishing or unpublishing.'
          : 'Could not update publication status. Please try again.');
      }
      const saved: Project = await response.json();
      setProjects(items => items.map(item => item.id === saved.id ? saved : item));
      onProjectSaved?.(saved);
      message.success(status === 'published' ? 'Post published' : 'Post unpublished');
    } catch (error) {
      message.error(error instanceof Error ? error.message : 'Could not update publication status.');
    } finally { saving.current = false; setBusy(false); }
  };

  const move = async (sourceId: string, targetId: string) => {
    if (saving.current || sourceId === targetId) return;
    const source = projects.find(item => item.id === sourceId);
    const target = projects.find(item => item.id === targetId);
    if (!source || !target || categoryOf(source) !== categoryOf(target)) return;
    const type = categoryOf(source);
    const reordered = moveVisibleProject(projects.filter(item => categoryOf(item) === type), sourceId, targetId, showArchived);
    const before = projects;
    const merge = (items: Project[]) => [...before.filter(item => categoryOf(item) !== type), ...items];
    saving.current = true;
    setBusy(true);
    setProjects(merge(reordered));
    try {
      const response = await fetch('/api/projects/order', {
        method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ project_type: type, project_ids: reordered.map(item => item.id) })
      });
      if (!response.ok) {
        if (response.status === 401) {
          navigate(`/admin/login?returnTo=${encodeURIComponent('/admin/projects')}`);
          throw new Error('Please sign in again to save the project order.');
        }
        throw new Error(response.status === 409 ? 'The project list changed. Refresh and try again.' : 'Could not save the project order. Please try again.');
      }
      const saved: Project[] = await response.json();
      setProjects(merge(saved));
      onProjectsReordered?.(saved);
      message.success('Project order saved');
    } catch (error) {
      setProjects(before);
      message.error(error instanceof Error ? error.message : 'Could not save project order.');
    } finally { saving.current = false; setBusy(false); setDropTarget(null); dragging.current = null; }
  };

  const sectionTypes = [...categories, ...new Set(projects.map(categoryOf).filter(type => !categories.includes(type)))];
  return (
    <div style={{ padding: 24, background: '#fff', borderRadius: 8 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 16, flexWrap: 'wrap', marginBottom: 16 }}>
        <h2>Projects Management</h2>
        <Button type="primary" size="large" onClick={() => navigate('/admin/projects/new')}>Create New Post</Button>
      </div>
      <p style={{ color: '#666', marginBottom: 24 }}>Drag the handle or use the arrows to arrange projects within each section. Changes save automatically and set the order on the Projects page. Drafts are private until you click Publish. Publishing keeps the saved order. Archived posts keep their place when restored.</p>
      <label style={{display:'flex',gap:10,alignItems:'center',marginBottom:24}}><Switch aria-label="Show archived posts" checked={showArchived} onChange={setShowArchived} disabled={busy}/> Show archived posts <span style={{color:'#777'}}>({projects.filter(p=>p.archive).length} archived)</span></label>
      {sectionTypes.map(type => {
        const items = orderedProjects(projects.filter(item => categoryOf(item) === type && (showArchived || !item.archive)));
        const canOrder = categories.includes(type);
        return <section key={type} aria-label={`${type} management`} style={{ marginBottom: 36 }}>
          <h3>{type === 'Academic project' ? 'Academic Projects' : type === 'Professional project' ? 'Professional Projects' : type} <span style={{ fontSize: 13, fontWeight: 400, color: '#777' }}>({items.length})</span></h3>
          <Table<Project> loading={loading} dataSource={items} rowKey="id" pagination={false} className="admin-projects-table" scroll={{ x: 920 }}
            columns={[
              { title: 'Order', key: 'order', onCell: () => ({ 'data-label': 'Order' } as React.HTMLAttributes<HTMLElement>), width: 142, render: (_, record, index) => <Space size={4} onClick={event => event.stopPropagation()}>
                <span role="button" tabIndex={-1} aria-label={`Drag ${record.title}`} aria-disabled={busy || !canOrder}
                  draggable={!busy && canOrder} style={{ cursor: busy || !canOrder ? 'default' : 'grab', padding: 6, touchAction: 'none' }}
                  onPointerDown={event => { if (!saving.current && canOrder && event.button === 0) dragging.current = record.id; }}
                  onDragStart={event => {
                    if (saving.current || !canOrder) { event.preventDefault(); return; }
                    dragging.current = record.id;
                    event.dataTransfer.effectAllowed = 'move';
                    event.dataTransfer.setData('text/plain', record.id);
                  }} onDragEnd={() => { dragging.current = null; setDropTarget(null); }}><HolderOutlined /></span>
                <Button size="small" aria-label={`Move ${record.title} up`} icon={<ArrowUpOutlined />} disabled={busy || !canOrder || index === 0}
                  onClick={() => void move(record.id, items[index - 1].id)} />
                <Button size="small" aria-label={`Move ${record.title} down`} icon={<ArrowDownOutlined />} disabled={busy || !canOrder || index === items.length - 1}
                  onClick={() => void move(record.id, items[index + 1].id)} />
              </Space> },
              { title: 'Title', dataIndex: 'title', key: 'title', onCell: () => ({ 'data-label': 'Title' } as React.HTMLAttributes<HTMLElement>), render: (text: string, record) => <a href={`/projects/${encodeURIComponent(record.id)}`} style={{ fontWeight: 500 }} onClick={event => { event.preventDefault(); event.stopPropagation(); navigate(`/projects/${record.id}`); }}>{text}</a> },
              { title: 'Year', dataIndex: 'year', key: 'year', onCell: () => ({ 'data-label': 'Year' } as React.HTMLAttributes<HTMLElement>), width: 100 },
              { title: 'Status', dataIndex: 'status', key: 'status', onCell: () => ({ 'data-label': 'Status' } as React.HTMLAttributes<HTMLElement>), width: 110, render: (status: string) => <Tag color={status?.toLowerCase() === 'published' ? 'green' : 'orange'}>{status?.toUpperCase() || 'PUBLISHED'}</Tag> },
              { title: 'Visibility', dataIndex: 'archive', key: 'archive', onCell: () => ({ 'data-label': 'Visibility' } as React.HTMLAttributes<HTMLElement>), width: 100, render: (archive: boolean) => <Tag color={archive ? 'default' : 'blue'}>{archive ? 'Archived' : 'Active'}</Tag> },
              { title: 'Actions', key: 'actions', onCell: () => ({ 'data-label': 'Actions' } as React.HTMLAttributes<HTMLElement>), width: 304, render: (_, record) => <div className="admin-project-actions">
                <Button disabled={busy || (record.archive && record.status?.toLowerCase() !== 'published')}
                  title={record.archive && record.status?.toLowerCase() !== 'published' ? 'Restore this post before publishing' : undefined}
                  onClick={event => { event.stopPropagation(); void setPublished(record); }}>
                  {record.status?.toLowerCase() === 'published' ? 'Unpublish' : 'Publish'}
                </Button>
                <Button disabled={busy} onClick={event => { event.stopPropagation(); void setArchive(record); }}>{record.archive ? 'Restore' : 'Archive'}</Button>
                <Button type="primary" disabled={busy} onClick={event => { event.stopPropagation(); navigate(`/admin/projects/${record.id}/edit`); }}>Edit</Button>
              </div> }
            ]}
            onRow={record => ({
              'data-testid': `project-row-${record.id}`,
              onClick: () => { if (!dragging.current) navigate(`/projects/${record.id}`); },
              onPointerEnter: event => {
                const source = projects.find(item => item.id === dragging.current);
                if (event.buttons === 1 && !saving.current && source && categoryOf(source) === type && source.id !== record.id) setDropTarget(record.id);
              },
              onPointerUp: event => {
                const source = dragging.current;
                if (source) { event.stopPropagation(); dragging.current = null; setDropTarget(null); void move(source, record.id); }
              },
              onDragOver: event => {
                const source = projects.find(item => item.id === dragging.current);
                if (!saving.current && source && categoryOf(source) === type && source.id !== record.id) {
                  event.preventDefault(); event.dataTransfer.dropEffect = 'move'; setDropTarget(record.id);
                }
              },
              onDragLeave: () => setDropTarget(null),
              onDrop: event => {
                event.preventDefault(); event.stopPropagation();
                const source = dragging.current;
                dragging.current = null; setDropTarget(null);
                if (source) void move(source, record.id);
              },
              style: { cursor: 'pointer', outline: dropTarget === record.id ? '2px solid #168313' : undefined }
            } as React.HTMLAttributes<HTMLTableRowElement>)} />
        </section>;
      })}
    </div>
  );
}
