import { useCallback, useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";

export type Operation = {
  resource: string;
  target: string;
  before: Record<string, any> | null;
  after: Record<string, any> | null;
  assets?: {sha256: string; preview_url: string; label: string}[];
};
export type Proposal = {
  id: string;
  conversation_id: string;
  revision: number;
  status: string;
  digest: string;
  expires_at: number;
  operations: Operation[];
  messages?: ChatMessage[];
  effects?: {
    id: string;
    resource: string;
    status: string;
    result: {message?: string; url?: string; assets?: {url: string; sha256: string}[]};
  }[];
  result?: { changed?: { resource: string; target: string }[] };
};
export type ChatMessage = {
  role: "user" | "assistant";
  text: string;
  attachment?: { name: string; type: string; preview_url?: string };
};
const STORAGE = "portfolio-admin-workspace";
const welcome: ChatMessage = {
  role: "assistant",
  text: "What would you like to change? I can help with projects, your profile, dashboards, media and notifications. You can refine any draft here before approving it.",
};
const active = (p: Proposal | null) =>
  p && ["pending", "idle", "refining", "interrupted"].includes(p.status);
async function api(path: string, options?: RequestInit) {
  const response = await fetch("/api/admin/agent" + path, {
    credentials: "same-origin",
    ...options,
  });
  const data = await response.json();
  if (!response.ok)
    throw Object.assign(
      new Error(
        typeof data.detail === "string"
          ? data.detail
          : data.detail?.message || "The request could not be completed.",
      ),
      { data: data.detail, status: response.status },
    );
  return data;
}
const json = (value: unknown) => ({
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(value),
});

export function useAdminAgent() {
  const navigate = useNavigate();
  const location = useLocation();
  const [conversation, setConversation] = useState<string>(() =>
    crypto.randomUUID(),
  );
  const [proposal, setProposal] = useState<Proposal | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([welcome]);
  const [input, setInput] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const flight = useRef(false);
  const attachmentUrls = useRef(new Set<string>());
  useEffect(() => () => {
    attachmentUrls.current.forEach(url => URL.revokeObjectURL(url));
    attachmentUrls.current.clear();
  }, []);
  const [error, setError] = useState("");
  const [open, setOpen] = useState(true);
  const [wizardOpen, setWizardOpen] = useState(false);
  const mounted = useRef(true);
  const decisionKeys = useRef(new Map<string, string>());
  const remember = useCallback((p: Proposal) => {
    if (!mounted.current) return;
    setProposal(p);
    setConversation(p.conversation_id);
    sessionStorage.setItem(
      STORAGE,
      JSON.stringify({ id: p.id, conversation: p.conversation_id }),
    );
  }, []);
  const refresh = useCallback(
    async (id?: string) => {
      try {
        const p: Proposal = await api(
          id || proposal?.id
            ? "/proposals/" + encodeURIComponent(id || proposal!.id)
            : "/conversations/" + encodeURIComponent(conversation),
        );
        remember(p);
        if (p.messages?.length) setMessages([welcome, ...p.messages]);
        return p;
      } catch (e) {
        if (mounted.current) setError((e as Error).message);
      }
    },
    [proposal?.id, conversation, remember],
  );
  useEffect(() => {
    mounted.current = true;
    const saved = sessionStorage.getItem(STORAGE);
    if (saved) {
      try {
        const { id, conversation: savedConversation } = JSON.parse(saved);
        void api(
          id
            ? "/proposals/" + encodeURIComponent(id)
            : "/conversations/" + encodeURIComponent(savedConversation),
        )
          .then((p: Proposal) => {
            if (!mounted.current) return;
            remember(p);
            if (p.messages?.length) setMessages([welcome, ...p.messages]);
            if (p.operations.length && (active(p) || ["applying", "apply_failed"].includes(p.status))) setWizardOpen(true);
          })
          .catch(() => {
            sessionStorage.removeItem(STORAGE);
          });
      } catch {
        sessionStorage.removeItem(STORAGE);
      }
    }
    return () => {
      mounted.current = false;
    };
  }, [remember]);
  useEffect(() => {
    if (proposal?.status !== "refining" && !(proposal?.status === "applying" && proposal.effects?.some(e => ["queued", "running"].includes(e.status)))) return;
    const timer = window.setInterval(() => {
      void refresh().then(p => { if (p) notifyChanges(p); });
    }, 2500);
    return () => window.clearInterval(timer);
  }, [proposal?.status, refresh]);
  const notifyChanges = (p: Proposal) => {
    if (p.status !== "applied") return;
    window.dispatchEvent(
      new CustomEvent("portfolio:admin-updated", {
        detail: p.result?.changed || [],
      }),
    );
    if (p.result?.changed?.some((c) => c.resource.startsWith("project")))
      window.dispatchEvent(new CustomEvent("portfolio:projects-updated"));
  };
  const recover = async (e: any) => {
    if (e.data?.proposal) remember(e.data.proposal);
    else {
      const current = await refresh();
      if (current) {
        notifyChanges(current);
        if (
          current.operations.length &&
          (active(current) || current.id === proposal?.id)
        ) setWizardOpen(true);
      }
    }
    setError(
      e.message + (e.data?.trace_id ? ` Reference: ${e.data.trace_id}` : ""),
    );
  };
  const send = async () => {
    if (flight.current || !input.trim() || ["refining", "applying", "apply_failed"].includes(proposal?.status || ""))
      return;
    flight.current = true;
    setBusy(true);
    setError("");
    const command = input.trim();
    const sentFile = file;
    let preview: string | undefined;
    if (sentFile && /^image\/(png|jpeg|webp)$/.test(sentFile.type)) {
      preview = URL.createObjectURL(sentFile);
      attachmentUrls.current.add(preview);
    }
    const sentMessage: ChatMessage = {
      role: "user", text: command,
      ...(sentFile ? { attachment: { name: sentFile.name, type: sentFile.type, preview_url: preview } } : {}),
    };
    setInput("");
    setFile(null);
    setMessages((m) => [...m, sentMessage]);
    sessionStorage.setItem(
      STORAGE,
      JSON.stringify({
        id: active(proposal) ? proposal!.id : undefined,
        conversation,
      }),
    );
    const payload = {
      command,
      conversation_id: conversation,
      proposal_id: active(proposal) ? proposal!.id : null,
      revision: active(proposal) ? proposal!.revision : null,
      page: location.pathname,
    };
    try {
      let response;
      if (sentFile) {
        const form = new FormData();
        form.append("payload", JSON.stringify(payload));
        form.append("file", sentFile);
        response = await api("/chat-upload", { method: "POST", body: form });
      } else
        response = await api("/chat", { method: "POST", ...json(payload) });
      if (!mounted.current) return;
      remember(response.proposal);
      setMessages((m) => [...m, { role: "assistant", text: response.answer }]);
      if (response.proposal.operations.length) {
        setWizardOpen(true);
        setOpen(true);
      }
      if (
        [
          "/admin/analytics",
          "/admin/projects",
          "/admin/profile",
          "/admin/diagrams",
          "/admin/monitoring",
          "/admin/observability",
        ].includes(response.navigate_to)
      )
        navigate(response.navigate_to);
    } catch (e) {
      if (mounted.current) {
        await recover(e);
        setInput(command);
        setFile(sentFile);
      }
    } finally {
      flight.current = false;
      if (mounted.current) setBusy(false);
    }
  };
  const decide = async (approve: boolean) => {
    if (!proposal || flight.current || proposal.status !== "pending") return;
    flight.current = true;
    setBusy(true);
    setError("");
    const action = approve ? "approve" : "reject";
    const key = `${proposal.id}:${proposal.revision}:${action}`;
    if (!decisionKeys.current.has(key))
      decisionKeys.current.set(key, crypto.randomUUID());
    try {
      const p: Proposal = await api(`/proposals/${proposal.id}/${action}`, {
        method: "POST",
        ...json({
          revision: proposal.revision,
          digest: proposal.digest,
          idempotency_key: decisionKeys.current.get(key),
        }),
      });
      if (!mounted.current) return;
      remember(p);
      notifyChanges(p);
      setMessages((m) => [
        ...m,
        {
          role: "assistant",
          text: approve
            ? p.status === "applied"
              ? "Approved changes have been saved. Review the operation outcomes below."
              : "Approval recorded. Changes are saved only after all approved images upload successfully. Review the operation outcomes below."
            : "Draft rejected. Live data was not changed.",
        },
      ]);
    } catch (e) {
      if (mounted.current) await recover(e);
    } finally {
      flight.current = false;
      if (mounted.current) setBusy(false);
    }
  };
  const edit = async (
    operation: Operation,
    changes: Record<string, unknown>,
  ) => {
    if (!proposal || flight.current) return false;
    flight.current = true;
    setBusy(true);
    setError("");
    try {
      const p: Proposal = await api(`/proposals/${proposal.id}`, {
        method: "PATCH",
        ...json({
          revision: proposal.revision,
          conversation_id: conversation,
          resource: operation.resource,
          target: operation.target,
          changes,
        }),
      });
      remember(p);
      setMessages((m) => [
        ...m,
        {
          role: "assistant",
          text: "Draft fields updated. Review this new revision before approving.",
        },
      ]);
      return true;
    } catch (e) {
      await recover(e);
      return false;
    } finally {
      flight.current = false;
      setBusy(false);
    }
  };
  const completeEffects = async () => {
    if (!proposal || flight.current) return;
    flight.current = true;
    setBusy(true);
    setError("");
    try {
      const p: Proposal = await api(`/proposals/${proposal.id}/complete-effects`, {method: "POST"});
      remember(p);
      notifyChanges(p);
      setMessages(m => [...m, {role: "assistant", text: p.status === "applied" ? "Approved operations completed. The affected page has refreshed." : "Changes have not been saved. Review the image upload outcome before retrying."}]);
    } catch (e) {
      await recover(e);
    } finally {
      flight.current = false;
      setBusy(false);
    }
  };
  const newDraft = () => {
    if (busy) return;
    setProposal(null);
    setWizardOpen(false);
    sessionStorage.removeItem(STORAGE);
  };
  return {
    proposal,
    messages,
    input,
    setInput,
    file,
    setFile,
    busy: busy || proposal?.status === "refining",
    error,
    setError,
    open,
    setOpen,
    wizardOpen,
    setWizardOpen,
    send,
    decide,
    edit,
    refresh,
    newDraft,
    completeEffects,
  };
}
export type AdminAgentState = ReturnType<typeof useAdminAgent>;
