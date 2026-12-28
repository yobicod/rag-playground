import json

from evaluations.report import report


def test_held_out_comparison_does_not_count_an_error_as_abstention(capsys):
    labels = {
        "tune": {"split": "tune", "sources": [], "language": "en", "modality": "text"},
        "held": {"split": "held_out", "sources": ["valid"], "language": "en", "modality": "text"},
    }
    rows = {"held": {"status": "error", "dense": ["valid"], "ranked_sources": [],
                     "abstained": False, "unauthorized_disclosures": 0}}
    assert report(labels, rows, ranking="dense", split="held_out") == 0
    group, totals = map(json.loads, capsys.readouterr().out.splitlines())
    assert group["recall_at_5"] == 1 and group["errors"] == 1
    assert "abstention_correct" not in group
    assert totals == {"observed": 1, "labeled": 1}


def test_ocr_character_error_counts_thai_tone_marks():
    from evaluations.live import character_error_rate

    assert character_error_rate("วงเงิน 2500 บาท", "วงเงิน 2,500 บาท") == 0
    assert character_error_rate("ค่า", "คา") > 0
