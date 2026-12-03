# Admin workspace verification — 19 October 2026

> Provider note (2026-12-03): this dated record describes the Google Gemini adapter the project used at the time. That adapter was removed and the application now calls the Claude API; see [decisions](decisions.md). The text below is kept unchanged as a record.

The implementation is present on `feat/admin-ai-agent` and is running in local Docker Compose at `http://localhost`. The report records local verification; production deployment remains separate from the review PR. Mutation acceptance tests used synthetic records in isolated databases. Local runtime changes are the approved schema migration, development-login configuration and verified CDN URL replacement; the real dashboard test draft was rejected.

## Results

| Check | Result | Evidence and scope |
| --- | --- | --- |
| Backend regression | 123 passed; 3 live checks excluded | Real PostgreSQL 16.15 and actual in-process FastMCP. Includes HTTP/session validation, proposals, concurrency, parser/content bounds, project/profile/dashboard changes and limited-role grants. |
| Live Gemini | 3 passed | Synthetic article edit/refinement; Vietnamese Account Profile navigation/edit/refinement; Vietnamese dashboard creation/refinement. Every candidate was rejected; live records remained unchanged. |
| Frontend regression | 39 passed across 10 suites | Shared conversation, latest revision, decisions, draft previews, archive behavior and safe article rendering. No ignored unhandled-error setting. |
| Browser acceptance | 12 passed | Real FastAPI/MCP/PostgreSQL 16.15 test server with a deterministic model. Includes repeated refinements, refresh, reload/reject, profile/dashboard, archive ordering, lost approve response and responsive checks. |
| Frontend production build | Passed | TypeScript and Vite. The existing large-bundle warning remains; the build is not a deployment. |
| Migration | Passed | Full clean upgrade, downgrade of the new migration, re-upgrade, and Alembic model/schema consistency on PostgreSQL 16.15. |
| Two actual Gunicorn workers | Passed | Separate temporary native PostgreSQL 14 database and a limited non-owner role. Both workers observed; shared sessions, replay-safe approval, old-cookie revocation and aggregated command/latency metrics verified. |
| Static/configuration | Passed | Ruff on changed Python sources, Git whitespace checks, both Compose configurations and CI workflow parsing. Both Compose configurations passed validation without printing resolved credentials. A broader Ruff scan also found two pre-existing import-format issues in unchanged `projects.py` and `profile.py`; changed Python files pass. |
| Docker images and runtime | Passed | Backend Python 3.12 and frontend production builds completed. Migration applied before replacement; health reports a connected DB with 19 projects. The earlier base-image metadata stall was resolved. Local sign-in and the new UI work at `http://localhost`. |
| Upload/profile regression | 62 passed; 3 live checks excluded | Fresh disposable PostgreSQL 16 database. HTTP/parser/schema regressions include typed nested profile fields, recognized bare social URLs and spool cleanup. |
| Local-login security regression | 43 passed in the combined config/parser/schema selection | Includes valid/invalid proxy token, wrong host, disabled flag, forged forwarded header and native loopback cases. Overlaps the upload selection; counts are not additive. |
| Final wizard regression | 14 passed across 2 suites | Editing locks controls, object-key order does not create false changed-field badges, the modal has an accessible name, deletion is labeled correctly, and an invalid new upload does not reopen a dismissed terminal draft. Final TypeScript/Vite Docker build passed. |
| CDN replacement | Passed | Compared all 19 local/production records; changed URL references on 17 local records. All 39 distinct production image URLs returned HTTP 200 with image content types. Text, statuses, archive flags and order were preserved; revisions advanced on changed rows. |

## Acceptance scenarios

