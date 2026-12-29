from apps.api.lexical import fuse, index_text, query_text


def test_thai_dictionary_and_policy_code_are_shared_between_ingestion_and_query():
    indexed = index_text("วงเงินตามกรมธรรม์ TH-SYN-01").split()
    query = query_text("วงเงิน TH-SYN-01 วงเงิน").split(" | ")
    assert set(query) <= set(indexed)
    assert len(query) == 2
    assert query_text("TH-SYN-02") not in indexed


def test_reciprocal_rank_fusion_deduplicates_and_favors_shared_hits():
    dense = [{"chunk_id": "dense"}, {"chunk_id": "shared"}]
    lexical = [{"chunk_id": "lexical"}, {"chunk_id": "shared"}]
    assert [row["chunk_id"] for row in fuse(dense, lexical, 2)] == ["shared", "dense"]
