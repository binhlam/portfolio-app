"""Extract bounded raster assets without persisting source files or image metadata."""

import base64
import hashlib
import io

from PIL import Image, ImageOps

from app.application.ports.document_parser import DocumentImportLimitError


class DocumentImages:
    def __init__(self):
        self.items = {}
        self.total_bytes = 0

    def add(self, raw, *, label):
        if len(raw) > 8 * 1024 * 1024:
            raise DocumentImportLimitError("An embedded image exceeds 8 MB. Resize it before importing.")
        with Image.open(io.BytesIO(raw)) as image:
            if image.width * image.height > 20_000_000:
                raise DocumentImportLimitError("An embedded image exceeds 20 megapixels. Resize it before importing.")
            image.load()
            clean = ImageOps.exif_transpose(image).convert("RGBA" if "A" in image.getbands() else "RGB")
            stream = io.BytesIO()
            clean.save(stream, format="PNG")
            data = stream.getvalue()
            width, height = clean.size
        sha = hashlib.sha256(data).hexdigest()
        if sha not in self.items:
            if len(self.items) >= 20 or self.total_bytes + len(data) > 4 * 1024 * 1024:
                raise DocumentImportLimitError("Document images exceed 20 assets or 4 MB in total. Split the article or resize its images.")
            self.total_bytes += len(data)
            self.items[sha] = {
                "sha256": sha, "filename": f"document-{sha}.png",
                "storage_filename": f"document-{sha}.png", "mime_type": "image/png",
                "data_base64": base64.b64encode(data).decode(),
                "width": width, "height": height, "label": label,
            }
        return f"![{label}](document-image:{sha})"