- Prepare an action, inspect the result in the wizard, request further changes through the same chat, then approve exactly the latest candidate. The underlying project page refreshes only after the committed result.
- Reject, close, minimize, navigate and reload preserve the documented distinction between a pending review and live content.
- An older revision/hash, changed target/category membership, expired proposal, another owner or a concurrent refinement cannot be approved silently. Duplicate approval cannot write twice.
- Projects cover insert-only creation, article/metadata updates, publish/draft, archive/restore and ordering. New articles supplied as structured sections retain their text; archive-only changes preserve existing HTML/sections exactly.
- Account Profile navigation and edits use the same real MCP and review boundary, preserving unmentioned profile fields.
- Internal analytics dashboards support create, update, delete and supported widget/metric configurations. Deleting a definition retains analytics records.
- Archived rows are hidden by default. Showing all rows and reordering visible rows preserves hidden archived positions. Published archived permalinks retain previous behavior; unpublished details require authentication.
- Uploaded images remain private draft bytes before approval; provider outcomes are recorded. Unknown SNS outcomes are not automatically resent. These external operations were checked with fixtures/local test storage, not live AWS publication.
- Preview/public sanitization preserves supported YouTube and Google Drive embeds while removing executable HTML and unapproved frames.

## Visual checks

Review screenshots were inspected at 390, 768, 1024, 1440 and 1920 CSS pixels. The additional 720×500 check tests the reflow dimensions of a 1440×1000 viewport at 200% desktop zoom; it is not a native browser zoom-gesture test. The preview, conversation and decision controls remain usable inside one modal focus boundary.

Screenshots show synthetic test content, not changes to the real portfolio:

- Desktop wizard, mobile wizard, and the saved test logs with worker evidence are kept in the author's private review folder, outside this repository.

## Remaining deployment boundaries

Local Docker build, migration and startup are complete. A pre-migration database dump and previous image tags were retained locally for recovery. Remote CI was not run by this task. Production rollout still requires the migration and, for limited runtime roles, named-table grants before replacement. At this initial stage, live S3/SNS delivery and production OAuth/proxy behavior remained environment-specific checks. The later follow-up below verified S3/CDN using one synthetic public image. Production schema, infrastructure configuration and remote Git were not changed.

Dashboard CRUD refers to the portfolio's internal analytics dashboards. External Grafana authoring and arbitrary diagram-source editing remain outside the implemented tool set. Expired proposals cannot be approved; no scheduled retention purge was installed. The [workspace contract](admin-review-workspace.md) describes the supported capabilities and the rollout sequence.

## Manual browser checks with the real Gemini provider

All interactions used the in-app browser. The isolated application uses PostgreSQL 16, the real FastMCP server and Gemini, with local media storage and no SNS topic. The Docker application uses the actual local portfolio database. These checks are separate from the deterministic automated browser suite above.

| Flow | Result and environment |
| --- | --- |
| Sign-in, admin-only sidebar, default-open chat, minimize/reopen, navigation | Passed in isolated app and Docker localhost. Public chat is absent from admin pages. |
| Project draft, repeated chat refinements, direct draft-field edits, close/reload, approve and page refresh | Passed in isolated app; unchanged public article checked before approval. |
| Archive proposal/reject; manual archive, show archived and restore | Passed in isolated app. Docker starts with archived rows hidden and includes all 9 archived records when toggled. |
| Reorder active projects with a hidden archived row | Passed; the hidden row retained its position. |
| Multi-operation draft, remove one operation, create project | Passed in isolated app; only the retained candidate was applied. |
| Account Profile navigation, refinement, approval and manual save | Passed in isolated app. |
| Dashboard create/update, widget refinement and English labels | Passed in isolated app. Vietnamese commands generated English responses and labels. |
| Docker dashboard refinement, chat-only approval attempt, Reject | Passed. Chat did not commit; rejecting left `Access Dashboard` and its widgets unchanged. |
| Diagram Library and monitoring navigation/read | Passed. Private diagram index opened and monitoring returned the configured Grafana URL. |
| DOCX upload and factual read-only summary | Passed on Docker; no candidate or live write. Backend and Nginx temporary directories contained zero files after completion. |
| Synthetic PDF → profile draft → chat refinement → Approve → refreshed form | Passed in isolated app. Source name/email, revised title and normalized HTTPS LinkedIn URL appeared in the saved form. |
| Synthetic image upload | Passed in isolated repository storage. File absent before approval; after approval its bytes matched the pinned SHA-256. No S3 publication was performed. |
| Notification review/reject | Passed in isolated app; exact subject/body were visible and rejection produced no delivery. |
| Dashboard deletion preview/reject | Passed; exact dashboard title and analytics-retention explanation were shown. Reject retained the dashboard. Actual deletion is covered by automated integration tests, not this manual case. |
| Unsupported legacy DOC upload | Rejected with an English error. Retest after the recovery fix kept the dismissed draft closed and preserved the failed command for retry. |
| Portfolio logo and sign-out | Passed; logo returned to public About with public navigation, and a protected URL redirected to login after sign-out. |
| Real supplied CV PDF | First upload exposed a bare LinkedIn URL validation failure; no draft or live write resulted. Typed profile schema and URL normalization were fixed and regression-tested. A repeat with the real CV remains blocked pending explicit permission to send its contents to Google Gemini. Do not mark this use case passed. |
| Local article CDN images | Browser verified the article hero and all four inline CDN images on the dimensional-modeling article; all 39 source URLs additionally passed HTTP image checks. Images across all 19 articles were not individually viewed. |

