# Admin review workspace — implementation and verification

Baseline implemented on `feat/admin-ai-agent`, 19 October 2026; attachment and all-menu MCP coverage revised on branch `fix/admin-thumbnail-attachments`, 20 October 2026. This document describes the current code. The original architectural proposal remains historical context; its immediate-execution behavior is superseded by the explicit review boundary below.

## User-visible behavior

The admin area has one admin sidebar. The public About/Projects navigation and public portfolio chatbot do not appear on admin or login routes. The Portfolio wordmark returns to the public site. Admin Agent opens on entry, can be minimized into one small launcher, and preserves the conversation and unsent message while navigating between admin pages.

Any prepared mutation opens a large review workspace: the projected result occupies the main canvas, details appear beside it, and the same conversation remains on the right. At widths up to 900 CSS pixels, Draft, Details and Chat select one review view at a time, with the decision header retained. The canvas renders the actual article, profile, dashboard, order, image or notification candidate, rather than a workflow graph. The underlying page stays mounted beneath the modal focus boundary.

Continue chatting to revise the candidate as many times as needed. Article/profile/dashboard fields also have an explicit draft-field editor. Unsaved field edits disable approval and further chat until updated or cancelled. Closing the review keeps the pending draft. Reject persists a decision but changes no live content. Approve applies the exact displayed revision and refreshes the affected pages without losing the conversation.

Project Management hides archived records by default. **Show archived posts** includes both archived and active records; publication status is independent. Reordering the visible records preserves hidden archived positions and sends the complete category order to the server.

## Backend capabilities

All tools are registered on a private FastMCP server, discovered and invoked with an in-process FastMCP client. The public `/mcp` server remains read-only. There is no model-callable approval or execution tool.

| Area | Tools / behavior |
| --- | --- |
| Projects | Read/search through the project list and `get_project`; `create_project`, `update_project`, `reorder_projects`. Updates include title/content/metadata, publication, archive and restore. Create is insert-only. |
| Account Profile | `read_admin_page(profile)` and `update_account_profile`; preserve unmentioned biography, work, education and contact fields. Sign-in permissions are not editable by this tool. |
| Dashboards | Read definitions and analytics; `create_dashboard`, `update_dashboard`, `delete_dashboard`. Supported metrics: total views, unique visitors, daily views, per-post views and countries. Supported displays: stat, line, bar and table, ordered half/full-width widgets and optional exact page filter. Deleting a dashboard retains analytics history. |
| Navigation | `navigate_admin_page` accepts only dashboard, projects, profile, diagrams and monitoring. Navigation changes no data and retains the pending review. |
| Diagram Library / Monitoring | Inspect the existing private diagram catalogs and monitoring configuration; navigate to their admin pages and open the existing library/Grafana. |
| Media | `prepare_media_upload` stages validated PNG/JPEG/WebP attachment bytes. Approval uploads the exact pinned bytes under an immutable digest filename. Requested thumbnail/profile-photo changes use `prepare_project_thumbnail` / `prepare_profile_photo` to pin the image and target in one review; upload and CDN persistence occur only after approval. Only explicit standalone uploads remain separate, and `read_uploaded_media` supplies their real receipts to later conversation turns. Embedded PDF/Word figures are pinned to the article review and upload as part of that approved document operation. Arbitrary remote URL fetching is intentionally unavailable. |
| Notifications | `send_admin_alert` prepares the exact subject/message for review. Publication happens only after approval. Missing configuration, published receipt and ambiguous provider failure remain distinct outcomes. |
| Refinement | Update the same candidate or `remove_draft_change`; both invalidate the previous review revision. |

External Grafana dashboard authoring and arbitrary diagram-source editing are not implemented. The requested dashboard creation/editing applies to the portfolio's own admin analytics dashboards. The current diagram library supports catalog search, inspected source links, reuse in articles/thumbnails and reviewed image uploads. See [the full menu/use-case matrix](admin-agent-use-cases.md) for all editable fields, search, targeted profile/widget functions and monitoring limits.

