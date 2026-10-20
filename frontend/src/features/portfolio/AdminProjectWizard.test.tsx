import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { AdminProjectWizard } from "./AdminProjectWizard";
import type { AdminAgentState } from "./adminAgentState";
const agent = (
  resource: string,
  after: Record<string, unknown>,
): AdminAgentState => ({
  proposal: {
    id: "p",
    conversation_id: "c",
    revision: 2,
    digest: "a".repeat(64),
    expires_at: 9999999999,
    status: "pending",
    operations: [{ resource, target: "main", before: null, after }],
  },
  messages: [],
  input: "",
  setInput: vi.fn(),
  file: null,
  setFile: vi.fn(),
  busy: false,
  error: "",
  setError: vi.fn(),
  open: true,
  setOpen: vi.fn(),
  wizardOpen: true,
  setWizardOpen: vi.fn(),
  send: vi.fn(),
  decide: vi.fn(),
  edit: vi.fn(),
  refresh: vi.fn(),
  newDraft: vi.fn(),
  completeEffects: vi.fn(),
});
it("renders an article result and strips executable HTML from preview", async () => {
  render(
    <AdminProjectWizard
      agent={agent("project", {
        title: "Article preview",
        year: "2024",
        context: "Team project",
        body_html:
          '<p>Visible content</p><img src="x" onerror="alert(1)"><script>bad()</script>',
      })}
    />,
  );
  await waitFor(() =>
    expect(screen.getByText("Visible content")).toBeVisible(),
  );
  expect(document.querySelector(".admin-draft-result script")).toBeNull();
  expect(document.querySelector(".admin-draft-result img")).not.toHaveAttribute(
    "onerror",
  );
});
it("shows profile candidate, including preserved experience", async () => {
  render(
    <AdminProjectWizard
      agent={agent("profile", {
        name: "Thai Binh Lam",
        title: "Revised profile",
        body: ["About text"],
        experience: [{ company: "Existing company" }],
        education: [],
        tech_stack: [],
      })}
    />,
  );
  await waitFor(() =>
    expect(
      screen.getByRole("heading", { name: "Thai Binh Lam" }),
    ).toBeVisible(),
  );
  expect(screen.getByText("Existing company")).toBeVisible();
});
it("shows notification content before approval", async () => {
  render(
    <AdminProjectWizard
      agent={agent("notification", {
        subject: "Requested notice",
        message: "Exact notification body",
      })}
    />,
  );
  await waitFor(() =>
    expect(
      screen.getByRole("heading", { name: "Requested notice" }),
    ).toBeVisible(),
  );
  expect(screen.getByText("Exact notification body")).toBeVisible();
});

it("does not report unchanged nested fields when database object key order differs", async () => {
  const state = agent("project", {title: "Updated title", sections: [{paragraphs: ["Same content"], heading: "Same heading"}]});
  state.proposal!.operations[0].before = {title: "Original title", sections: [{heading: "Same heading", paragraphs: ["Same content"]}]};
  render(<AdminProjectWizard agent={state} />);
  await waitFor(() => expect(screen.getByText("Changed fields")).toBeVisible());
  expect(screen.queryByText("sections", {exact: true})).not.toBeInTheDocument();
  expect(screen.getByRole("dialog")).toHaveAccessibleName("Review draft");
});


it("identifies dashboard deletion and keeps the original title visible for review", async () => {
  const state = agent("dashboard", {});
  state.proposal!.operations[0].before = {title: "Existing dashboard"};
  state.proposal!.operations[0].after = null;
  render(<AdminProjectWizard agent={state} />);
  await waitFor(() => expect(screen.getByText("Delete dashboard", {exact: true})).toBeVisible());
  expect(screen.getByText('Delete dashboard “Existing dashboard”', {exact: true})).toBeVisible();
  expect(screen.queryByText("Changed fields", {exact: true})).not.toBeInTheDocument();
  expect(screen.queryByRole("button", {name: "Edit draft fields"})).not.toBeInTheDocument();
});