The real CV and rendered source-page copies were not added to the repository. Temporary page renders were deleted; the user's original PDF remains intact. PDF cleanup and profile-persistence semantics are described in the workspace contract. Full AWS delivery, every possible model-generated action combination and arbitrary Grafana/diagram editing have not been manually validated.

Manual screenshots and deployment evidence are retained outside the repository in the author's private review folder. The evidence report does not reproduce personal CV contents.

## Brave manual run and document import extension

The follow-up manual run uses the user's native Brave Browser against the local Docker stack. Synthetic project/dashboard records and a pre-run database backup are recorded separately under `outputs/portfolio-review/2026-10-19/brave-manual` outside this repository.

Confirmed on Brave before the document-image extension: archive off/on, admin sidebar/chat minimization, project prepare/refine/manual field edit/reload/approve, project reject, reorder and restore original order, archive/restore, PDF profile extraction/refinement/reject, dashboard create/refine/approve/select/update, multi-action dashboard-deletion/notification review and reject, malformed PDF error recovery, private diagram catalog, local Grafana navigation, Portfolio-logo public navigation, draft hiding in the public list, public chatbot answer/source/MCP trace and rendered CDN article images.

The two-page PDF-to-post text case retained all 15 source body paragraphs/headings after refinement, all table cells and the illustrative SQL. Its saved draft matched the reviewed title/summary/year/context/technologies/HTML/sections/status/archive values. The short Word-to-post request exposed source passages being moved out of the article body and the original parser moving tables to the end. The extraction order and import instructions were corrected as part of the extension above.

The new document/image regressions pass: **152 backend tests, 3 live checks deselected; 42 frontend tests**. Tests use real PostgreSQL/FastMCP with a deterministic model and an in-memory S3 protocol fixture, covering private previews, no pre-approval upload, rejection, resolved CDN URLs, duplicate approval, missing credentials, explicit retry after a lost provider acknowledgement, a failed second image and a live edit during upload. The backend/frontend Docker build passes. Live Brave image-import and real S3/CDN results are pending the follow-up below; do not infer a real AWS success from these fixtures.

A separate monitoring issue was observed in Brave: Grafana's backend RAM and CPU/open-file-descriptor panels show No data. HTTP/latency and PostgreSQL panels work. The backend `/metrics` currently omits `process_resident_memory_bytes`, `process_cpu_seconds_total` and `process_open_fds` in its multiprocess registry. This issue is not fixed by the document-import extension.

The batch review tab label originally displayed an internal notification UUID. It now uses the subject/title/filename, with a frontend regression check.


## Final local Docker follow-up: live S3/CDN, publication and responsive Brave checks

AWS credentials were supplied by the user through the ignored root `.env`. Recreating the backend loaded its runtime environment (`env` credential provider). Credential values were never printed or put in a frontend build. Read-only bucket access and the final localhost health check pass.

The native Brave PDF-with-image case passed end to end with real Gemini and real S3: prepare, refine the title and remove a repeated image block, approve, receive an S3 upload receipt, save with `https://cdn.lbapps.dev/images/document-<sha256>.png`, and refresh the Admin project row. Before approval, the project count for this ID was zero and S3 HEAD returned 404 for its pinned key. After approval, all nine reviewed content/state fields matched direct PostgreSQL readback after the expected private-preview-to-CDN substitution. CDN HTTP 200, image/png, 5302 bytes and exact SHA-256 matched the approved bytes; S3 object metadata matched too. The CDN figure rendered visibly in the saved article. No raw PDF was uploaded to S3.