## Approval and persistence contract

`admin_conversations` and `admin_proposals` contain private review state. They are separate from live `projects`, `about_profile`, and `admin_dashboards`. Staging or revising a draft does not write live content, upload to S3, or publish SNS messages.

Every proposal is owned by the verified admin, has a revision, digest, expiry and a refinement lease. Preparation is reserved before calling the model, so an approval cannot race an in-flight revision. The final candidate is stored with a new revision. Model errors retain the previous candidate. A worker interruption leaves an observable lease that can be recovered after expiry.

Approval locks the proposal and serializes short content transactions. It checks ownership, status, revision, digest, expiry and every target's original snapshot before applying any change. A stale target causes the whole content batch to fail. Repeated requests with the same decision idempotency key return the prior result; conflicting decisions cannot execute. Project ordering also checks complete category membership. All ordinary project/profile saves advance revisions, and manual editors reject stale saves.

Existing article HTML and curated sections are preserved exactly for archive-only operations. When article text is edited, the shared normalization pipeline sanitizes HTML and derives matching structured sections. Editing structured sections updates HTML. Draft and public article rendering also use DOMPurify.

S3/SNS are not part of a PostgreSQL transaction. Approval queues explicit `admin_effects` records in the content transaction. A dispatcher claims each effect once after commit. Queued effects can be completed after a lost response without replaying content changes. If a provider call or worker stops before an outcome is known, the operation is reported as uncertain and is never automatically resent. Inspect the provider before deliberately creating another notification. SNS publication is not evidence of recipient delivery.

## Authentication and operational behavior

All admin writes, uploads, draft/archive reads, analytics and monitoring use verified HttpOnly sessions. Session tokens are random and only hashes persist in PostgreSQL, so workers share the same session/revocation state. Fixed legacy browser tokens are not authorization. Local development login is disabled by default. Native requests require explicit configuration and a real loopback peer. Docker development uses loopback-bound application ports and a private, constant-time-checked proxy token injected by Nginx; Host and forwarded headers alone cannot enable login. `python3 backend/scripts/configure_docker_local_admin.py` creates this configuration in the ignored root `.env`. The root `.env` must set `APP_ENV=production`, `ALLOW_DEV_ADMIN_LOGIN=false` and an empty `LOCAL_ADMIN_PROXY_TOKEN` for production. Python rejects conflicting production values; Compose does not override them.

Public lists hide archived records; published archived permalinks retain their previous behavior. Unpublished detail reads require authentication. The public chatbot continues to retrieve published, active content only. Origin checks cover POST, PUT, PATCH and DELETE. Nginx limits admin chat requests and permits the bounded preparation deadline.

Document extraction accepts DOCX, text-based PDF, XLSX, CSV, TXT and Markdown. Size, expanded archive, page/row and extracted-text bounds are enforced. Each proposal is limited to 30 operations and 8 MB of serialized review state. Article source text above 60,000 characters fails explicitly instead of silently becoming a partial article. Word block order, heading markers, tables and source code paragraphs are retained during extraction. Embedded raster figures are normalized to metadata-free PNG, deduplicated and bounded to 20 images, 4 MB total and 20 megapixels per image. Legacy DOC/XLS, encrypted/unreadable files and scans without text fail explicitly rather than becoming fabricated source text. Parsing and blocking upload/provider work run off the event loop.

The Admin Agent replies and generates editable content in English even when the command is in another language. Proper names, URLs, IDs and unrelated existing content are preserved. Profile education, experience and technology categories have typed MCP schemas. Recognized bare LinkedIn/GitHub profile URLs receive an HTTPS prefix; other invalid or unsafe URLs remain rejected.

