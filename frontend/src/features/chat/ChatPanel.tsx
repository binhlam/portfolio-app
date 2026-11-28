import { useEffect, useRef, useState } from 'react';
import { Alert, Button, Collapse, Input, Spin, Tag } from 'antd';
import { ArrowUpOutlined, CodeOutlined, MessageOutlined, ReloadOutlined } from '@ant-design/icons';
import { Link } from 'react-router-dom';
import { ApiError, request, type ChatResponse, type Health, type TraceEvent } from '../../shared/api/client';


const PROJECT_EXAMPLES = [
  'What was the main challenge in this project, and how did Binh address it?',
  'How was the solution implemented, and what did it produce?',
];

const EXAMPLES = [
  'Who is Thai Binh Lam?',
  "What are Binh's tech stack and strengths?",
];
const SESSION_KEY = 'portfolio-chat-session';
const SESSION_PATTERN = /^[A-Za-z0-9_-]{8,64}$/;
let memorySession: string | null = null;

/** One random ID per browser-tab visit. It groups a visitor's questions in observability and identifies no one. */
export function chatSessionId(): string {
  try {
    const stored = sessionStorage.getItem(SESSION_KEY);
    if (stored && SESSION_PATTERN.test(stored)) return stored;
  } catch { /* Storage can be blocked (private mode); the ID then lives in memory for this page. */ }
  memorySession ??= typeof crypto.randomUUID === 'function'
    ? crypto.randomUUID()
    : Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, '0')).join('');
  try { sessionStorage.setItem(SESSION_KEY, memorySession); } catch { /* keep the in-memory ID */ }
  return memorySession;
}

type QuestionSource = 'typed' | 'suggested';
type Exchange = { question: string; source: QuestionSource; response?: ChatResponse; error?: ApiError };

function Trace({ events }: { events: TraceEvent[] }) {
  if (events.length === 0) return null;
  return <Collapse ghost className="trace" items={[{
    key: 'trace', label: <span><CodeOutlined /> View MCP trace <span className="trace-count">{events.length} steps</span></span>,
    children: <ol className="trace-events">{events.map((event, index) => <li key={`${event.step}-${index}`}>
      <div className="trace-event-heading"><strong>{event.label}</strong><span>{event.elapsed_ms} ms</span></div>
      <details><summary>Details</summary><pre>{JSON.stringify(event.data, null, 2)}</pre></details>
    </li>)}</ol>,
  }]} />;
}