Short natural PDF and Word requests each preserved **16/16 source body parts**, all verification-table cells and the illustrative SQL, with one pinned figure and no invented contributions. The PDF's duplicate figure occurrence was removed by chat before approval. Rejecting the Word review created zero article rows and zero external-effect jobs. The existing parser limits still apply: embedded raster images, not OCR or vector-only diagram conversion; exact PDF page layout is not guaranteed.

The new Publish control was clicked in Brave on the synthetic PDF draft. The unauthenticated list then included it after the four original Academic posts, with unchanged HTML, sections and display order. Unpublish was clicked in Brave; the list returned to its prior order and unauthenticated draft-detail access returned 401. The test article remains an unpublished local draft. No production article was published.

Chat Markdown formatting and a fresh concise English read-only reply were checked in Brave. That reply correctly reported Draft and cdn.lbapps.dev and created no mutation. Public article table spacing was corrected after visual review.

### Responsive checks in native Brave device mode

| CSS viewport | Checks and result |
| --- | --- |
| 1440×1000 | Dock dragged from 400 to 600px. Wizard dragged from 420 to 580px, narrowed to 560px with the keyboard and restored 560px after reload. Main content reflows when chat grows. |
| 393×852 (iPhone 14 Pro size) | Default chat, minimize/menu navigation, project cards and equal-width actions, English dashboard with single-column widgets, profile toolbar, manual post metadata form and login/protected-route flow checked. |
| 430×932 (iPhone 14 Pro Max size) | Draft/Details/Chat switching, field-edit approval lock, cancel, further chat refinement and persistent decisions checked. |
| 768×1024 | iPad portrait uses the full preview with separate Details/Chat views; source text and figure remain readable. |
| 1024×768 | iPad landscape split preview, scrollable details and chat fit the viewport. |
| 852×393 | Short landscape review retains decision buttons, scrollable messages and composer. |
| 320×568 | Smaller phone chat and review decisions remain within the viewport. |

A title-only synthetic review was refined to Mobile Review Final on mobile, then rejected. The saved source post remained unchanged. Signed-out phone access to /admin/analytics redirected to login. Public Projects, a published article/CDN hero and the visitor chat were also visually checked at 393px. This is Chromium emulation, not a physical iPhone/iPad/Safari test; real iOS keyboard, notch and touch behavior remain device checks. No claim of testing every current phone is made.

Manual tests exposed and corrected: raw Markdown, uneven action widths, phone table overflow, fixed-width manual post fields, overflowing profile toolbar, a clipped local login label and pointer focus/hit-area on the wizard divider. The full frontend suite passes **53 tests across 12 files**; the changed divider also passes its four targeted regressions. One earlier parallel full run timed out during Docker build; the complete suite passed with two workers without skipping or weakening tests. Backend remains **153 passing tests, 3 explicit live checks deselected**, with PostgreSQL options enabled. Docker build/start and diff whitespace checks pass.

The pre-run backup was restored only into a disposable comparison database. All 19 original project IDs, content and order match it; the real profile and original dashboard definition match too. Four Academic project revision counters increased by two during the reorder-and-restore test. Analytics legitimately records the test browsing. Synthetic QA drafts/dashboard and one public synthetic S3 image are retained as review evidence; real content was not replaced by fixtures.

Owned synthetic PDF/DOCX source files and render directories were deleted from /tmp after extraction tests; the user's original CV remains untouched. Git ignores root/backend environment files and temporary directories. Source hashes, readbacks, private backup, screenshots and test logs are outside this repository under the existing brave-manual evidence folder.

The separate Grafana RAM/CPU/open-file-descriptor No data issue described above remains open. Real SNS delivery, physical iOS behavior and the real personal CV-to-Gemini retest were not completed by this follow-up. The supplied CV retest remains subject to the earlier action-time permission for transmission to Google Gemini; synthetic CV/document cases were used here. No production deployment, Git commit or push was performed.


### Final toolbar, login and document readback