Document uploads are read with a strict limit and the multipart spool is closed immediately, including read failures and oversized uploads. Extraction runs in memory; source documents and extracted attachment context are not saved in the repository, media storage or provider Files API. Extracted text is still sent to the configured Claude model for requested analysis. Both Compose configurations use memory-backed temporary mounts for backend document spooling and Nginx request bodies. Temporary/document-cache/upload paths are excluded from Git and image build contexts. This is a source-file cleanup guarantee, not a promise that derived data disappears: reviewed draft/profile fields and conversation responses persist in the admin database. Approved media images intentionally persist in the configured media storage.

The application emits real OpenTelemetry spans as redacted JSON in backend logs. Spans carry correlation, tool names, duration and outcome, not prompts, documents, tool arguments or model thoughts. Prometheus metrics support the two Gunicorn workers through a multiprocess registry. Grafana uses histogram p95 and does not report a fabricated 100% success rate when there is no data.

Dependency versions are recorded in `backend/requirements.lock`; Docker, CI and the compatibility `requirements.txt` use that same set. The image build excludes `.env`, local virtual environments and runtime uploads. Pyproject declares the supported dependency ranges.

## Verification

See the [dated verification report](admin-review-verification.md) for exact results, screenshots and unverified deployment boundaries.

The regression suite includes real PostgreSQL transactions and actual FastMCP discovery/calls. Deterministic AI and AWS fixtures test repeatable failure/race cases. Browser tests exercise a real FastAPI/PostgreSQL/MCP test server with a test-only deterministic model; no production endpoint is mocked into success.

Covered scenarios include repeated draft refinements, metadata edits, approve/reject/close, reload recovery, lost approval response, stale revision/hash/target/category, simultaneous approvals, duplicate delivery, cross-owner access, expiry, role revocation, worker-shared sessions, create collisions, profile/navigation, dashboard create/update/delete, archive/restore/publication, hidden-slot ordering, HTML injection, attachment bounds, provider failure and private-content-free traces.

Three opt-in live model checks (run on the Gemini adapter in use at the time, since replaced by Claude) use only synthetic test data: prepare and refine an article title, navigate/edit Account Profile in Vietnamese, and create/refine an analytics dashboard in Vietnamese. Every case confirms live content is unchanged and rejects the candidate. These opt-in checks did not exercise AWS. The later native Brave follow-up verified real S3/CDN publication with synthetic media; SNS recipient delivery remains unverified.

Run only against an explicitly disposable database whose name ends in `_test`:

```sh
# backend: explicit synthetic component values for a disposable database only
export APP_ENV=test DB_HOST=127.0.0.1 DB_PORT=5432
export POSTGRES_USER=portfolio_test DB_PASSWORD=fixture-only POSTGRES_DB=portfolio_test
export MIGRATION_DB_USER= MIGRATION_DB_PASSWORD=
export ALLOW_DEV_ADMIN_LOGIN=false LOCAL_ADMIN_PROXY_TOKEN= ANTHROPIC_API_KEY= ANTHROPIC_MODELS=fixture
# Test-only descriptor for reset safety/browser fixtures; not an application input.
export PORTFOLIO_TEST_DATABASE_URL=postgresql+psycopg://portfolio_test:fixture-only@127.0.0.1:5432/portfolio_test
alembic upgrade head
alembic check
RUN_POSTGRES_TESTS=1 RUN_ORDER_DB_TESTS=1 pytest -m 'not live'

# frontend
npm ci
npm test
npm run build
PORTFOLIO_TEST_DATABASE_URL="$PORTFOLIO_TEST_DATABASE_URL" npm run test:e2e
```

The browser suite is opt-in locally and uses installed Chrome, or `PLAYWRIGHT_CHANNEL=chromium` when that browser is installed. It is not part of the GitHub Actions workflow or deployment dependencies. The test-only server refuses non-test database names and is never used by the production entrypoint.

## Deployment sequence and boundaries

