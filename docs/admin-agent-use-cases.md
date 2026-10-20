# Admin Agent: supported use cases and MCP coverage

Updated 20 October 2026. Implementation branch: `fix/admin-thumbnail-attachments`.
This is the implemented contract for the current application menus, not a claim to support every possible AWS/Grafana operation. The public MCP endpoint remains read-only; these tools are private to the authenticated Admin Agent. Natural-language tool selection is probabilistic; server validation and explicit human approval are mandatory regardless of the model's reply.

## Inventory by menu

| Menu | Administrator requests supported | MCP functions | Boundary |
| --- | --- | --- | --- |
| Project Management | Find a post by title, ID, content or technology; filter category, draft/published and archive state; read full candidate; create from supplied text or PDF/DOCX; preserve embedded figures; edit title, summary, year, context, category, technologies, contributions, evidence, limitations, HTML/sections; publish/unpublish; archive/restore; reorder; change or clear thumbnail | `search_admin_resources`, `get_project`, `create_project`, `update_project`, `prepare_project_thumbnail`, `reorder_projects` | Creates default to draft. Approval is separate from publication. Existing IDs cannot be renamed/overwritten. Permanent deletion is intentionally unavailable. |
| Account Profile | Read; change name, title, about paragraphs, email, phone, LinkedIn, GitHub, resume URL; replace/clear photo; add/edit/remove/reorder experience (period/company/role/location), education (period/degree/institution/location/details/achievement), skills (category/items); use evidenced CV/document information | `read_admin_page`, `update_account_profile`, `edit_profile_entry`, `prepare_profile_photo` | Read candidate before modifying lists; entry-level tools preserve unrelated entries. Profile changes do not change Google sign-in identity or admin permissions. |
| Dashboard | Inspect visitor totals, unique visitors, trends, country and post statistics; filter by exact page path; find/read/create/update/delete internal dashboards; change title/description/filter; add/edit/remove/reorder widgets and their titles, supported metrics/charts/widths | `read_analytics`, `search_admin_resources`, `read_admin_page`, `create_dashboard`, `update_dashboard`, `delete_dashboard`, `edit_dashboard_widget` | Deletes only dashboard definitions. No arbitrary SQL or deletion of analytics history. At least one widget, compatible metric/chart and unique widget IDs are required. |
| Diagram Library | Find actual diagrams by project/title/kind; inspect catalog/source/image links; attach a catalog diagram to an article or use it as thumbnail; prepare a standalone diagram image upload | `search_admin_resources`, `read_admin_page`, `use_diagram_in_project`, `prepare_media_upload` | Catalogs/PlantUML sources remain repository-managed. No runtime write/delete/render of arbitrary source files. Existing uploaded diagrams can also be used in article HTML. |
| System Monitoring | Inspect configured Grafana link, media mode and safe provider-configuration flags; check actual application database connectivity; explain configured versus verified external services | `inspect_system_monitoring`, `read_admin_page`, `navigate_admin_page` | Per user choice, Grafana API is **not connected**. No live Grafana metric queries, dashboard/alert edits, AWS mutations, container restarts or `.env` editing. Configuration booleans do not prove provider credentials or quota work. |
| All menus / conversation | Discover available functions/fields; navigate among all five menus; refine or remove proposed changes; close/reopen/recover review; inspect successful standalone-upload receipts from the same conversation; prepare an explicitly requested SNS message | `describe_admin_capabilities`, `navigate_admin_page`, `remove_draft_change`, `read_uploaded_media`, `send_admin_alert` | Navigation/read happens immediately. Mutations require wizard approval; no model-callable approve/execute/sign-out tool. SNS publish receipt does not prove email delivery. |

`describe_admin_capabilities` exposes this inventory plus the actual editable ProjectPatch/ProfilePatch/DashboardInput field names. `search_admin_resources` is bounded, overlays draft state and omits raw image bytes; use `get_project` to retrieve the complete article. Diagram search supplies the exact catalog path required by the reuse function.

