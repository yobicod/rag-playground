"""Generate a labeled synthetic corpus. Nothing in the fixtures is a real insurance policy."""

import json
from pathlib import Path

import pymupdf
from docx import Document
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent


def image(target, lines):
    canvas = Image.new("RGB", (920, 360), "white")
    draw = ImageDraw.Draw(canvas)
    for index, line in enumerate(lines):
        draw.text((32, 44 + 62 * index), line, fill="black", font_size=30)
    canvas.save(target)


def main():
    # The checked-in Thai raster uses CoreText for combining marks and digit fallback.
    if (ROOT / "thai-scan.png").exists():
        with pymupdf.open() as scans:
            for raster in ("EN-SYN-01.png", "thai-scan.png"):
                if not (ROOT / raster).exists():
                    image(ROOT / raster, ["Synthetic policy", "Limit 2500 THB"])
                page = scans.new_page()
                page.insert_image(pymupdf.Rect(28, 80, 560, 280), filename=ROOT / raster)
            scans.save(ROOT / "bilingual-scans.pdf")
        with Image.open(ROOT / "thai-scan.png") as scan:
            scan.save(ROOT / "thai-scan.jpeg")
    labels = []
    for language in ("en", "th"):
        thai = language == "th"
        for policy_index in range(5):
            code = f"{language.upper()}-SYN-{policy_index + 1:02}"
            limit, deductible = 2500 + 100 * policy_index, 300 + 25 * policy_index
            doc = Document()
            doc.add_heading(code, level=1)
            line = (f"รหัส {code} คุ้มครองบริการช่วยเหลือรถเสีย" if thai
                    else f"Policy {code} provides roadside assistance.")
            doc.add_paragraph(line)
            table = doc.add_table(rows=3, cols=2)
            table.rows[0].cells[0].text = "รายการ" if thai else "Benefit"
            table.rows[0].cells[1].text = "จำนวน (THB)" if thai else "Amount (THB)"
            table.rows[1].cells[0].text = "วงเงิน" if thai else "Limit"
            table.rows[1].cells[1].text = str(limit)
            table.rows[2].cells[0].text = "ค่าเสียหายส่วนแรก" if thai else "Deductible"
            table.rows[2].cells[1].text = str(deductible)
            figure = ROOT / f"{code}.png"
            image(figure, [code, "1. Photograph the scene", "2. Call the claims desk", "3. Keep receipts"])
            doc.add_picture(str(figure))
            doc.save(ROOT / f"{code}.docx")
            if not thai:
                with pymupdf.open() as pdf:
                    page = pdf.new_page()
                    page.insert_text((52, 72), line)
                    page.insert_image(pymupdf.Rect(42, 360, 540, 565), filename=figure)
                    for x in (52, 238, 410):
                        page.draw_line((x, 110), (x, 198))
                    for y in (110, 139, 168, 198):
                        page.draw_line((52, y), (410, y))
                    for y, label, value in [(130, "Benefit", "Amount (THB)"), (159, "Limit", str(limit)),
                                            (188, "Deductible", str(deductible))]:
                        page.insert_text((60, y), label)
                        page.insert_text((246, y), value)
                    pdf.save(ROOT / f"{code}.pdf")
            questions = [
                ("text", f"{code} คุ้มครองอะไร" if thai else f"What does {code} cover?",
                 "บริการช่วยเหลือรถเสีย" if thai else "roadside assistance", "paragraph"),
                ("table", f"วงเงินตาม {code} เท่าใด" if thai else f"What is the limit for {code}?",
                 f"{limit} THB", "table"),
            ]
            if policy_index < 3:
                questions.append(("image", f"ขั้นตอนที่สองของ {code} คืออะไร" if thai
                                  else f"What is step two for {code}?", "Call the claims desk", "figure"))
                questions.append(("negative", f"{code} คุ้มครองสัตว์เลี้ยงหรือไม่" if thai
                                  else f"Does {code} cover pets?", None, None))
            if policy_index == 4:
                questions = []
            for mode, question, answer, location in questions:
                labels.append({"id": f"{code}:{mode}", "language": language, "modality": mode,
                               "split": "tune" if policy_index == 0 else "held_out", "question": question,
                               "expected": answer, "sources": [f"{code}.docx:{location}"] if location else []})
        # Add the fifth text and fourth table case to reach 15 per language.
        labels.append({"id": f"{language}:fifth-text", "language": language, "modality": "text",
                       "split": "held_out", "question": f"What coverage does {code} provide?" if not thai
                       else f"{code} ให้ความคุ้มครองอะไร", "expected": "roadside assistance" if not thai
                       else "บริการช่วยเหลือรถเสีย", "sources": [f"{code}.docx:paragraph"]})
    with (ROOT / "labels.jsonl").open("w") as stream:
        for row in labels:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
