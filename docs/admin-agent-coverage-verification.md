# Admin Agent coverage verification — 20 October 2026

> Provider note (2026-12-03): this dated record describes the Google Gemini adapter the project used at the time. That adapter was removed and the application now calls the Claude API; see [decisions](decisions.md). The text below is kept unchanged as a record.

Source branch: `fix/admin-thumbnail-attachments`, based on the runtime-configuration implementation merged through PR #11. Source changes are prepared for pull-request review. Production application deployment is a separate step.

## Automated evidence

| Check | Result | Evidence |
| --- | --- | --- |
| Backend regression, real PostgreSQL 16 + private FastMCP, fixture model/AWS | **207 passed, 5 skipped**; 35.76 s | `/tmp/portfolio-attachments-backend.log` |
| Frontend regression | **62 passed across 13 files**; 23.51 s | `/tmp/portfolio-admin-attachments-frontend-final.log` |
| Browser regression, real FastAPI/PostgreSQL/MCP with fixture providers | **17 passed**; 38.6 s | `/tmp/portfolio-attachments-browser.log` |
| Opt-in real Gemini image smoke tests | **2 passed**; 28.16 s | `/tmp/portfolio-attachments-live.log` |
| Production frontend build | Passed inside the rebuilt local frontend image | `/tmp/portfolio-thumbnail-local-build.log` |
| Changed Python lint and Git whitespace | Passed | Final Ruff `--no-cache` and `git diff --check` |

The five skipped default-suite tests are the three existing opt-in live Gemini scenarios and two new opt-in live image scenarios. The two image scenarios were explicitly run separately with real Gemini before the final legacy-key namespace and nullable-field compatibility guards. They used synthetic images, refined the candidate, rejected both reviews, uploaded nothing to real S3, and left the disposable live records unchanged. The namespace fix has a real PostgreSQL/FastMCP/S3-fixture regression plus the successful real-S3 manual test below; a final unit regression additionally verifies pinned-image lookup on legacy records with nullable HTML/thumbnail fields.

Browser coverage includes repeated refinement, navigation, approve/reject, reload/lost-response recovery, archive/order, responsive widths 390/768/1024/1440/1920 and a 720×500 viewport. New scenarios verify image cards during in-flight upload, actual private image rendering, thumbnail/profile-photo refinement, CDN persistence, refreshed profile form and reload/reject at phone/desktop widths. Automated browser runs use headless Chromium/Chrome, not a physical iPhone/iPad or Safari.

## Manual Brave test: actual n8n project

Environment: actual `http://localhost` Docker Compose application in the user's Brave Browser, using configured Gemini and real S3/CDN. Only backend/frontend images/containers were rebuilt/recreated; database and media volumes, PostgreSQL and monitoring services were retained. This test intentionally changed the local project's thumbnail, not the production database.

Target: `ai-data-dimensional-modeling` — AI-Assisted Dimensional Modeling with n8n and PostgreSQL.
Attachment: the existing user download `n8n-star-workflow.jpeg` (80,382 bytes; SHA-256 `42bff9097b10b6351601524a7a48a5867404474da3944142ba82aad2553b3f28`). No CV/PDF was copied or uploaded for this test.

Observed sequence:

1. Signed into the local portal through its existing local sign-in; attached the real workflow JPEG using Brave's native file picker.
2. Sent a Vietnamese request to replace only this post's thumbnail, preserving all content, status and order. Real Gemini prepared one project-image review.
3. Brave initially retained old frontend assets; a hard refresh loaded the newly built frontend and recovered the pending draft, attachment card and private thumbnail preview. No draft was lost.
4. Reattached the same image and sent a refinement inside the wizard. Immediately after Enter, the attachment moved into the user-message card, the composer/file cleared, and approval was disabled while preparation ran.
5. Discovered that the old standalone upload had already created the legacy `images/<sha>.jpg` object without review digest metadata. Fixed new pinned image reviews to use `images/review-<sha>.<ext>`, avoiding overwrite or trusting unknown legacy metadata. Added a regression preserving the legacy object. Rebuilt only the local backend, then reattached/refined the still-pending review.
6. Before approval: all 22 local project rows, profile and dashboard definitions matched the saved baseline; the candidate changed only `thumbnail`; no effects had been queued; S3 HEAD for the new reviewed key returned 404.
7. Clicked **Approve changes** for proposal `b01a5a5d-f436-4b5b-9d39-01236cf9b983`, revision 4. UI showed **Changes saved**, `applied`, and **Project images · uploaded**.
8. Independent direct PostgreSQL readback and API response agreed: only this target's `thumbnail` and `revision` changed. The other 21 projects, profile and dashboards were unchanged. Body HTML, structured sections, status, category and display order were preserved.
9. Retrieved the resulting CDN URL: HTTP 200 and exact byte hash match to the attached JPEG. Visually verified the n8n workflow thumbnail on the local public Projects page.

Saved URL:
`https://cdn.lbapps.dev/images/review-42bff9097b10b6351601524a7a48a5867404474da3944142ba82aad2553b3f28.jpg`

Evidence directory (outside the Portfolio Git repository):
the author's private review folder (`portfolio-review/2026-10-20/thumbnail-manual/`)

- `before-content.json`: protected baseline of local CMS content.
- `pre-approval-check.json`: pending revision and unchanged live-content assertion.
- `after-content.json`: independent post-approval content snapshot.
- `verification.json`: field-diff, API/database agreement and CDN byte verification.
- `approved-in-brave.png`: actual Brave review showing the saved thumbnail and attachment card.

The S3 bucket/CDN are real and shared infrastructure: the test added a reviewed image object, while only the local CMS record was updated. It did not deploy code, mutate production CMS records, change IAM/network settings, send SNS email, edit Grafana or modify secrets. The original upload object was retained. No automatic S3 orphan cleanup is claimed.

## Remaining integration boundaries

- All five current admin menus have explicit discovery/search/read/edit coverage appropriate to the current application; see `admin-agent-use-cases.md` for field/tool mapping and unsupported cases.
- User-selected scope: System Monitoring is read/diagnose only. Grafana API metrics/dashboard/alert operations are not connected.
- PlantUML manifests and sources remain repository-managed, with runtime search/inspection/reuse rather than arbitrary source writes.
- No source-code or schema migration is needed for the new photo URL: the existing compatible profile photo field stores either a legacy data URL or a resolved CDN URL.
- The current running local Docker application contains the fixes. Production still requires its own deployment and smoke test; this report is not proof of production activation.