export function ChatPanel({ projectId, health, onRefresh, onFilter }: {
  projectId: string | null; health: Health | null; onRefresh: () => void; onFilter?: (tech: string[] | null) => void;
}) {
  const [question, setQuestion] = useState('');
  const [source, setSource] = useState<QuestionSource>('typed');
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const [loading, setLoading] = useState(false);
  const input = useRef<React.ComponentRef<typeof Input.TextArea>>(null);
  const activeRequest = useRef<AbortController | null>(null);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => () => activeRequest.current?.abort(), []);
  useEffect(() => { end.current?.scrollIntoView({ block: 'nearest' }); }, [loading, exchanges]);

  async function ask(value: string, origin: QuestionSource = source) {
    const text = value.trim();
    if (!text || loading) return;
    setQuestion('');
    setSource('typed');
    setLoading(true);
    const controller = new AbortController();
    activeRequest.current = controller;
    setExchanges(previous => [...previous, { question: text, source: origin }]);
    try {
      const response = await request<ChatResponse>('/chat', {
        method: 'POST', body: JSON.stringify({ question: text, project_id: projectId || null, source: origin, session_id: chatSessionId() }),
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(85000)]),
      });
      setExchanges(previous => [...previous.slice(0, -1), { question: text, source: origin, response }]);
      
      // Execute side effects if present in trace
      const filterEvent = response.trace.find(t => t.step === 'Tool call: filter_projects');
      if (filterEvent && onFilter) {
        const args = (filterEvent.data as any).arguments || {};
        onFilter(args.technologies || null);
      } else if (onFilter) {
        onFilter(null);
      }
    } catch (error) {
      if (controller.signal.aborted) return;
      const problem = error instanceof ApiError ? error : new ApiError('The request could not be completed.');
      setExchanges(previous => [...previous.slice(0, -1), { question: text, source: origin, error: problem }]);
    } finally {
      if (!controller.signal.aborted) {
        setLoading(false);
        input.current?.focus();
      }
    }
  }

  return <section className="chat-panel" aria-labelledby="chat-heading">
    <div className="chat-title"><MessageOutlined /><h2 id="chat-heading">Ask about the work</h2></div>
    <p className="chat-intro">Ask about Binh's projects and experience. I can summarize a project, explain a technical decision, or find where a technology was used.</p>
    {health?.chat === 'missing_api_key' && <div className="chat-setup" role="status">
      <strong>Chat is not connected yet.</strong>
      <p>You can still explore the full case study.</p>
      <Button size="small" type="text" icon={<ReloadOutlined aria-hidden="true" />} onClick={onRefresh}>Check connection</Button>
    </div>}
    <div className="chat-conversation" role="log" aria-live="polite" aria-label="Questions and answers">
      {exchanges.length === 0 && <div className="chat-welcome">
        <p>Start with a question</p>
        {(projectId ? PROJECT_EXAMPLES : EXAMPLES).map(example => (
          <button key={example} className="suggested-question" disabled={loading} onClick={() => { setQuestion(example); setSource('suggested'); input.current?.focus(); }}>
            {example}<span aria-hidden="true">↗</span>
          </button>
        ))}
      </div>}
      {exchanges.map((exchange, index) => <div className="exchange" key={index}>
        <p className="user-question"><span className="sr-only">You: </span>{exchange.question}</p>
        {exchange.response && <div className="assistant-answer">
          <span className="answer-label">PORTFOLIO ASSISTANT</span>
          <p className="answer-text">{exchange.response.answer}</p>
          {exchange.response.sources.map(source => <Link className="source-link" key={source.url} to={source.url}>Read the source: {source.title} ↗</Link>)}
          {exchange.response.status === 'unsupported' && <Tag>Outside this demo</Tag>}
          <Trace events={exchange.response.trace} />
        </div>}
        {exchange.error && <div className="chat-error">
          <Alert type="warning" title="Couldn't answer this question" description={exchange.error.message} showIcon />
          <Button size="small" type="text" disabled={loading} onClick={() => ask(exchange.question, exchange.source)}>Try again</Button>
          <Trace events={exchange.error.trace} />
        </div>}
      </div>)}
      {loading && <div className="chat-loading" role="status"><Spin size="small" /><span>Looking into it…</span></div>}
      <div ref={end} />
    </div>
    <form className="chat-form" onSubmit={event => { event.preventDefault(); void ask(question); }}>
      <label className="sr-only" htmlFor="project-question">{projectId ? 'Your question about this project' : "Your question about Binh's work"}</label>
      <Input.TextArea id="project-question" ref={input} value={question} maxLength={2000}
        autoSize={{ minRows: 2, maxRows: 5 }} placeholder={projectId ? 'Ask about this project…' : "Ask about Binh's work…"}
        onChange={event => { setQuestion(event.target.value); setSource('typed'); }}
        onKeyDown={event => {
          if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
            event.preventDefault(); void ask(question);
          }
        }} />
      <div className="composer-footer"><span>Enter to send · Shift + Enter for a new line</span>
        <Button type="primary" shape="circle" htmlType="submit" icon={<ArrowUpOutlined />} loading={loading}
          disabled={!question.trim()} aria-label="Send question" />
      </div>
    </form>
    <p className="chat-footnote">Earlier questions are not sent as context. Submitted questions, replies, IP and approximate country are saved for private owner review until deleted. Questions and replies, without IP, are also sent to Langfuse (EU) to monitor answer quality.</p>
  </section>;
}
