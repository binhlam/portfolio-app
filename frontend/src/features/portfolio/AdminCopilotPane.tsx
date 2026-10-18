import React, { useEffect, useRef, useState } from 'react';
import { Button, Input, Tag, Typography, message } from 'antd';
import {
  RobotOutlined,
  SendOutlined,
  PaperClipOutlined,
  CopyOutlined,
  CheckOutlined,
  CloseOutlined,
  FileTextOutlined,
  DownOutlined,
  UpOutlined,
} from '@ant-design/icons';
import type { ProjectDraftPreview } from './AdminProjectWizard';

const { Text } = Typography;
const { TextArea } = Input;

export interface ChatMessage {
  id: string;
  sender: 'user' | 'agent';
  text: string;
  trace_id?: string;
  iterations?: Array<{
    step: number;
    thought: string;
    tool_call?: {
      id: string;
      name: string;
      arguments: Record<string, any>;
    };
    tool_result?: any;
    duration_ms: number;
    error_message?: string | null;
  }>;
  total_latency_ms?: number;
  error?: string;
  attachment?: {
    name: string;
    size: number;
  };
}

interface AdminCopilotPaneProps {
  onClose: () => void;
  onDraftPreview: (draft: ProjectDraftPreview) => void;
  activeDraftId?: string;
}

const STARTER_PROMPTS = [
  'Draft a new project for Li & Fung PLM AI Pipeline',
  'Archive tiki-warehouse-operations and confirm',
  'Unarchive tiki-warehouse-operations',
  'Send an admin alert with subject "Health Check" and message "All systems operational"',
];

