"""Normalize evidence while preserving source order and repeated table headers."""

import json
import re

TARGET = 512
OVERLAP = 64


def estimate(text):
    # Counting non-Latin characters separately is deliberately conservative for OCR text.
    return sum(max(1, (len(token) + 2) // 3) if token.isascii() else len(token)
               for token in re.findall(r"\S+", text))


def windows(value):
    start = 0
    while start < len(value):
        end = min(start + TARGET * 3, len(value))
        while estimate(value[start:end]) > TARGET:
            end = start + (end - start) * 3 // 4
        if end < len(value):
            boundary = value.rfind(" ", start + (end - start) // 2, end)
            if boundary > start:
                end = boundary
        text = value[start:end].strip()
        if text:
            yield text
        if end == len(value):
            break
        overlap_start = max(start + 1, end - OVERLAP * 3)
        while estimate(value[overlap_start:end]) > OVERLAP:
            overlap_start += 1
        start = overlap_start


def table_chunks(headers, rows):
    def serialize(grid):
        return json.dumps({"headers": headers, "rows": grid}, ensure_ascii=False)

    batch = []
    for row in rows:
        if batch and estimate(serialize([*batch, row])) > TARGET:
            yield serialize(batch), {"headers": headers, "rows": batch}
            batch = []
        batch.append(row)
    if batch or headers:
        yield serialize(batch), {"headers": headers, "rows": batch}


def normalize(unit, method, model=None, uncertain=False, artifact_key=None):
    fields = {
        "type": unit["type"], "source_ref": unit["source"], "extraction_method": method,
        "extraction_model": model, "uncertainty": uncertain, "artifact_key": artifact_key,
        "page": unit["source"].get("page"), "section": unit["source"].get("section"),
    }
    if unit["type"] == "table":
        for content, grid in table_chunks(unit["headers"], unit["rows"]):
            if len(content) > 12_000:
                raise ValueError("Table row exceeds embedding limit")
            yield dict(fields, content=content, structured_table_json=grid)
    else:
        for content in windows(unit["text"]):
            yield dict(fields, content=content, structured_table_json=None)
