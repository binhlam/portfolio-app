"""Post-approval outbox dispatch. Never automatically replay ambiguous SNS sends."""

import base64
import io
import time

from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.adapters.outbound.persistence.models import AdminEffectRecord


class AdminEffectDispatcher:
    def __init__(self, sessions, media, alerts, store=None):
        self.sessions = sessions
        self.media = media
        self.alerts = alerts
        self.store = store

    async def dispatch(self, proposal_id, retry_documents=False):
        async with self.sessions() as session:
            ids = list(
                await session.scalars(
                    select(AdminEffectRecord.id).where(
                        AdminEffectRecord.proposal_id == proposal_id,
                        (AdminEffectRecord.status == "queued") | (AdminEffectRecord.resource.in_(["document_post", "profile_photo"]) & retry_documents & AdminEffectRecord.status.in_(["failed", "unknown", "running"])),
                    )
                )
            )
        for effect_id in ids:
            async with self.sessions() as session, session.begin():
                row = await session.get(AdminEffectRecord, effect_id, with_for_update=True)
                eligible = row.status == "queued" or (retry_documents and row.resource in {"document_post", "profile_photo"} and (row.status in {"failed", "unknown"} or (row.status == "running" and row.started_at + 180 <= time.time())))
                if not eligible:
                    continue
                row.status = "running"
                row.started_at = int(time.time())
                resource = row.resource
                payload = row.payload
            if resource in {"document_post", "profile_photo"}:
                await self._document(effect_id, payload)
                continue
            try:
                if resource == "media":
                    raw = base64.b64decode(payload["data_base64"], validate=True)
                    result = await run_in_threadpool(
                        self.media.store_media,
                        payload["storage_filename"],
                        payload["mime_type"],
                        io.BytesIO(raw),
                    )
                    status = "uploaded"
                else:
                    result = await self.alerts.send_alert(payload["subject"], payload["message"])
                    status = result["status"]
            except Exception:
                # A timeout may occur after the provider accepted the request.
                status = "unknown"
                result = {
                    "message": "Provider outcome is uncertain. Check storage/SNS before taking another action; this operation will not be resent automatically."
                }
            async with self.sessions() as session, session.begin():
                row = await session.get(AdminEffectRecord, effect_id, with_for_update=True)
                row.status = status
                row.result = result


    async def _document(self, effect_id, payload):
        from copy import deepcopy
        from html import escape

        from botocore.exceptions import ClientError, NoCredentialsError, PartialCredentialsError

        from app.adapters.outbound.content import normalize_project, safe_url
        from app.application.ports.admin_workspace import ProposalConflict

        op = payload["operation"]
        after = deepcopy(op["after"])
        receipts = []
        try:
            for asset in op["assets"]:
                result = await run_in_threadpool(self.media.store_document_image, asset)
                url = result["url"]
                if not url or not safe_url(url):
                    raise ValueError("Storage must return an HTTPS CDN URL or a local path.")
                if op["resource"] == "project":
                    after["body_html"] = after.get("body_html", "").replace(asset["preview_url"], escape(url, quote=True))
                if after.get("photo_base64") == asset["preview_url"]:
                    after["photo_base64"] = url
                if after.get("thumbnail") == asset["preview_url"]:
                    after["thumbnail"] = url
                receipts.append({"url": url, "sha256": asset["sha256"]})
                async with self.sessions() as session, session.begin():
                    effect = await session.get(AdminEffectRecord, effect_id, with_for_update=True)
                    effect.result = {"assets": receipts, "message": "Uploading approved images; content not saved yet."}
            if op["resource"] == "project":
                changes = {"thumbnail": after.get("thumbnail", "")}
                if after.get("body_html") != op["after"].get("body_html"):
                    changes["body_html"] = after["body_html"]
                after = normalize_project(after, changes)
            await self.store.complete_document_effect(effect_id, after, receipts)
        except (NoCredentialsError, PartialCredentialsError):
            await self.store.fail_document_effect(effect_id, "failed", "AWS credentials are not configured. The requested content has not been saved. Configure credentials, then retry the approved image upload.")
        except ProposalConflict:
            await self.store.fail_document_effect(effect_id, "conflict", "Live content changed during image upload. No content was saved. Prepare a new review from current data.")
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            known = code in {"AccessDenied", "InvalidAccessKeyId", "SignatureDoesNotMatch", "NoSuchBucket", "ExpiredToken", "403"}
            await self.store.fail_document_effect(effect_id, "failed" if known else "unknown", "S3 rejected or could not confirm the image upload. The requested content has not been saved. Check credentials and storage before retrying this approved upload.")
        except ValueError:
            await self.store.fail_document_effect(effect_id, "failed", "The approved images or storage URL could not be validated. The requested content has not been saved.")
        except Exception:
            await self.store.fail_document_effect(effect_id, "unknown", "Image upload outcome is uncertain. The requested content has not been saved. Check storage, then retry the same approved image upload; immutable image digests prevent a different payload from replacing it.")