export function AdminCopilotPane({
  onClose,
  onDraftPreview,
  activeDraftId,
}: AdminCopilotPaneProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: 'welcome',
      sender: 'agent',
      text: 'Hello, Thai Binh Lam. I am your Autonomous Admin Copilot. You can ask me to draft projects, manage case studies, upload diagrams to S3/CloudFront, or drop Word, Excel, CSV, and PDF documents for instant synthesis.',
    },
  ]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [attachedFile, setAttachedFile] = useState<File | null>(null);
  const [expandedTraceId, setExpandedTraceId] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [isDragOver, setIsDragOver] = useState(false);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, loading]);

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedId(text);
    message.success(`Copied: ${text}`);
    setTimeout(() => setCopiedId(null), 2500);
  };

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      setAttachedFile(e.target.files[0]);
    }
  };

  const handleSend = async (commandToSend?: string) => {
    const command = (commandToSend || input).trim();
    if ((!command && !attachedFile) || loading) return;

    const fileToUpload = attachedFile;
    const userMsg: ChatMessage = {
      id: `user-${Date.now()}`,
      sender: 'user',
      text: command || (fileToUpload ? `Please analyze this attached document: ${fileToUpload.name}` : ''),
      attachment: fileToUpload
        ? {
            name: fileToUpload.name,
            size: fileToUpload.size,
          }
        : undefined,
    };

    setMessages((prev) => [...prev, userMsg]);
    setInput('');
    setAttachedFile(null);
    setLoading(true);

    try {
      const token = localStorage.getItem('admin-token');
      const headers: Record<string, string> = {};
      if (token) {
        headers['Authorization'] = `Bearer ${token}`;
      }

      let response: Response;

      if (fileToUpload) {
        // Multipart upload
        const formData = new FormData();
        formData.append('command', command || `Analyze ${fileToUpload.name} and draft a portfolio project post.`);
        formData.append('file', fileToUpload);

        response = await fetch('/api/admin/agent/chat-upload', {
          method: 'POST',
          headers,
          credentials: 'include',
          body: formData,
        });
      } else {
        // Standard JSON chat
        response = await fetch('/api/admin/agent/chat', {
          method: 'POST',
          headers: {
            ...headers,
            'Content-Type': 'application/json',
          },
          credentials: 'include',
          body: JSON.stringify({ command }),
        });
      }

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

      // If the agent created or proposed a draft preview, notify parent wizard!
      if (data.draft_preview) {
        onDraftPreview(data.draft_preview);
      }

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
    <div
      style={{
        width: '100%',
        height: '100%',
        background: '#f8fafc',
        display: 'flex',
        flexDirection: 'column',
        overflow: 'hidden',
      }}
    >
      {/* Copilot Header (Matching Image 1 & 2) */}
      <div
        style={{
          padding: '16px 20px',
          height: 72,
          borderBottom: '1.5px solid #e2e8f0',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          background: '#ffffff',
          flexShrink: 0,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <div
            style={{
              width: 32,
              height: 32,
              borderRadius: '50%',
              background: '#2563eb',
              color: '#fff',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontSize: 16,
            }}
          >
            <RobotOutlined />
          </div>
          <div>
            <div style={{ fontSize: 15, fontWeight: 700, color: '#111827' }}>
              Hello, Thai Binh Lam
            </div>
            <div style={{ fontSize: 12, color: '#6b7280' }}>
              Autonomous Admin Copilot · FastMCP
            </div>
          </div>
        </div>

        <Button
          type="text"
          shape="circle"
          icon={<CloseOutlined />}
          onClick={onClose}
          style={{ color: '#6b7280' }}
        />
      </div>

      {/* Message History */}
      <div
        style={{
          flex: 1,
          overflowY: 'auto',
          padding: 16,
          display: 'flex',
          flexDirection: 'column',
          gap: 16,
        }}
      >
        {/* Starter Chips */}
        {messages.length <= 2 && (
          <div style={{ marginBottom: 4 }}>
            <Text type="secondary" style={{ fontSize: 12, marginBottom: 8, display: 'block' }}>
              Suggested Actions:
            </Text>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              {STARTER_PROMPTS.map((prompt, idx) => (
                <Button
                  key={idx}
                  size="small"
                  onClick={() => void handleSend(prompt)}
                  disabled={loading}
                  style={{
                    textAlign: 'left',
                    borderRadius: 8,
                    fontSize: 12,
                    height: 'auto',
                    padding: '6px 12px',
                    whiteSpace: 'normal',
                    background: '#ffffff',
                    borderColor: '#cbd5e1',
                    boxShadow: '0 1px 2px rgba(0, 0, 0, 0.04)',
                  }}
                >
                  ⚡ {prompt}
                </Button>
              ))}
            </div>
          </div>
        )}

        {messages.map((msg) => {
          const isUser = msg.sender === 'user';
          return (
            <div
              key={msg.id}
              style={{
                display: 'flex',
                flexDirection: 'column',
                alignItems: isUser ? 'flex-end' : 'flex-start',
                maxWidth: '100%',
              }}
            >
              <div
                style={{
                  background: isUser ? '#18181b' : '#ffffff',
                  color: isUser ? '#fafafa' : '#0f172a',
                  border: isUser ? 'none' : '1px solid #e2e8f0',
                  borderRadius: isUser ? '16px 16px 2px 16px' : '16px 16px 16px 2px',
                  padding: '12px 16px',
                  fontSize: 14,
                  lineHeight: 1.6,
                  wordBreak: 'break-word',
                  boxShadow: isUser ? '0 2px 6px rgba(0,0,0,0.15)' : '0 1px 4px rgba(0,0,0,0.05)',
                  maxWidth: '92%',
                }}
              >
                {/* File Attachment Pill */}
                {msg.attachment && (
                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: 6,
                      background: isUser ? 'rgba(255,255,255,0.15)' : '#e2e8f0',
                      padding: '4px 10px',
                      borderRadius: 12,
                      fontSize: 12,
                      marginBottom: 8,
                      width: 'fit-content',
                    }}
                  >
                    <FileTextOutlined />
                    <span>{msg.attachment.name}</span>
                    <span style={{ opacity: 0.7 }}>
                      ({Math.round(msg.attachment.size / 1024)} KB)
                    </span>
                  </div>
                )}

                <div style={{ whiteSpace: 'pre-wrap' }}>{msg.text}</div>

                {/* Collapsible ReAct Trace */}
                {msg.iterations && msg.iterations.length > 0 && (
                  <div style={{ marginTop: 12, borderTop: '1px solid #e2e8f0', paddingTop: 8 }}>
                    <div
                      onClick={() =>
                        setExpandedTraceId((prev) => (prev === msg.id ? null : msg.id))
                      }
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        cursor: 'pointer',
                        fontSize: 12,
                        color: '#2563eb',
                        fontWeight: 600,
                      }}
                    >
                      <span>
                        🔍 Thought & Tool Trace ({msg.iterations.length} step
                        {msg.iterations.length > 1 ? 's' : ''})
                      </span>
                      {expandedTraceId === msg.id ? <UpOutlined /> : <DownOutlined />}
                    </div>

                    {expandedTraceId === msg.id && (
                      <div
                        style={{
                          marginTop: 8,
                          background: '#fff',
                          border: '1px solid #e2e8f0',
                          borderRadius: 8,
                          padding: 10,
                          fontSize: 12,
                          color: '#334155',
                        }}
                      >
                        {msg.iterations.map((step, sIdx) => (
                          <div
                            key={sIdx}
                            style={{
                              marginBottom: sIdx < msg.iterations!.length - 1 ? 8 : 0,
                              paddingBottom: sIdx < msg.iterations!.length - 1 ? 8 : 0,
                              borderBottom:
                                sIdx < msg.iterations!.length - 1
                                  ? '1px dashed #e2e8f0'
                                  : 'none',
                            }}
                          >
                            <div style={{ fontWeight: 600, color: '#0f172a' }}>
                              Step {step.step}: <code>{step.tool_call?.name || 'Reasoning'}</code>{' '}
                              ({step.duration_ms}ms)
                            </div>
                            {step.thought && (
                              <div style={{ color: '#64748b', fontStyle: 'italic', marginTop: 2 }}>
                                "{step.thought}"
                              </div>
                            )}
                            {step.tool_call?.arguments && (
                              <pre
                                style={{
                                  background: '#f8fafc',
                                  padding: 6,
                                  borderRadius: 4,
                                  fontSize: 11,
                                  marginTop: 4,
                                  overflow: 'auto',
                                  maxHeight: 120,
                                }}
                              >
                                {JSON.stringify(step.tool_call.arguments, null, 2)}
                              </pre>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                {/* Reference ID copy pill */}
                {msg.trace_id && (
                  <div
                    style={{
                      marginTop: 8,
                      display: 'flex',
                      alignItems: 'center',
                      gap: 6,
                      fontSize: 11,
                      color: isUser ? '#a1a1aa' : '#94a3b8',
                    }}
                  >
                    <span>Ref: <code>{msg.trace_id}</code></span>
                    <span
                      onClick={() => copyToClipboard(msg.trace_id!)}
                      style={{ cursor: 'pointer', color: '#2563eb' }}
                      title="Copy Reference ID for log triage"
                    >
                      {copiedId === msg.trace_id ? (
                        <CheckOutlined style={{ color: '#16a34a' }} />
                      ) : (
                        <CopyOutlined />
                      )}
                    </span>
                  </div>
                )}
              </div>
            </div>
          );
        })}

        {/* Thinking Indicator matching Image 1 & 2 */}
        {loading && (
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, margin: '4px 0' }}>
            <div
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 8,
                background: '#f1f5f9',
                border: '1px solid #e2e8f0',
                padding: '6px 14px',
                borderRadius: 20,
                fontSize: 13,
                fontWeight: 600,
                color: '#2563eb',
              }}
            >
              <RobotOutlined spin style={{ fontSize: 16 }} />
              <span>Thinking...</span>
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Input Box with Context & Drag-and-Drop File Upload */}
      <div
        style={{
          padding: '14px 16px 16px',
          borderTop: '1.5px solid #e2e8f0',
          background: '#ffffff',
          boxShadow: '0 -4px 16px rgba(0, 0, 0, 0.04)',
          flexShrink: 0,
        }}
        onDragOver={(e) => {
          e.preventDefault();
          setIsDragOver(true);
        }}
        onDragLeave={() => setIsDragOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setIsDragOver(false);
          if (e.dataTransfer.files && e.dataTransfer.files[0]) {
            setAttachedFile(e.dataTransfer.files[0]);
          }
        }}
      >
        {/* Context Selector Pill */}
        <div style={{ marginBottom: 8, display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <Tag
            color="default"
            style={{
              borderRadius: 12,
              fontSize: 12,
              padding: '2px 10px',
              cursor: 'pointer',
              background: '#f1f5f9',
              border: '1px solid #cbd5e1',
            }}
          >
            {activeDraftId ? `Reviewing: ${activeDraftId}` : 'Context: Projects ⌄'}
          </Tag>
          <Text type="secondary" style={{ fontSize: 11 }}>
            Supports Word, PDF, Excel, CSV
          </Text>
        </div>

        {/* Attached file chip */}
        {attachedFile && (
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              background: '#eff6ff',
              border: '1px solid #bfdbfe',
              borderRadius: 8,
              padding: '6px 12px',
              fontSize: 12,
              color: '#1e40af',
              marginBottom: 8,
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 6, overflow: 'hidden' }}>
              <FileTextOutlined />
              <span style={{ fontWeight: 600, textOverflow: 'ellipsis', overflow: 'hidden', whiteSpace: 'nowrap' }}>
                {attachedFile.name}
              </span>
              <span style={{ opacity: 0.7 }}>
                ({Math.round(attachedFile.size / 1024)} KB)
              </span>
            </div>
            <CloseOutlined
              onClick={() => setAttachedFile(null)}
              style={{ cursor: 'pointer', marginLeft: 8 }}
            />
          </div>
        )}

        {/* Input Textarea & Actions Container */}
        <div
          style={{
            border: isDragOver ? '2px dashed #2563eb' : '1.5px solid #cbd5e1',
            borderRadius: 12,
            padding: '8px 12px',
            background: isDragOver ? '#eff6ff' : '#ffffff',
            boxShadow: '0 1px 3px rgba(0, 0, 0, 0.04)',
            display: 'flex',
            flexDirection: 'column',
            gap: 8,
          }}
        >
          <TextArea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                void handleSend();
              }
            }}
            placeholder={
              attachedFile
                ? `Give instructions for ${attachedFile.name}...`
                : 'Ask me anything or drop documents here...'
            }
            autoSize={{ minRows: 2, maxRows: 5 }}
            variant="borderless"
            disabled={loading}
            style={{ padding: 0, resize: 'none', fontSize: 14 }}
          />

          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <div>
              <input
                type="file"
                ref={fileInputRef}
                style={{ display: 'none' }}
                accept=".docx,.doc,.pdf,.xlsx,.xls,.csv"
                onChange={handleFileSelect}
              />
              <Button
                type="text"
                shape="circle"
                icon={<PaperClipOutlined style={{ fontSize: 16, color: '#6b7280' }} />}
                onClick={() => fileInputRef.current?.click()}
                disabled={loading}
                title="Attach Word, PDF, Excel, or CSV document"
              />
            </div>

            <Button
              type="primary"
              shape="circle"
              icon={<SendOutlined />}
              onClick={() => void handleSend()}
              loading={loading}
              disabled={!input.trim() && !attachedFile}
              style={{ background: '#2563eb' }}
            />
          </div>
        </div>
      </div>
    </div>
  );
}
