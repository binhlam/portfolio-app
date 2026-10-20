import { useEffect, useRef } from "react";
import { Alert, Button, Input } from "antd";
import {
  CloseOutlined,
  PaperClipOutlined,
  SendOutlined,
  RobotOutlined,
} from "@ant-design/icons";
import { AdminMessage } from "./AdminMessage";
import type { AdminAgentState } from "./adminAgentState";

export function AdminCopilotPane({
  agent,
  inWizard = false,
  disabled = false,
}: {
  agent: AdminAgentState;
  inWizard?: boolean;
  disabled?: boolean;
}) {
  const controlsLocked = agent.busy || disabled;
  const locked = controlsLocked || ["applying", "apply_failed"].includes(agent.proposal?.status || "");
  const end = useRef<HTMLDivElement>(null);
  const upload = useRef<HTMLInputElement>(null);
  useEffect(() => {
    end.current?.scrollIntoView({
      block: "nearest",
      behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth",
    });
  }, [agent.messages, agent.busy]);
  return (
    <section className="admin-chat" aria-label="Admin Agent conversation">
      <header className="admin-chat-header">
        <div>
          <RobotOutlined />
          <strong>Admin Agent</strong>
          <span>Prepare · Review · Approve</span>
        </div>
        <Button
          type="text"
          aria-label={
            inWizard ? "Close review and keep draft" : "Minimize Admin Agent"
          }
          icon={<CloseOutlined />}
          disabled={controlsLocked}
          onClick={() =>
            inWizard ? agent.setWizardOpen(false) : agent.setOpen(false)
          }
        />
      </header>
      <div className="admin-chat-messages" role="log" aria-live="polite" aria-busy={agent.busy}>
        {agent.messages.map((m, i) => (
          <div key={i} className={`admin-message admin-message--${m.role}${i === agent.messages.length - 1 ? " admin-message--latest" : ""}`}>
            {m.attachment && <div className="admin-message-attachment" aria-label={`Attached file: ${m.attachment.name}`}>
              {m.attachment.preview_url ? <img src={m.attachment.preview_url} alt={m.attachment.name} onLoad={() => end.current?.scrollIntoView({ block: "nearest" })} /> : <PaperClipOutlined aria-hidden="true" />}
              <span>{m.attachment.name}</span>
            </div>}
            {m.role === "assistant" ? <AdminMessage text={m.text} /> : m.text}
          </div>
        ))}
        {agent.busy && (
          <p className="admin-chat-working" role="status">
            <span className="admin-working-dots" aria-hidden="true"><i /><i /><i /></span>
            Preparing your request…
          </p>
        )}
        <div ref={end} />
      </div>
      {agent.error && (
        <Alert
          type="error"
          title="Request needs attention"
          description={
            <>
              {agent.error}
              <Button size="small" onClick={() => void agent.refresh()}>
                Refresh draft status
              </Button>
            </>
          }
        />
      )}
      {["pending", "applying", "apply_failed"].includes(agent.proposal?.status || "") && !inWizard && (
        <Button
          className="admin-review-link"
          onClick={() => agent.setWizardOpen(true)}
        >
          {agent.proposal?.status === "pending" ? "Review draft" : "Review approved images"} · revision {agent.proposal?.revision}
        </Button>
      )}
      <form
        className="admin-chat-composer"
        onSubmit={(e) => {
          e.preventDefault();
          void agent.send();
        }}
      >
        {agent.file && (
          <div className="admin-attachment">
            {agent.file.name}
            <Button
              type="text"
              size="small"
              aria-label="Remove attachment"
              disabled={locked}
              onClick={() => agent.setFile(null)}
            >
              ×
            </Button>
          </div>
        )}
        <label
          className="sr-only"
          htmlFor={inWizard ? "wizard-chat-input" : "admin-chat-input"}
        >
          Message Admin Agent
        </label>
        <Input.TextArea
          id={inWizard ? "wizard-chat-input" : "admin-chat-input"}
          value={agent.input}
          onChange={(e) => agent.setInput(e.target.value)}
          placeholder={
            inWizard
              ? "Tell me what to change in this draft…"
              : "Ask about your admin workspace…"
          }
          autoSize={{ minRows: 2, maxRows: 6 }}
          disabled={locked}
          onKeyDown={(e) => {
            if (
              e.key === "Enter" &&
              !e.shiftKey &&
              !e.nativeEvent.isComposing
            ) {
              e.preventDefault();
              void agent.send();
            }
          }}
        />
        <div className="admin-composer-actions">
          <input
            hidden
            ref={upload}
            type="file"
            accept=".pdf,.docx,.xlsx,.csv,.txt,.md,.png,.jpg,.jpeg,.webp"
            onChange={(e) => {
              agent.setFile(e.target.files?.[0] || null);
              e.target.value = "";
            }}
          />
          <Button
            type="text"
            icon={<PaperClipOutlined />}
            aria-label="Attach a document or image"
            disabled={locked}
            onClick={() => upload.current?.click()}
          />
          <span>Changes need your approval</span>
          <Button
            htmlType="submit"
            type="primary"
            aria-label="Send message"
            icon={<SendOutlined />}
            disabled={locked || !agent.input.trim()}
          />
        </div>
      </form>
    </section>
  );
}