No production deployment, production schema migration, remote Git publication or real SNS alert is performed by this implementation task. The local Docker stack at `http://localhost` was rebuilt, migrated and verified on 19 October 2026 after a database backup. The local database now uses verified production CDN image URLs. Production content and infrastructure were not changed.

1. Back up the target database and verify current migration/role permissions.
2. Build backend/frontend artifacts and apply `20261018_admin_workspace` with the migration role before replacing application containers. The deployment workflow now follows this order.
3. Confirm the runtime role can access the new admin tables. The legacy local provisioner grants only SELECT. After migration, explicitly run `python -m scripts.grant_runtime_access --role portfolio_app` after configuring the root file's `MIGRATION_DB_USER`/`MIGRATION_DB_PASSWORD` pair for that limited role. The script grants only the required named-table operations and page-view sequence usage, never user-role edits or schema ownership. It does not revoke privileges already inherited from PUBLIC or an existing role; retain the provisioner's restricted public-schema baseline. Deployments with a different runtime role use its name; deployments using the schema owner do not need this step.
4. Configure Google OAuth and, if wanted, S3/CDN/SNS. Repository-storage mode uses `/api/media/…` and a persistent upload volume. The current Docker application uses S3 and the configured `https://cdn.lbapps.dev` base URL. Existing `/images/…` references can be explicitly migrated to verified CDN URLs without changing article text. This local migration copied exact URLs from production; it did not download or republish images.
5. Sign in again: previous process-local cookies and fixed tokens are deliberately invalid. Verify review/approve/reject on a designated nonpublic record before normal use.
6. Verify live AWS receipt/status separately. CDN domain/certificate and external Grafana credentials remain deployment configuration, not assumed facts.

Schema downgrade removes proposal/session/dashboard/effect tables and revision columns. Preserve any review/audit data needed before downgrading. It is not a rollback of already-approved content changes.

## Importing an article with embedded images

Upload a text-based PDF or modern Word DOCX to Admin Agent and ask for a new post draft. The default is full source-content preservation, including headings, paragraphs, tables, code examples, captions and explicit limitations. Rewriting/summarizing is a separate administrator request. Source descriptions and expected outcomes must not become invented production achievements.

The parser keeps source files in memory and returns bounded text plus raster assets. PDF figures are grouped by their source page; exact layout reconstruction of multi-column pages and vector-only diagrams is not provided. Scanned pages without extractable text still need OCR. DOCX inline image markers follow the source block order. Legacy binary DOC is unsupported; export it as DOCX first.

The private review renders image URLs under the owning proposal's authenticated endpoint. Extracted image bytes are pinned in private proposal state; only image references and metadata are supplied to the language model. Images are not uploaded to S3 during preparation/refinement/rejection. New document posts include all extracted figures by default; the administrator can review and adjust placement before approving.

Approve records the exact reviewed candidate and queues a document-post operation. Its state is `applying`; the article remains unwritten. The dispatcher uploads the pinned images, resolves their CDN/local URLs, rechecks the live article snapshot, then commits the article and final success receipt together. The article's requested publication status is preserved, so saving a draft does not publish the post. A rejected review uploads nothing.

A storage failure produces `apply_failed`, with an explicit message that the article has not been saved. The wizard offers **Retry approved image upload**. Retrying uses the same approved bytes and content-addressed object names; S3 object metadata is checked before a retry can reuse an existing object. The dispatcher does not automatically retry an uncertain outcome. A concurrent article edit produces a conflict and requires a fresh review. An already-uploaded image may remain in storage after a later image or database conflict; no incomplete article is saved and receipts identify uploaded assets. SNS retains its separate no-automatic-replay policy.

For local Docker S3 testing, set `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` and optional `AWS_SESSION_TOKEN` in the ignored repository-root `.env`, then recreate the backend. Bucket, region and CDN settings use the existing environment fields. Credentials are runtime backend configuration, never frontend build variables or committed source. Production can use its normal AWS role credential chain; `AWS_EC2_METADATA_DISABLED` is explicit in `.env`: normally true locally and false when using an EC2 role. No Compose override changes it.


