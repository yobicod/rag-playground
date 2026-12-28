"""Deterministic parser subprocess protocol. Only paths and bounded JSON cross the boundary."""

import base64
import io
import json
import resource
import sys
import warnings
from pathlib import Path

import pymupdf
from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph
from PIL import Image, ImageOps

from .parser_isolation import block_network

Image.MAX_IMAGE_PIXELS = 16_000_000
warnings.simplefilter("error", Image.DecompressionBombWarning)
MAX_UNITS = 1500
MAX_VISUALS = 125


class UnsafeInput(Exception):
    pass


def thumbnail(data):
    with Image.open(io.BytesIO(data)) as image:
        image = ImageOps.exif_transpose(image).convert("RGB")
        image.thumbnail((1800, 1800))
        output = io.BytesIO()
        image.save(output, format="PNG")
    if output.tell() > 4 * 1024 * 1024:
        raise UnsafeInput("visual size")
    return output.getvalue()


def visual(image: bytes, source: dict):
    return {"type": "image", "source": source, "png": base64.b64encode(image).decode("ascii")}


def pdf_crop(page, box):
    scale = min(2, 1800 / max(box.width, box.height))
    rendered = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), clip=box, alpha=False)
    return thumbnail(rendered.tobytes("png"))


def intersection_fraction(box, other):
    overlap = box & other
    if box.is_empty or overlap.is_empty:
        return 0
    return overlap.width * overlap.height / (box.width * box.height)


def pdf(path):
    with pymupdf.open(path, filetype="pdf") as doc:
        if doc.needs_pass or not 1 <= len(doc) <= 100:
            raise UnsafeInput("PDF page count or encryption")
        for page in doc:
            number = page.number + 1
            blocks = [
                (pymupdf.Rect(*block[:4]), block[4].strip())
                for block in page.get_text("blocks", sort=True)
                if block[6] == 0 and block[4].strip()
            ]
            if sum(len(content) for _, content in blocks) < 24:
                yield visual(pdf_crop(page, page.rect), {"page": number, "bbox": list(page.rect)})
                continue
            page_preview = {"type": "preview", "source": {"page": number},
                            "png": base64.b64encode(pdf_crop(page, page.rect)).decode("ascii")}
            yield page_preview
            table_boxes = []
            for table in page.find_tables().tables:
                box = pymupdf.Rect(table.bbox)
                grid = [[cell or "" for cell in row] for row in table.extract()]
                table_boxes.append(box)
                source = {"page": number, "bbox": list(box)}
                if len(grid) > 1 and all(grid[0]) and len(grid[0]) > 1:
                    yield {"type": "table", "source": source, "headers": grid[0], "rows": grid[1:]}
                else:
                    yield visual(pdf_crop(page, box), source)
            for box, content in blocks:
                if not any(intersection_fraction(box, table) >= 0.8 for table in table_boxes):
                    yield {"type": "text", "source": {"page": number, "bbox": list(box)}, "text": content}
            image_boxes = [pymupdf.Rect(image["bbox"]) & page.rect for image in page.get_image_info()]
            drawing_boxes = [
                box & page.rect for box in page.cluster_drawings()
                if not any(intersection_fraction(box, covered) >= 0.8 for covered in table_boxes + image_boxes)
            ]
            for box in image_boxes + drawing_boxes:
                if box.width >= 25 and box.height >= 25:
                    yield visual(pdf_crop(page, box), {"page": number, "bbox": list(box)})


def docx(path):
    document = Document(path)
    section = None
    for order, element in enumerate(document.element.body):
        source = {"element": order, "section": section}
        if element.tag == qn("w:p"):
            paragraph = Paragraph(element, document)
            if paragraph.style and paragraph.style.name.startswith("Heading"):
                section = paragraph.text.strip() or section
                source["section"] = section
            if paragraph.text.strip():
                yield {"type": "text", "source": source, "text": paragraph.text.strip()}
        elif element.tag == qn("w:tbl"):
            grid = [[cell.text for cell in row.cells] for row in Table(element, document).rows]
            if grid:
                width = max(map(len, grid))
                yield {"type": "table", "source": source,
                       "headers": grid[0] + [""] * (width - len(grid[0])),
                       "rows": [row + [""] * (width - len(row)) for row in grid[1:]]}
        for number, blip in enumerate(element.iter(qn("a:blip"))):
            relationship = document.part.rels.get(blip.get(qn("r:embed")))
            if relationship and not relationship.is_external:
                yield visual(thumbnail(relationship.target_part.blob), {**source, "image": number})


def extract(path, mime):
    if mime == "application/pdf":
        yield from pdf(path)
    elif mime == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
        yield from docx(path)
    elif mime in ("image/jpeg", "image/png"):
        yield visual(thumbnail(Path(path).read_bytes()), {"image": 0})
    else:
        raise UnsafeInput("unsupported format")


def main():
    block_network()
    resource.setrlimit(resource.RLIMIT_CPU, (35, 35))
    resource.setrlimit(resource.RLIMIT_FSIZE, (100 * 1024 * 1024, 100 * 1024 * 1024))
    if sys.platform.startswith("linux"):
        resource.setrlimit(resource.RLIMIT_AS, (768 * 1024 * 1024, 768 * 1024 * 1024))
    path, mime, output = sys.argv[1:]
    visuals = 0
    with open(output, "w", encoding="utf-8") as stream:
        for count, unit in enumerate(extract(path, mime), start=1):
            visuals += "png" in unit and unit["type"] != "preview"
            if count > MAX_UNITS or visuals > MAX_VISUALS:
                raise UnsafeInput("too many elements")
            stream.write(json.dumps(unit, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit(2)
