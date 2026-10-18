import { useState, useRef, useEffect } from 'react';
import {
  Drawer,
  Button,
  Input,
  Space,
  Tag,
  Typography,
  Card,
  Collapse,
  Alert,
  message,
  Tooltip,
} from 'antd';
import {
  RobotOutlined,
  SendOutlined,
  CopyOutlined,
  CloseCircleOutlined,
  LoadingOutlined,
  ClockCircleOutlined,
  ToolOutlined,
} from '@ant-design/icons';

const { Text, Paragraph } = Typography;

export interface AgentStep {
  step: number;
  thought: string;
  tool_call?: {
    id: string;
    name: string;
    arguments: Record<string, any>;
  } | null;
  tool_result?: Record<string, any> | null;
  duration_ms: number;
  error_message?: string | null;
}

export interface ChatMessage {
  id: string;
  sender: 'user' | 'agent';
  text: string;
  trace_id?: string;
  iterations?: AgentStep[];
  total_latency_ms?: number;
  error?: string;
}

interface AdminAgentDrawerProps {
  open: boolean;
  onClose: () => void;
}

const STARTER_PROMPTS = [
  'Archive tiki-warehouse-operations and confirm',
  'Unarchive tiki-warehouse-operations',
  "Draft a new project 'FastAPI FastMCP Agent' with category 'Academic project'",
  "Send an admin alert with subject 'Maintenance' and message 'All systems healthy'",
];