it("previews pinned document images and explains when the article will be saved", async () => {
  const url = "/api/admin/agent/proposals/p/images/" + "a".repeat(64);
  const state = agent("project", {title: "Document article", body_html: `<p>Source text</p><img src="${url}" alt="Source diagram">`});
  state.proposal!.operations[0].assets = [{sha256: "a".repeat(64), preview_url: url, label: "Source diagram"}];
  render(<AdminProjectWizard agent={state} />);
  await waitFor(() => expect(screen.getByText(/1 image/)).toBeVisible());
  expect(screen.getByRole("img", {name: "Source diagram"})).toHaveAttribute("src", url);
  expect(screen.getByRole("button", {name: "Approve changes"})).toBeEnabled();
});

it("does not claim an article was saved after an image upload failure and permits explicit retry", async () => {
  const state = agent("project", {title: "Document article", body_html: "<p>Still private</p>"});
  state.proposal!.status = "apply_failed";
  state.proposal!.effects = [{id: "effect", resource: "document_post", status: "failed", result: {message: "AWS credentials are not configured. The article has not been saved."}}];
  render(<AdminProjectWizard agent={state} />);
  await waitFor(() => expect(screen.getByRole("heading", {name: "Image upload needs attention"})).toBeVisible());
  expect(screen.queryByRole("heading", {name: "Changes saved"})).not.toBeInTheDocument();
  expect(screen.queryByRole("button", {name: "Approve changes"})).not.toBeInTheDocument();
  expect(screen.getByRole("textbox", {name: "Message Admin Agent"})).toBeDisabled();
  fireEvent.click(screen.getByRole("button", {name: "Retry approved image upload"}));
  expect(state.completeEffects).toHaveBeenCalledOnce();
});

it("shows meaningful names for notification and dashboard-deletion tabs", async () => {
  const state = agent("dashboard", {});
  state.proposal!.operations = [{resource: "dashboard", target: "dashboard-id", before: {title: "QA Dashboard"}, after: null}, {resource: "notification", target: "internal-uuid", before: null, after: {subject: "Requested notice", message: "Exact body"}}];
  render(<AdminProjectWizard agent={state} />);
  await waitFor(() => expect(screen.getByRole("tab", {name: "QA Dashboard"})).toBeVisible());
  fireEvent.click(screen.getByRole("tab", {name: "Requested notice"}));
  expect(screen.getByRole("heading", {name: "Requested notice"})).toBeVisible();
  expect(screen.queryByRole("tab", {name: "internal-uuid"})).not.toBeInTheDocument();
});


it('switches narrow-screen review views while retaining the same draft and decision controls', async () => {
  const state = agent('project', { title: 'Mobile draft', summary: 'Source', status: 'draft', body_html: '<p>Full article</p>' });
  render(<AdminProjectWizard agent={state} />);
  const workspace = screen.getByLabelText('Review admin draft');
  fireEvent.click(screen.getByRole('button', { name: 'Chat', exact: true }));
  expect(workspace).toHaveAttribute('data-mobile-view', 'chat');
  expect(screen.getByRole('button', { name: 'Approve changes' })).toBeEnabled();
  fireEvent.click(screen.getByRole('button', { name: 'Details', exact: true }));
  fireEvent.click(screen.getByRole('button', { name: 'Edit draft fields' }));
  expect(screen.getByRole('button', { name: 'Approve changes' })).toBeDisabled();
  expect(screen.getByRole('button', { name: 'Chat', exact: true })).toBeDisabled();
  fireEvent.click(screen.getByRole('button', { name: 'Cancel edits' }));
  fireEvent.click(screen.getByRole('button', { name: 'Draft', exact: true }));
  expect(workspace).toHaveAttribute('data-mobile-view', 'preview');
  expect(state.decide).not.toHaveBeenCalled();
});

it("previews the proposed thumbnail before approval", async () => {
  render(<AdminProjectWizard agent={agent("project", {title: "Thumbnail review", thumbnail: "/api/admin/agent/proposals/p/images/abc", body_html: "<p>Unchanged article</p>"})} />);
  expect(await screen.findByRole("img", {name: "Thumbnail for Thumbnail review"})).toHaveAttribute("src", "/api/admin/agent/proposals/p/images/abc");
});