Native Brave verified the final editor toolbar on desktop and at 393×852: SVG icons/picker share a center line, mobile groups wrap, Bold applies and the Normal picker is selectable. The temporary editor text was never saved. The corrected phone login label is fully visible and the local sign-in action successfully returned to /admin/analytics. Brave was restored to desktop mode on /admin/projects with the updated Docker interface. Screenshots 46–49 in brave-manual show the final checks.

The final Compose configuration validation and /api/health pass (database connected, 22 projects, Gemini configured, private MCP in-process, S3 storage). The original-content comparison and privacy boundaries above remain applicable; the final toolbar/login checks added no article content. No PDF/DOCX/dump is tracked in Git, and environment/temporary paths are ignored. The latest 53-test frontend log, 153-test backend log and Docker toolbar build/start logs are copied into the external evidence folder.

The canonical Obsidian document was fully rewritten as version 4.0 and read back, replacing incompatible version 3.1 assumptions. Its pre-update copy and document SHA-256 evidence are saved outside the Portfolio repository.


## PR preparation checks — 19 October 2026

The final source tree was checked again before PR publication:

- Backend: **153 passed, 3 live tests deselected**, against a newly created PostgreSQL 16 database. Alembic upgrade and model/schema consistency passed. The temporary test database was removed after verification; the local portfolio database was not used for mutation tests.
- Frontend: **53 passed across 12 suites**. TypeScript and the production build passed. Vite still reports the existing large-bundle warning.
- Ruff passed on all changed/new Python files. Git whitespace checks passed.
- The browser acceptance and real Gemini/S3 observations above are prior checks, not fresh live-provider runs performed while creating the PR. GitHub CI results are reported by the PR checks separately.
- The approved Academic thumbnail replacements are managed manually. No thumbnail asset, seed change or thumbnail-update script is part of this PR.

The branch also carries the earlier Amazon Linux/Terraform and deployment-blueprint alignment. Terraform changes require their normal separate plan/review; PR creation does not apply infrastructure or deploy production.


## CI scope adjustment — 19 October 2026

The separate `admin-browser-ci` job was removed at the user's request, together with its deployment dependency. Browser acceptance tests remain available locally through `npm run test:e2e`. Frontend, backend/PostgreSQL migration and Terraform CI jobs remain configured. Workflow parsing and dependency validation confirmed that the job removal and its `needs` entry are the only workflow changes in this adjustment; application tests and runtime code are unchanged.


## Frontend CI timing correction and registry recovery — 19 October 2026

The profile-navigation regression previously asserted the pathname as soon as the chat reply appeared. React Router commits navigation through an asynchronous transition, so that assertion could race on CI. The test now waits for the profile route, then checks that pending revision 3 and the wizard chat remain visible. All 53 frontend tests pass in local CI mode; the affected test also passed five consecutive runs. GitHub frontend CI passed on commit `03dac48`. Application navigation code was not changed.

That run and one backend-only retry failed before running backend tests because the public ECR mirror rejected the PostgreSQL image pull with `toomanyrequests: Data limit exceeded`. The backend service now pulls the official `postgres:16` image directly from Docker Hub, retaining PostgreSQL 16 and every test step. [GitHub documents that public Docker Hub pulls from GitHub-hosted runners are exempt from Docker Hub's pull rate limits](https://docs.github.com/en/actions/reference/limits#docker-hubs-rate-limit-for-github-actions). Workflow comparison confirmed that the registry source is the only executable workflow change in this recovery.

## Browser UI checks in frontend CI — 28 November 2026

At the user's request, `frontend-ci` now runs `npm run test:ui` (`frontend/playwright.ci.config.ts`) in headless Chromium before the build. It covers `e2e/article-layout.spec.ts` (text, tables, images and captions share one reading column at 1920, 1440, 1366, 1280, 1024, 820, 768, 390, 375 and 320 px, and with the assistant docked from 1280 px) and `e2e/article-reading.spec.ts`. Both mock the API in the browser and need only the Vite dev server, unlike the removed `admin-browser-ci` job, which needed the backend and PostgreSQL. Specs that need the e2e backend still run locally through `npm run test:e2e`. Deployment already depends on `frontend-ci`, so a failing layout check blocks the deploy.