export function AdminAgentDrawer({ open, onClose }: AdminAgentDrawerProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: 'welcome',
      sender: 'agent',
      text: 'Hello! I am your Autonomous Admin AI Agent. You can ask me to draft projects, archive or restore case studies, upload diagrams, or dispatch SNS operational alerts.',
    },
  ]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    if (open) {
      scrollToBottom();
    }
  }, [messages, open]);

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
    message.success(`Copied: ${text}`);
  };

  const handleSend = async (commandToSend?: string) => {
    const command = (commandToSend || input).trim();
    if (!command || loading) return;

    const userMsg: ChatMessage = {
      id: `user-${Date.now()}`,
      sender: 'user',
      text: command,
    };
    setMessages((prev) => [...prev, userMsg]);
    setInput('');
    setLoading(true);

    try {
      const token = localStorage.getItem('admin-token');
      const headers: Record<string, string> = {
        'Content-Type': 'application/json',
      };
      if (token) {
        headers['Authorization'] = `Bearer ${token}`;
      }

      const response = await fetch('/api/admin/agent/chat', {
        method: 'POST',
        headers,
        credentials: 'include',
        body: JSON.stringify({ command }),
      });

      const data = await response.json();

      if (!response.ok) {
        const errorDetail = data?.detail || {};
        const traceId = errorDetail.trace_id || `err-${Date.now().toString(16)}`;
        const errorText = errorDetail.message || 'Operation failed.';

        const errorMsg: ChatMessage = {
          id: `agent-${Date.now()}`,
          sender: 'agent',
          text: errorText,
          trace_id: traceId,
          error: errorText,
        };
        setMessages((prev) => [...prev, errorMsg]);
        return;
      }

      const agentMsg: ChatMessage = {
        id: `agent-${Date.now()}`,
        sender: 'agent',
        text: data.answer || 'Operation completed.',
        trace_id: data.trace_id,
        iterations: data.iterations || [],
        total_latency_ms: data.total_latency_ms,
      };
      setMessages((prev) => [...prev, agentMsg]);

      // Trigger automatic UI refresh across admin tabs
      window.dispatchEvent(new CustomEvent('portfolio:projects-updated'));
    } catch (err: any) {
      const fallbackTraceId = `agent-trace-${Date.now().toString(16).slice(-8)}`;
      setMessages((prev) => [
        ...prev,
        {
          id: `agent-${Date.now()}`,
          sender: 'agent',
          text: 'Network error or backend unreachable.',
          trace_id: fallbackTraceId,
          error: err?.message || 'Failed to communicate with Admin Agent backend.',
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <Drawer
      title={
        <Space>
          <RobotOutlined style={{ fontSize: '20px', color: '#1677ff' }} />
          <span>Autonomous Admin AI Agent</span>
          <Tag color="processing">FastMCP + Gemini</Tag>
        </Space>
      }
      placement="right"
      width={560}
      open={open}
      onClose={onClose}
      styles={{
        body: {
          display: 'flex',
          flexDirection: 'column',
          padding: '16px',
          background: '#fafafa',
        },
      }}
    >
      {/* Message List */}
      <div style={{ flex: 1, overflowY: 'auto', marginBottom: '16px' }}>
        {messages.map((msg) => (
          <div
            key={msg.id}
            style={{
              display: 'flex',
              flexDirection: 'column',
              alignItems: msg.sender === 'user' ? 'flex-end' : 'flex-start',
              marginBottom: '16px',
            }}
          >
            <div
              style={{
                maxWidth: '90%',
                padding: '12px 16px',
                borderRadius: '12px',
                background: msg.sender === 'user' ? '#1677ff' : '#ffffff',
                color: msg.sender === 'user' ? '#ffffff' : '#1f1f1f',
                boxShadow: '0 2px 6px rgba(0,0,0,0.06)',
                border: msg.sender === 'user' ? 'none' : '1px solid #f0f0f0',
              }}
            >
              <Paragraph style={{ margin: 0, color: 'inherit', whiteSpace: 'pre-wrap' }}>
                {msg.text}
              </Paragraph>

              {/* Execution Trace Accordion */}
              {msg.iterations && msg.iterations.length > 0 && (
                <div style={{ marginTop: '12px' }}>
                  <Collapse
                    size="small"
                    ghost
                    items={[
                      {
                        key: 'trace',
                        label: (
                          <Space orientation="horizontal" size="small">
                            <ToolOutlined />
                            <Text type="secondary" style={{ fontSize: '12px' }}>
                              Execution Trace ({msg.iterations.length} steps, {msg.total_latency_ms}ms)
                            </Text>
                          </Space>
                        ),
                        children: (
                          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                            {msg.iterations.map((step) => (
                              <Card key={step.step} size="small" style={{ background: '#f5f5f5' }}>
                                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '4px' }}>
                                  <Text strong style={{ fontSize: '12px' }}>
                                    Step {step.step}: {step.tool_call?.name || 'Thought'}
                                  </Text>
                                  <Tag icon={<ClockCircleOutlined />} color="default">
                                    {step.duration_ms}ms
                                  </Tag>
                                </div>
                                <Text type="secondary" style={{ fontSize: '12px', display: 'block', marginBottom: '6px' }}>
                                  {step.thought}
                                </Text>
                                {step.tool_call && (
                                  <div style={{ background: '#fff', padding: '6px', borderRadius: '4px', fontSize: '11px', fontFamily: 'monospace' }}>
                                    <div>Args: {JSON.stringify(step.tool_call.arguments)}</div>
                                    {step.tool_result && (
                                      <div style={{ color: '#52c41a', marginTop: '4px' }}>
                                        Result: {JSON.stringify(step.tool_result)}
                                      </div>
                                    )}
                                    {step.error_message && (
                                      <div style={{ color: '#ff4d4f', marginTop: '4px' }}>
                                        Error: {step.error_message}
                                      </div>
                                    )}
                                  </div>
                                )}
                              </Card>
                            ))}
                          </div>
                        ),
                      },
                    ]}
                  />
                </div>
              )}

              {/* Reference ID Error Alert */}
              {msg.error && msg.trace_id && (
                <Alert
                  type="error"
                  showIcon
                  icon={<CloseCircleOutlined />}
                  style={{ marginTop: '12px' }}
                  message={
                    <div>
                      <div>Action encountered an error.</div>
                      <div style={{ marginTop: '6px', display: 'flex', alignItems: 'center', gap: '8px' }}>
                        <Text strong style={{ fontSize: '12px' }}>
                          Reference ID:
                        </Text>
                        <Tag color="red" style={{ margin: 0, fontFamily: 'monospace' }}>
                          {msg.trace_id}
                        </Tag>
                        <Tooltip title="Copy Reference ID for ops triage">
                          <Button
                            size="small"
                            type="dashed"
                            icon={<CopyOutlined />}
                            onClick={() => copyToClipboard(msg.trace_id!)}
                          >
                            Copy
                          </Button>
                        </Tooltip>
                      </div>
                    </div>
                  }
                />
              )}

              {/* Trace ID Tag on Success */}
              {!msg.error && msg.trace_id && (
                <div style={{ marginTop: '8px', display: 'flex', justifyContent: 'flex-end', alignItems: 'center', gap: '4px' }}>
                  <Text type="secondary" style={{ fontSize: '11px' }}>
                    Trace:
                  </Text>
                  <Tag
                    color="default"
                    style={{ fontSize: '10px', cursor: 'pointer', margin: 0 }}
                    onClick={() => copyToClipboard(msg.trace_id!)}
                  >
                    {msg.trace_id}
                  </Tag>
                </div>
              )}
            </div>
          </div>
        ))}
        {loading && (
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '12px' }}>
            <LoadingOutlined style={{ fontSize: '20px', color: '#1677ff' }} />
            <Text type="secondary">Admin Agent is reasoning and executing tools...</Text>
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* Starter Prompts */}
      <div style={{ marginBottom: '12px' }}>
        <Text type="secondary" style={{ fontSize: '12px', display: 'block', marginBottom: '6px' }}>
          Suggested Quick Actions:
        </Text>
        <Space wrap size={[4, 6]}>
          {STARTER_PROMPTS.map((prompt) => (
            <Tag
              key={prompt}
              color="blue"
              style={{ cursor: 'pointer', padding: '2px 8px' }}
              onClick={() => handleSend(prompt)}
            >
              {prompt}
            </Tag>
          ))}
        </Space>
      </div>

      {/* Input Box */}
      <div style={{ display: 'flex', gap: '8px' }}>
        <Input.TextArea
          rows={2}
          value={input}
          placeholder="Command the Admin Agent (e.g. 'Draft new project', 'Archive project', 'Send alert')..."
          onChange={(e) => setInput(e.target.value)}
          onPressEnter={(e) => {
            if (!e.shiftKey) {
              e.preventDefault();
              void handleSend();
            }
          }}
          disabled={loading}
        />
        <Button
          type="primary"
          icon={<SendOutlined />}
          style={{ height: 'auto', minHeight: '54px' }}
          onClick={() => void handleSend()}
          loading={loading}
        >
          Send
        </Button>
      </div>
    </Drawer>
  );
}
