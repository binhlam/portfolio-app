import { useEffect, useState } from "react";
import type { CSSProperties } from "react";
import { useResizableAdminChat, useAdminViewportHeight } from "./ResizableAdminChat";
import { Alert, Button, Input, Modal, Select, Tag } from "antd";
import { sanitizeArticleHtml } from "../../shared/api/articleHtml";
import { AdminCopilotPane } from "./AdminCopilotPane";
import { DashboardCanvas, type Dashboard } from "./AdminDashboard";
import type { AdminAgentState, Operation } from "./adminAgentState";

function comparableJson(value: unknown) {
  return JSON.stringify(value, (_key, item) =>
    item && typeof item === "object" && !Array.isArray(item)
      ? Object.fromEntries(Object.keys(item).sort().map((key) => [key, item[key]]))
      : item,
  );
}

function DraftResult({ operation }: { operation: Operation }) {
  const after = operation.after;
  const [stats, setStats] = useState<any>(null);
  useEffect(() => {
    if (operation.resource !== "dashboard" || !after) return;
    let alive = true;
    fetch(
      "/api/analytics/stats" +
        (after.path_filter
          ? "?path=" + encodeURIComponent(after.path_filter)
          : ""),
    )
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (alive) setStats(d);
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [operation]);
  if (!after)
    return (
      <Alert
        type="warning"
        title={`Delete dashboard “${operation.before?.title || operation.target}”`}
        description="The dashboard definition will be removed. Analytics history will be kept."
      />
    );
  if (operation.resource === "project")
    return (
      <article className="admin-draft-article">
        <div className="admin-draft-labels">
          <Tag>{after.project_type}</Tag>
          <Tag color={after.archive ? "default" : "green"}>
            {after.archive ? "Archived" : "Active"}
          </Tag>
          <Tag>{after.status}</Tag>
        </div>
        <p className="eyebrow">
          {after.year} · {after.context}
        </p>
        {after.thumbnail && <figure className="admin-draft-thumbnail">
          <img src={after.thumbnail} alt={`Thumbnail for ${after.title}`} />
          <figcaption>Project thumbnail</figcaption>
        </figure>}
        <h1>{after.title}</h1>
        <p className="case-summary">{after.summary}</p>
        <p>{after.technologies?.join(" · ")}</p>
        {after.body_html ? (
          <div
            dangerouslySetInnerHTML={{
              __html: sanitizeArticleHtml(after.body_html),
            }}
          />
        ) : (
          after.sections?.map((s: any, i: number) => (
            <section key={i}>
              <h2>{s.heading}</h2>
              {s.paragraphs.map((p: string, j: number) => (
                <p key={j}>{p}</p>
              ))}
            </section>
          ))
        )}
      </article>
    );
  if (operation.resource === "dashboard")
    return <DashboardCanvas dashboard={after as Dashboard} stats={stats} />;
  if (operation.resource === "profile")
    return (
      <article className="admin-profile-preview">
        {after.photo_base64 && <img src={after.photo_base64} alt="Profile" />}
        <h1>{after.name}</h1>
        <p className="case-summary">{after.title}</p>
        {after.body?.map((p: string, i: number) => (
          <p key={i}>{p}</p>
        ))}
        <dl>
          {["email", "phone", "linkedin", "github", "resume_url"]
            .filter((k) => after[k])
            .map((k) => (
              <div key={k}>
                <dt>{k.replace("_", " ")}</dt>
                <dd>{after[k]}</dd>
              </div>
            ))}
        </dl>
        {["experience", "education", "tech_stack"].map((k) => (
          <section key={k}>
            <h2>{k.replace("_", " ")}</h2>
            {after[k]?.map((item: any, i: number) => (
              <div className="admin-profile-entry" key={i}>
                {Object.entries(item).map(([key, v]) => (
                  <p key={key}>
                    <strong>{key}: </strong>
                    {Array.isArray(v) ? v.join(", ") : String(v ?? "")}
                  </p>
                ))}
              </div>
            ))}
          </section>
        ))}
      </article>
    );
  if (operation.resource === "project_order")
    return (
      <section>
        <h2>Proposed project order</h2>
        <p>
          {operation.target} · archived positions are preserved when hidden.
        </p>
        <ol>
          {after.ids?.map((id: string, i: number) => (
            <li key={id}>{after.titles?.[i] || id}</li>
          ))}
        </ol>
      </section>
    );
  if (operation.resource === "notification")
    return (
      <article>
        <Tag>SNS notification preview</Tag>
        <h2>{after.subject}</h2>
        <p className="admin-preserve-lines">{after.message}</p>
      </article>
    );
  if (operation.resource === "media")
    return (
      <figure>
        <img
          className="admin-media-preview"
          src={`data:${after.mime_type};base64,${after.data_base64}`}
          alt={after.filename}
        />
        <figcaption>{after.filename} · image preview</figcaption>
      </figure>
    );
  return null;
}

function DraftFields({
  operation,
  agent,
  onDirty,
}: {
  operation: Operation;
  agent: AdminAgentState;
  onDirty: (dirty: boolean) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [fields, setFields] = useState<Record<string, string>>({});
  const names =
    operation.resource === "project"
      ? ["title", "summary", "year", "context", "status"]
      : operation.resource === "profile"
        ? ["name", "title", "email", "phone"]
        : operation.resource === "dashboard"
          ? ["title", "description"]
          : [];
  useEffect(() => {
    setEditing(false);
    onDirty(false);
  }, [agent.proposal?.revision, operation.target]);
  const changed = Object.keys(operation.after || {}).filter(
    (k) =>
      !["id", "revision", "data_base64"].includes(k) &&
      comparableJson(operation.before?.[k]) !==
        comparableJson(operation.after?.[k]),
  );
  return (
    <aside className="admin-draft-details">
      <h3>Review details</h3>
      <p>
        <strong>
          {!operation.after ? "Delete" : operation.before ? "Update" : "Create"}{" "}
          {operation.resource.replace("_", " ")}
        </strong>
      </p>
      <p>{operation.target}</p>
      {operation.after && <p>Changed fields</p>}
      <div className="admin-field-tags">
        {changed.map((k) => (
          <Tag key={k}>{k.replaceAll("_", " ")}</Tag>
        ))}
      </div>
      {!editing && operation.after && names.length > 0 && (
        <Button
          onClick={() => {
            setFields(
              Object.fromEntries(
                names.map((k) => [k, operation.after?.[k] || ""]),
              ),
            );
            setEditing(true);
            onDirty(true);
          }}
        >
          Edit draft fields
        </Button>
      )}
      {editing && (
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            const changes = Object.fromEntries(
              names
                .filter((k) => fields[k] !== String(operation.after?.[k] || ""))
                .map((k) => [k, fields[k]]),
            );
            if (
              !Object.keys(changes).length ||
              (await agent.edit(operation, changes))
            ) {
              setEditing(false);
              onDirty(false);
            }
          }}
        >
          {names.map((k) => (
            <label key={k}>
              {k.replace("_", " ")}
              {k === "status" ? (
                <Select
                  aria-label="Draft status"
                  value={fields[k]}
                  onChange={(v) => setFields((f) => ({ ...f, [k]: v }))}
                  options={[
                    { value: "draft", label: "Draft" },
                    { value: "published", label: "Published" },
                  ]}
                />
              ) : (
                <Input.TextArea
                  aria-label={`Draft ${k}`}
                  value={fields[k]}
                  onChange={(e) =>
                    setFields((f) => ({ ...f, [k]: e.target.value }))
                  }
                  autoSize={{ minRows: 1, maxRows: 4 }}
                />
              )}
            </label>
          ))}
          <Button type="primary" htmlType="submit" disabled={agent.busy}>
            Update draft
          </Button>
          <Button
            disabled={agent.busy}
            onClick={() => {
              setEditing(false);
              onDirty(false);
            }}
          >
            Cancel edits
          </Button>
        </form>
      )}
      <p className="admin-review-help">
        Keep chatting to refine the result. Approve saves this revision. Reject
        leaves live data unchanged.
      </p>
    </aside>
  );
}