## Attached image → thumbnail/profile photo

1. Validate PNG/JPEG/WebP bytes (maximum 5 MB / 20 megapixels) and close the transient multipart upload.
2. The server pins the bytes to a private, owner-authenticated preview. The model receives metadata/preview identifiers, not base64 bytes or authority to approve.
3. `prepare_project_thumbnail` stages the exact selected post and image together; `prepare_profile_photo` stages the current profile and image together. No live record or S3 object changes during preparation.
4. The wizard renders the actual proposed thumbnail/photo. Continue chatting to revise text, contacts or lists, or attach a replacement image. Unreferenced replaced images are dropped from the candidate assets.
5. Reject causes no upload/live change. Approve records the exact revision/digest, then uploads immutable images (`review-<sha>.<ext>` for attached PNG/JPEG/WebP; `document-<sha>.png` for document figures), checks digest metadata, and saves only after upload success and a second live-snapshot check.
6. S3 mode requires HTTPS `CDN_BASE_URL`; stored thumbnail/profile URLs use that configured CDN, never a temporary preview or raw S3 fallback. Repository mode remains available for local fixtures/development.
7. Missing credentials, rejected/uncertain uploads and concurrent edits leave live content unchanged. Explicit retry reuses the approved bytes and digest, without duplicate uploads when storage already has the matching object. An image uploaded before a later database conflict may remain as an orphan; automatic orphan deletion is not implemented.

Reviewed attachments use a distinct object-name namespace so legacy standalone objects without digest metadata are neither overwritten nor mistaken for verified review uploads.

A standalone upload without a requested post/profile edit still uses `prepare_media_upload`. Successful receipts are visible through `read_uploaded_media` only in the same authenticated conversation, allowing an explicit later edit without inventing an uploaded URL. A thumbnail-only approval preserves article HTML, sections, status and order. Profile photo URLs use the existing `photo_base64` column for compatibility; the value can be a CDN URL, while existing manual data-URL photos continue to work. No schema migration is needed.

## Chat attachment behavior

Send/Enter captures the file and command, immediately clears the composer, and displays an attachment card in the submitted user message while the request runs. Images use local object URLs for an immediate preview; those URLs are revoked when the workspace unmounts. Document cards show the filename. The request uses the captured file, not mutable composer state. Duplicate sends are blocked during flight. A failed request restores the command/file for retry. The server persists filename/type and, for pinned image reviews, a private preview URL so reload recovery retains the attachment card. Full document source files are not stored in Git or the conversation.

Scrolling and a subtle working indicator respect reduced-motion preferences. Responses remain formatted Markdown; this change does not implement token-by-token model streaming. Mobile review uses Draft/Details/Chat views; desktop keeps preview and chat side by side.

## Verification checklist

- Every menu appears in capability discovery; every advertised function exists in the private FastMCP server.
- Project/profile image tests cover PNG/JPEG/WebP, private previews, no writes before approval, exact CDN persistence, duplicate approval, reject, stale review, replacement image, text/list refinements, credentials failure, explicit retry and missing CDN configuration.
- Profile field coverage includes every scalar/contact field, experience, education/achievement, skills and image. Entry-level list operations preserve unrelated fields.
- Dashboard tests cover create/update/delete plus targeted widget add/update/move and schema validation; analytics reads remain read-only.
- Diagram reuse resolves a real manifest asset; monitoring reports database reachability and explicitly unconnected Grafana.
- Browser tests cover attachment transfer during a pending request, actual rendered private images, chat refinements, approval, profile form refresh, reload/reject and phone/desktop widths. Existing responsive/navigation/order/recovery regressions remain in the suite.
- Provider fixtures use synthetic images and disposable PostgreSQL. Opt-in live Gemini tests exercise natural-language image selection/refinement, reject the results and never upload to real S3. Real production/Grafana/S3 verification is a separate deployment step.

See `admin-agent-coverage-verification.md` for the exact results of this revision.
