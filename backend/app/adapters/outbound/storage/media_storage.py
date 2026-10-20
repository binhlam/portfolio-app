from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any, BinaryIO

import boto3


class MediaStorageAdapter:
    """Switches media storage and URL resolution between local repository and AWS S3 / CloudFront CDN."""

    def __init__(
        self,
        *,
        use_s3: bool = False,
        s3_bucket_name: str = "",
        aws_region: str = "eu-central-1",
        s3_endpoint_url: str = "",
        cdn_base_url: str = "",
        local_upload_dir: Path | None = None,
        s3_client: Any | None = None,
    ) -> None:
        self.use_s3 = use_s3
        self.s3_bucket_name = s3_bucket_name.strip()
        self.aws_region = aws_region.strip() or "eu-central-1"
        self.s3_endpoint_url = s3_endpoint_url.strip().rstrip("/")
        self.cdn_base_url = cdn_base_url.strip().rstrip("/")
        self._s3_client = s3_client

        if local_upload_dir is not None:
            self.local_upload_dir = local_upload_dir
        else:
            self.local_upload_dir = (
                Path(__file__).resolve().parents[4] / "data" / "uploads" / "images"
            )

    @property
    def storage_mode(self) -> str:
        return "s3" if self.use_s3 else "repository"

    @property
    def remote_base_url(self) -> str:
        if self.cdn_base_url:
            return self.cdn_base_url
        if self.s3_endpoint_url and self.s3_bucket_name:
            return f"{self.s3_endpoint_url}/{self.s3_bucket_name}"
        if self.s3_bucket_name:
            return f"https://{self.s3_bucket_name}.s3.{self.aws_region}.amazonaws.com"
        return ""

    def _build_s3_client(self) -> Any:
        if self._s3_client is not None:
            return self._s3_client
        if self.s3_endpoint_url:
            import os

            return boto3.client(
                "s3",
                region_name=self.aws_region,
                endpoint_url=self.s3_endpoint_url,
                aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID", "test"),
                aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY", "test"),
            )
        return boto3.client("s3", region_name=self.aws_region)

    def store_media(self, filename: str, content_type: str, file_obj: BinaryIO) -> dict[str, str]:
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,180}", filename) or ".." in filename:
            raise ValueError("Invalid media filename")
        if not self.use_s3:
            self.local_upload_dir.mkdir(parents=True, exist_ok=True)
            file_path = self.local_upload_dir / filename
            with open(file_path, "wb") as out:
                shutil.copyfileobj(file_obj, out)
            return {"url": f"/api/media/{filename}", "storage": "repository"}

        if not self.s3_bucket_name:
            raise RuntimeError(
                "S3_BUCKET_NAME must be configured when S3 media storage is enabled."
            )

        client = self._build_s3_client()
        s3_key = f"images/{filename}"
        client.upload_fileobj(
            file_obj,
            self.s3_bucket_name,
            s3_key,
            ExtraArgs={
                "ContentType": content_type,
                "CacheControl": "public, max-age=31536000, immutable",
            },
        )
        base_url = self.remote_base_url
        return {"url": f"{base_url}/{s3_key}", "storage": "s3"}

    def store_document_image(self, asset):
        import base64
        import hashlib
        import io

        from botocore.exceptions import ClientError

        raw = base64.b64decode(asset["data_base64"], validate=True)
        sha = hashlib.sha256(raw).hexdigest()
        expected_type = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}.get(asset["mime_type"])
        allowed_names = {f"{sha}.{expected_type}", f"review-{sha}.{expected_type}"} if expected_type else set()
        if asset["mime_type"] == "image/png":
            allowed_names.add(f"document-{sha}.png")
        if sha != asset["sha256"] or asset["storage_filename"] not in allowed_names:
            raise ValueError("Approved image digest, filename or type does not match.")
        if not self.use_s3:
            return self.store_media(asset["storage_filename"], asset["mime_type"], io.BytesIO(raw))
        if not self.s3_bucket_name:
            raise ValueError("S3 bucket is not configured.")
        if not self.cdn_base_url.startswith("https://"):
            raise ValueError("An HTTPS CDN_BASE_URL is required for approved project images.")
        client = self._build_s3_client()
        key = "images/" + asset["storage_filename"]
        try:
            receipt = client.head_object(Bucket=self.s3_bucket_name, Key=key)
        except ClientError as exc:
            if str(exc.response.get("Error", {}).get("Code")) not in {"404", "NoSuchKey", "NotFound"}:
                raise
        else:
            if receipt.get("Metadata", {}).get("portfolio-sha256") != sha:
                raise ValueError("An existing storage object does not match the approved image.")
            return {"url": f"{self.remote_base_url}/{key}", "storage": "s3"}
        client.upload_fileobj(io.BytesIO(raw), self.s3_bucket_name, key, ExtraArgs={"ContentType": asset["mime_type"], "CacheControl": "public, max-age=31536000, immutable", "Metadata": {"portfolio-sha256": sha}})
        receipt = client.head_object(Bucket=self.s3_bucket_name, Key=key)
        if receipt.get("Metadata", {}).get("portfolio-sha256") != sha:
            raise ValueError("Storage could not confirm the approved image digest.")
        return {"url": f"{self.remote_base_url}/{key}", "storage": "s3"}

    def resolve_media_url(self, url: str | None) -> str:
        if not url:
            return ""
        if not self.use_s3:
            return url
        base_url = self.remote_base_url
        if not base_url:
            return url
        if url.startswith("/images/"):
            return f"{base_url}{url}"
        return url

    def resolve_html_media(self, html_content: str | None) -> str | None:
        if not html_content or not self.use_s3:
            return html_content
        base_url = self.remote_base_url
        if not base_url:
            return html_content
        return re.sub(
            r'(<(?:img|video|source|a)\b[^>]*?\b(?:src|href)=["\'])(/images/[^"\']+)(["\'])',
            rf"\1{base_url}\2\3",
            html_content,
            flags=re.IGNORECASE,
        )

    def resolve_project_dict(self, project_dict: dict[str, Any]) -> dict[str, Any]:
        if not self.use_s3 or not self.remote_base_url:
            return project_dict
        resolved = dict(project_dict)
        if resolved.get("thumbnail"):
            resolved["thumbnail"] = self.resolve_media_url(resolved["thumbnail"])
        if resolved.get("body_html"):
            resolved["body_html"] = self.resolve_html_media(resolved["body_html"])
        return resolved
