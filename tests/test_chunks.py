from apps.api.chunks import normalize, table_chunks


def test_table_headers_repeat_and_rows_remain_ordered():
    headers = ["Coverage", "Limit (THB)"]
    rows = [[f"Synthetic clause {i}", str(i)] for i in range(100)]
    chunks = list(table_chunks(headers, rows))
    assert len(chunks) > 1
    assert all(chunk["headers"] == headers for _, chunk in chunks)
    assert [row for _, chunk in chunks for row in chunk["rows"]] == rows


def test_provenance_is_retained():
    source = {"element": 2, "section": "Benefits"}
    item, = normalize({"type": "text", "source": source, "text": "Coverage applies."}, "native")
    assert item["source_ref"] == source
    assert item["page"] is None
    assert item["section"] == "Benefits"