export function AdminProjectWizard({ agent }: { agent: AdminAgentState }) {
  const [index, setIndex] = useState(0);
  const [mobileView, setMobileView] = useState('preview');
  const split = useResizableAdminChat('portfolio-admin-wizard-chat-width', () => 440);
  const viewportHeight = useAdminViewportHeight();
  useEffect(() => { setMobileView('preview'); }, [agent.proposal?.id]);
  const [dirty, setDirty] = useState(false);
  const proposal = agent.proposal;
  useEffect(() => {
    setIndex((i) =>
      Math.min(i, Math.max(0, (proposal?.operations.length || 1) - 1)),
    );
    setDirty(false);
  }, [proposal?.revision]);
  useEffect(() => { if (proposal?.status !== 'pending') setMobileView(view => view === 'details' ? 'preview' : view); }, [proposal?.status]);
  if (!proposal) return null;
  const operation = proposal.operations[index];
  const pending = proposal.status === "pending";
  return (
    <Modal
      open={agent.wizardOpen}
      onCancel={() => {
        if (!agent.busy && !dirty) agent.setWizardOpen(false);
      }}
      footer={null}
      closable={false}
      width="calc(100vw - 32px)"
      className="admin-review-modal"
      style={{ top: 16, maxWidth: 1840 }}
      maskClosable={false}
      title={<span className="sr-only">Review draft</span>}
      styles={{ header: { margin: 0, padding: 0, height: 0 } }}
      destroyOnHidden={false}
    >
      <div ref={split.containerRef} className="admin-review-workspace" aria-label="Review admin draft"
        data-mobile-view={mobileView}
        style={{ ...split.style, '--admin-viewport-height': `${viewportHeight}px` } as CSSProperties}>
          <header className="admin-review-header">
            <div>
              <span className="admin-review-eyebrow">ADMIN WORKSPACE</span>
              <h2 id="admin-review-heading">
                {proposal.status === "applied"
                  ? "Changes saved"
                  : proposal.status === "rejected"
                    ? "Draft rejected"
                    : proposal.status === "applying"
                      ? "Uploading approved images"
                      : proposal.status === "apply_failed"
                        ? "Image upload needs attention"
                        : "Review draft"}
              </h2>
            </div>
            <div className="admin-review-buttons">
              <Tag>
                Revision {proposal.revision} · {proposal.status}
              </Tag>
              {pending ? (
                <>
                  <Button
                    danger
                    disabled={agent.busy || dirty}
                    onClick={() => void agent.decide(false)}
                  >
                    Reject
                  </Button>
                  <Button
                    type="primary"
                    disabled={agent.busy || dirty}
                    onClick={() => void agent.decide(true)}
                  >
                    Approve changes
                  </Button>
                </>
              ) : ["applied", "rejected", "expired", "apply_failed"].includes(
                  proposal.status,
                ) ? (
                <Button onClick={agent.newDraft}>Done</Button>
              ) : (
                <Button onClick={() => void agent.refresh()}>
                  Refresh status
                </Button>
              )}
              <Button
                aria-label="Close review"
                disabled={agent.busy || dirty}
                onClick={() => agent.setWizardOpen(false)}
              >
                Close
              </Button>
            </div>
          </header>
          <nav className="admin-review-mobile-views" aria-label="Review workspace view">
            {[['preview', 'Draft'], ['details', 'Details'], ['chat', 'Chat']].map(([view, label]) =>
              <Button key={view} aria-pressed={mobileView === view} disabled={(dirty && view !== 'details') || (view === 'details' && (!operation || !pending))}
                type={mobileView === view ? 'primary' : 'default'} onClick={() => setMobileView(view)}>{label}</Button>)}
          </nav>
        <section className="admin-review-main">
          {dirty && (
            <Alert
              type="info"
              title="Update or cancel your field edits before approving or continuing in chat."
            />
          )}
          {!!operation?.assets?.length && pending && <Alert type="info" title={`${operation.assets.length} image(s) will upload after approval. Changes are saved only after every image upload succeeds.`} />}
          {proposal.effects?.some((e) => ["document_post", "profile_photo"].includes(e.resource) && ["failed", "unknown"].includes(e.status)) && <Button disabled={agent.busy} onClick={() => void agent.completeEffects()}>Retry approved image upload</Button>}
          {proposal.effects?.some((e) => e.status === "queued") && (
            <Button
              disabled={agent.busy}
              onClick={() => void agent.completeEffects()}
            >
              Complete queued approved operations
            </Button>
          )}
          {proposal.effects?.map((effect) => (
            <Alert
              key={effect.id}
              type={
                ["uploaded", "published"].includes(effect.status)
                  ? "success"
                  : "warning"
              }
              title={`${({document_post: "Project images", profile_photo: "Profile photo", media: "Image upload", notification: "Notification"} as Record<string, string>)[effect.resource] || "Approved operation"} · ${effect.status.replaceAll("_", " ")}`}
              description={
                <div className="admin-effect-outcome">
                  <p>{effect.result.message}</p>
                  {effect.result.assets?.map((asset, i) => <a key={asset.sha256} href={asset.url} target="_blank" rel="noreferrer">Open image {i + 1}</a>)}
                  {effect.result.url && (
                    <a
                      href={effect.result.url}
                      target="_blank"
                      rel="noreferrer"
                    >
                      Open uploaded asset
                    </a>
                  )}
                </div>
              }
            />
          ))}
          {proposal.operations.length > 1 && (
            <div
              className="admin-operation-tabs"
              role="tablist"
              aria-label="Proposed changes"
            >
              {proposal.operations.map((op, i) => (
                <Button
                  key={op.resource + op.target}
                  role="tab"
                  aria-selected={index === i}
                  disabled={dirty}
                  type={index === i ? "primary" : "default"}
                  onClick={() => setIndex(i)}
                >
                  {op.after?.title || op.after?.name || op.after?.subject || op.after?.filename || op.before?.title || (op.resource === "project_order" ? "Project order" : op.target)}
                </Button>
              ))}
            </div>
          )}
          <div className="admin-review-canvas">
            <div className="admin-draft-result">
              {operation ? (
                <DraftResult operation={operation} />
              ) : (
                <p>
                  No proposed changes. Continue the conversation to prepare a
                  draft.
                </p>
              )}
            </div>
            {operation && pending && (
              <DraftFields
                operation={operation}
                agent={agent}
                onDirty={setDirty}
              />
            )}
          </div>
        </section>
        <div className="admin-chat-resizer admin-review-resizer" {...split.handle} aria-controls="wizard-agent-chat"><span /></div>
        <div className="admin-review-chat" id="wizard-agent-chat">
          <AdminCopilotPane
            agent={agent}
            disabled={dirty}
            inWizard
          />
        </div>
      </div>
    </Modal>
  );
}
