import { useEffect, useState } from 'react';
import { Alert, Button, Popconfirm, Space, Table, Tag, Typography } from 'antd';
import { DeleteOutlined, ReloadOutlined } from '@ant-design/icons';

type ChatEntry = {
  id: string; created_at: string; question: string; answer: string;
  source: 'typed' | 'suggested'; status: 'answered' | 'unsupported' | 'error';
  ip_address: string; country: string; project_id: string | null;
};
type ChatPage = { items: ChatEntry[]; total: number };

export function VisitorChatHistory() {
  const [data, setData] = useState<ChatPage>({ items: [], total: 0 });
  const [page, setPage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [deleting, setDeleting] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setError('');
    fetch(`/api/admin/visitor-chat?page=${page}&page_size=20`, { signal: controller.signal })
      .then(async response => {
        if (!response.ok) throw new Error('Could not load visitor conversations. Check your admin session and retry.');
        return response.json() as Promise<ChatPage>;
      }).then(value => { if (!controller.signal.aborted) setData(value); })
      .catch(problem => { if (!controller.signal.aborted) setError(problem.message); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [page, refresh]);

  async function remove(id: string) {
    setDeleting(id); setError('');
    try {
      const response = await fetch(`/api/admin/visitor-chat/${encodeURIComponent(id)}`, { method: 'DELETE' });
      if (!response.ok) throw new Error('Could not delete this conversation. Please retry.');
      if (data.items.length === 1 && page > 1) setPage(page - 1);
      else setRefresh(value => value + 1);
    } catch (problem) { setError((problem as Error).message); }
    finally { setDeleting(null); }
  }

  return <div style={{ padding: 24 }}>
    <Space style={{ width: '100%', justifyContent: 'space-between' }} wrap>
      <Typography.Title level={2}>Visitor Chat</Typography.Title>
      <Button icon={<ReloadOutlined />} onClick={() => setRefresh(value => value + 1)} loading={loading}>Refresh</Button>
    </Space>
    <Typography.Paragraph type="secondary">
      Submitted questions and replies, kept until you delete them. Local traffic and connections registered through Admin are excluded.
      Country is approximate; an IP address is not a unique person. Expand a row to read the conversation.
    </Typography.Paragraph>
    {error && <Alert type="error" showIcon title={error} style={{ marginBottom: 16 }} />}
    <Table<ChatEntry> rowKey="id" loading={loading} dataSource={data.items} scroll={{ x: 880 }}
      locale={{ emptyText: error ? 'History unavailable. Use Refresh to retry.' : 'No visitor conversations recorded yet.' }}
      pagination={{ current: page, pageSize: 20, total: data.total, showSizeChanger: false,
        onChange: setPage, showTotal: total => `${total} conversations` }}
      expandable={{ rowExpandable: () => true, expandedRowRender: entry => <div style={{ maxWidth: 900, overflowWrap: 'anywhere' }}>
        <Typography.Title level={5}>Question</Typography.Title>
        <p style={{ whiteSpace: 'pre-wrap' }}>{entry.question}</p>
        <Typography.Title level={5}>{entry.status === 'error' ? 'Message shown to visitor' : 'Answer'}</Typography.Title>
        <p style={{ whiteSpace: 'pre-wrap' }}>{entry.answer}</p>
        {entry.project_id && <Typography.Text type="secondary">Article: {entry.project_id}</Typography.Text>}
      </div> }}
      columns={[
        { title: 'Time', dataIndex: 'created_at', width: 175, render: value => new Date(value).toLocaleString() },
        { title: 'Visitor', width: 170, render: (_, entry) => <><div>{entry.country}</div><Typography.Text type="secondary">{entry.ip_address}</Typography.Text></> },
        { title: 'Source', dataIndex: 'source', width: 110, render: value => <Tag color={value === 'suggested' ? 'blue' : 'default'}>{value === 'suggested' ? 'Suggested' : 'Typed'}</Tag> },
        { title: 'Question', dataIndex: 'question', ellipsis: true },
        { title: 'Result', dataIndex: 'status', width: 120, render: value => <Tag color={value === 'answered' ? 'green' : value === 'error' ? 'red' : 'gold'}>{value === 'answered' ? 'Answered' : value === 'error' ? 'Error' : 'Unsupported'}</Tag> },
        { title: '', width: 65, render: (_, entry) => <Popconfirm title="Delete this conversation?" description="The saved question and answer will be permanently removed." okText="Delete" okButtonProps={{ danger: true }} onConfirm={() => remove(entry.id)}>
          <Button aria-label="Delete conversation" danger type="text" icon={<DeleteOutlined />} loading={deleting === entry.id} />
        </Popconfirm> },
      ]} />
  </div>;
}
