"""Disposable document/S3 fixtures with no private source material or network calls."""

import io

from botocore.exceptions import ClientError
from docx import Document
from docx.shared import Inches
from PIL import Image


def picture(color="green"):
    stream = io.BytesIO()
    Image.new("RGB", (80, 40), color).save(stream, "PNG")
    return stream.getvalue()


def article_docx(images=1):
    doc = Document()
    doc.add_paragraph("Source article", "Title")
    doc.add_heading("Problem", 1)
    doc.add_paragraph("Original paragraph before the table.")
    table = doc.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Case"
    table.rows[0].cells[1].text = "Expected"
    row = table.add_row()
    row.cells[0].text = "Valid"
    row.cells[1].text = "Accepted"
    doc.add_paragraph("Original paragraph after the table.")
    for color in ["green", "blue"][:images]:
        doc.add_picture(io.BytesIO(picture(color)), width=Inches(1))
        doc.add_paragraph("Figure caption " + color)
    doc.add_heading("Limitations", 1)
    doc.add_paragraph("Design example only. No performance measurements were made.")
    stream = io.BytesIO()
    doc.save(stream)
    return stream.getvalue()


def article_pdf(with_text=True):
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject, NumberObject

    writer = PdfWriter()
    page = writer.add_blank_page(width=200, height=200)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"), NameObject("/BaseFont"): NameObject("/Helvetica")})
    image = DecodedStreamObject()
    image.set_data(bytes([20, 160, 80]) * 8 * 8)
    image.update({NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Image"), NameObject("/Width"): NumberObject(8), NameObject("/Height"): NumberObject(8), NameObject("/ColorSpace"): NameObject("/DeviceRGB"), NameObject("/BitsPerComponent"): NumberObject(8)})
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)}), NameObject("/XObject"): DictionaryObject({NameObject("/Im1"): writer._add_object(image)})})
    content = DecodedStreamObject()
    content.set_data((b"BT /F1 12 Tf 20 180 Td (Source article body.) Tj ET\n" if with_text else b"") + b"q 48 0 0 48 20 100 cm /Im1 Do Q")
    page[NameObject("/Contents")] = writer._add_object(content)
    stream = io.BytesIO()
    writer.write(stream)
    return stream.getvalue()


class MemoryS3:
    def __init__(self):
        self.objects = {}
        self.uploads = []
        self.fail_after_put = False
        self.fail_second = False
        self.on_upload = None

    def head_object(self, *, Bucket, Key):
        if (Bucket, Key) not in self.objects:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")
        data, extra = self.objects[(Bucket, Key)]
        return {"Metadata": extra.get("Metadata", {}), "ContentLength": len(data)}

    def upload_fileobj(self, stream, bucket, key, ExtraArgs):
        if self.fail_second and len(self.objects) == 1:
            raise RuntimeError("Synthetic provider timeout before second image")
        self.objects[(bucket, key)] = (stream.read(), ExtraArgs)
        self.uploads.append(key)
        if self.on_upload:
            self.on_upload()
        if self.fail_after_put:
            raise RuntimeError("Synthetic lost provider acknowledgement")
