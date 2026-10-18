import { useState } from 'react';
import { Card, Button, Tag, Space, Tabs, Typography, Popconfirm } from 'antd';
import {
  CheckCircleOutlined,
  CloseCircleOutlined,
  EyeOutlined,
  CodeOutlined,
  InfoCircleOutlined,
  FileTextOutlined,
  ApartmentOutlined,
} from '@ant-design/icons';

const { Title, Paragraph, Text } = Typography;

export interface ProjectDraftPreview {
  project_id: string;
  title: string;
  project_type?: string;
  category?: string;
  summary?: string;
  body_html?: string;
  technologies?: string[];
  is_draft?: boolean;
}

interface AdminProjectWizardProps {
  draft: ProjectDraftPreview;
  onApprove: (projectId: string) => Promise<void>;
  onReject: () => void;
  saving?: boolean;
}

export function AdminProjectWizard({
  draft,
  onApprove,
  onReject,
  saving = false,
}: AdminProjectWizardProps) {
  const [activeTab, setActiveTab] = useState<'preview' | 'metadata' | 'source'>('preview');

  const category = draft.project_type || draft.category || 'Academic project';
  const technologies = draft.technologies || [];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%', gap: 16 }}>
      {/* Action Header matching Image 2 */}
      <Card
        size="small"
        style={{
          borderRadius: 12,
          boxShadow: '0 2px 8px rgba(0,0,0,0.06)',
          border: '1px solid #e5e7eb',
        }}
        styles={{
          body: {
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: 12,
            padding: '12px 20px',
          },
        }}
      >
        <Space size="middle" align="center">
          <div
            style={{
              width: 36,
              height: 36,
              borderRadius: 8,
              background: '#1677ff',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              color: '#fff',
              fontSize: 18,
            }}
          >
            <ApartmentOutlined />
          </div>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <Title level={5} style={{ margin: 0, fontWeight: 700 }}>
                {draft.title || 'Untitled Draft Project'}
              </Title>
              <Tag color="orange" style={{ borderRadius: 12, fontWeight: 600 }}>
                Status: Inactive Draft
              </Tag>
            </div>
            <Text type="secondary" style={{ fontSize: 12 }}>
              ID: <code>{draft.project_id}</code> · Category: <b>{category}</b>
            </Text>
          </div>
        </Space>

        <Space size="small">
          <Button
            type="primary"
            icon={<CheckCircleOutlined />}
            loading={saving}
            onClick={() => void onApprove(draft.project_id)}
            style={{
              background: '#1a8917',
              borderColor: '#1a8917',
              fontWeight: 600,
              borderRadius: 8,
              height: 36,
            }}
          >
            Approve & Publish
          </Button>

          <Popconfirm
            title="Discard this draft?"
            description="Are you sure you want to discard this project draft?"
            onConfirm={onReject}
            okText="Yes, Discard"
            cancelText="Keep Editing"
          >
            <Button
              danger
              icon={<CloseCircleOutlined />}
              disabled={saving}
              style={{ borderRadius: 8, height: 36 }}
            >
              Discard
            </Button>
          </Popconfirm>

          <Button onClick={onReject} style={{ borderRadius: 8, height: 36 }}>
            Close Canvas
          </Button>
        </Space>
      </Card>

      {/* Main Review Canvas */}
      <Card
        style={{
          flex: 1,
          borderRadius: 12,
          boxShadow: '0 2px 8px rgba(0,0,0,0.06)',
          border: '1px solid #e5e7eb',
          overflow: 'hidden',
          display: 'flex',
          flexDirection: 'column',
        }}
        styles={{ body: { flex: 1, overflowY: 'auto', padding: 24 } }}
      >
        <Tabs
          activeKey={activeTab}
          onChange={(k) => setActiveTab(k as any)}
          style={{ marginBottom: 16 }}
          items={[
            {
              key: 'preview',
              label: (
                <span>
                  <EyeOutlined /> Article Preview
                </span>
              ),
            },
            {
              key: 'metadata',
              label: (
                <span>
                  <InfoCircleOutlined /> Project Metadata
                </span>
              ),
            },
            {
              key: 'source',
              label: (
                <span>
                  <CodeOutlined /> Raw HTML
                </span>
              ),
            },
          ]}
        />

        {activeTab === 'preview' && (
          <div style={{ maxWidth: 860, margin: '0 auto', width: '100%' }}>
            <div style={{ marginBottom: 20 }}>
              <Tag color="blue" style={{ borderRadius: 4, textTransform: 'uppercase', fontWeight: 600 }}>
                {category}
              </Tag>
              <h1 style={{ fontSize: '28px', fontWeight: 800, margin: '12px 0 8px 0', lineHeight: 1.25 }}>
                {draft.title}
              </h1>
              {draft.summary && (
                <Paragraph style={{ fontSize: 16, color: '#4b5563', lineHeight: 1.6, fontStyle: 'italic' }}>
                  {draft.summary}
                </Paragraph>
              )}
              {technologies.length > 0 && (
                <div style={{ marginTop: 12 }}>
                  <Space wrap size={[6, 6]}>
                    {technologies.map((tech) => (
                      <Tag key={tech} color="default" style={{ borderRadius: 12, fontSize: 12 }}>
                        {tech}
                      </Tag>
                    ))}
                  </Space>
                </div>
              )}
            </div>

            <hr style={{ border: 'none', borderTop: '1px solid #e5e7eb', margin: '24px 0' }} />

            {draft.body_html ? (
              <div
                className="article-body"
                dangerouslySetInnerHTML={{ __html: draft.body_html }}
                style={{ fontSize: 15, lineHeight: 1.7 }}
              />
            ) : (
              <div style={{ textAlign: 'center', padding: '40px 0', color: '#9ca3af' }}>
                <FileTextOutlined style={{ fontSize: 36, marginBottom: 8 }} />
                <p>No article body HTML generated yet. Ask the Copilot to write the body sections.</p>
              </div>
            )}
          </div>
        )}

        {activeTab === 'metadata' && (
          <div style={{ maxWidth: 640 }}>
            <Title level={5}>Project Metadata Specifications</Title>
            <div style={{ display: 'grid', gridTemplateColumns: '140px 1fr', rowGap: 14, fontSize: 14 }}>
              <Text strong>Slug Identifier:</Text>
              <Text code>{draft.project_id}</Text>

              <Text strong>Category:</Text>
              <Text>{category}</Text>

              <Text strong>Summary:</Text>
              <Paragraph style={{ margin: 0 }}>{draft.summary || 'None provided'}</Paragraph>

              <Text strong>Technologies:</Text>
              <div>
                <Space wrap>
                  {technologies.map((t) => (
                    <Tag key={t}>{t}</Tag>
                  ))}
                </Space>
              </div>

              <Text strong>Status:</Text>
              <Tag color="orange">Inactive Draft (Pending Admin Approval)</Tag>
            </div>
          </div>
        )}

        {activeTab === 'source' && (
          <div>
            <Title level={5}>Generated HTML Markup</Title>
            <pre
              style={{
                background: '#f8fafc',
                padding: 16,
                borderRadius: 8,
                border: '1px solid #e2e8f0',
                fontSize: 13,
                maxHeight: 500,
                overflow: 'auto',
                whiteSpace: 'pre-wrap',
                wordBreak: 'break-word',
              }}
            >
              {draft.body_html || '<!-- Empty body HTML -->'}
            </pre>
          </div>
        )}
      </Card>
    </div>
  );
}
