from pathlib import Path

from apps.api.parsing import docx, pdf

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def test_native_pdf_table_and_image_locations():
    units = list(pdf(FIXTURES / "EN-SYN-01.pdf"))
    table, = [unit for unit in units if unit["type"] == "table"]
    assert table["headers"] == ["Benefit", "Amount (THB)"]
    assert table["rows"][0] == ["Limit", "2500"]
    assert table["source"]["page"] == 1 and len(table["source"]["bbox"]) == 4
    assert len([unit for unit in units if unit["type"] == "image"]) == 1
    assert not any("2500" in unit.get("text", "") for unit in units)


def test_docx_order_and_thai_source():
    units = list(docx(FIXTURES / "TH-SYN-01.docx"))
    assert [unit["type"] for unit in units] == ["text", "text", "table", "image"]
    assert all("page" not in unit["source"] for unit in units)
    assert all(unit["source"]["section"] == "TH-SYN-01" for unit in units)
    assert "รถเสีย" in units[1]["text"]
    assert units[2]["headers"] == ["รายการ", "จำนวน (THB)"]


def test_scans_and_standalone_images_route_to_vision():
    from apps.api.parsing import extract

    scans = list(pdf(FIXTURES / "bilingual-scans.pdf"))
    assert [item["source"]["page"] for item in scans] == [1, 2]
    assert all(item["type"] == "image" and item["png"] for item in scans)
    for name, mime in (("thai-scan.png", "image/png"), ("thai-scan.jpeg", "image/jpeg")):
        image, = extract(FIXTURES / name, mime)
        assert image["source"] == {"image": 0} and image["png"]