## Publishing and responsive workspace controls

Imported PDF/Word posts default to **draft**. Approving a draft saves it to PostgreSQL (after its image uploads succeed), refreshes Admin, and leaves it absent from the public Projects list. Project Management has equal-width **Publish / Unpublish**, **Archive / Restore** and **Edit** controls. Publish changes only publication status using the current revision, preserves the article and its `display_order`, and makes active posts visible in that saved order. Unpublish removes public-list visibility and requires authentication for the draft detail. Restore an archived draft before publishing. Explicit Agent publication requests still use the reviewed candidate status and wizard approval boundary.

The chat divider resizes both the docked Admin conversation and the wizard conversation. Each has an independent local width preference, clamped to leave usable main content. Drag the divider, use Left/Right (Shift for larger steps), Home/End, or double-click to reset. Pointer interaction also focuses the divider. Its accessible separator exposes its value and controlled pane. Small available content widths trigger project cards and stacked charts/forms even on desktop.

At widths up to 900 CSS pixels, Admin uses a labelled scrolling menu, full-width chat and a single review view at a time: **Draft**, **Details** or **Chat**. The decision header remains visible. Field edits remain available in Details and lock other views/approval until updated or cancelled. The input uses the visual viewport height when available, with 16px mobile input text and safe-area spacing. Device emulation cannot establish physical iOS keyboard or Safari behavior.

Assistant messages render readable paragraphs, lists, emphasis, identifiers, code and tables. Raw HTML, unsafe link schemes and remote chat image rendering are disabled. New messages use a subtle entry animation with a reduced-motion alternative. The Agent is instructed to summarize changes naturally instead of repeating every field shown in the wizard.

Implementation references: [WAI separator guidance](https://www.w3.org/WAI/ARIA/apg/patterns/windowsplitter/), [react-markdown](https://github.com/remarkjs/react-markdown), [Brave/Chromium device-mode limitations](https://developer.chrome.com/docs/devtools/device-mode).


## Final editor alignment and documentation baseline

The post editor toolbar uses centered 32px desktop controls, 18px SVG icons and a centered picker. At mobile widths the 44px controls wrap as groups without horizontal overflow. Native Brave checked Bold and the Normal picker without saving the temporary editor text, and verified the complete wrapped toolbar at 393×852. The corrected Enter Admin Portal button fits the phone login card, and local sign-in returned to the protected dashboard. Docker TypeScript/build checks pass for this final CSS/class change.

The canonical Obsidian document was replaced with an implementation-based version 4.0 on 19 October 2026. It explicitly records the approval boundary, current tools/APIs, PDF/Word raster limits, public CDN media despite an unpublished article, retained private review data, Docker operations and unverified production/device/provider boundaries. The old version is backed up outside the repository with the manual evidence.

## 20 October attachment and capability follow-up

The authoritative current capability matrix is [Admin Agent use cases](admin-agent-use-cases.md), including explicit unsupported operations. New private tools cover capability discovery, scoped resource search, filtered analytics, monitoring diagnostics, targeted profile entries/dashboard widgets, actual catalog-diagram reuse, pinned project thumbnails/profile photos and conversation-scoped upload receipts.

Image-backed profile changes use the same approval/outbox/snapshot protection as image-backed articles. They upload to the configured HTTPS CDN before saving; one review can also include other edits to the same profile. No schema migration is required. The profile editor reloads the saved photo URL, including clearing a removed photo.

Attachments move to submitted message cards immediately on Send/Enter; the composer clears while processing, errors restore file/text for retry, and persisted metadata/private previews survive reload. Smooth scrolling/working dots respect reduced-motion preferences. Model responses are not token-streamed.

Exact evidence and deployment limits: [coverage verification](admin-agent-coverage-verification.md). Existing local/production containers are not replaced by these source changes.
