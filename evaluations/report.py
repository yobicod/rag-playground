"""Score JSONL retrieval observations against labeled synthetic cases."""

import argparse
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean


def load(path):
    return {row["id"]: row for line in Path(path).read_text().splitlines() if line.strip()
            for row in [json.loads(line)]}


def report(labels, observations, *, ranking="ranked_sources", split=None):
    grouped = defaultdict(list)
    for case_id, row in labels.items():
        if case_id not in observations or (split and row.get('split') != split):
            continue
        result = observations[case_id]
        gold = set(row["sources"])
        ranked = result[ranking]
        found = set(ranked[:5]) & gold
        rank = next((index for index, source in enumerate(ranked, 1) if source in gold), None)
        grouped[(row["language"], row["modality"])].append({
            "recall_at_5": len(found) / len(gold) if gold else None,
            "recall_at_20": len(set(ranked[:20]) & gold) / len(gold) if gold else None,
            "mrr": (1 / rank if rank else 0) if gold else None,
            "citation_correctness": result.get("citation_correctness"),
            "supported_claim_fraction": result.get("supported_claim_fraction"),
            "ocr_character_error_rate": result.get("ocr_character_error_rate"),
            "table_cell_accuracy": result.get("table_cell_accuracy"),
            "abstention_correct": (result["abstained"] == (not gold))
            if result.get("status") != "error" else None,
            "errors": int(result.get("status") == "error"),
            "unauthorized_disclosures": result["unauthorized_disclosures"],
        })
    for group, entries in sorted(grouped.items()):
        sums = {"cases": len(entries)}
        for field in entries[0]:
            values = [entry[field] for entry in entries if entry[field] is not None]
            if values:
                sums[field] = sum(values) if field in {"unauthorized_disclosures", "errors"} else mean(values)
        print(json.dumps({"language": group[0], "modality": group[1], **sums}))
    counted = {key for key, case in labels.items() if not split or case.get("split") == split}
    print(json.dumps({"observed": len(counted & set(observations)), "labeled": len(counted)}))
    return int(any(row["unauthorized_disclosures"] for row in observations.values()))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("labels")
    cli.add_argument("observations")
    cli.add_argument("--split", choices=["tune", "held_out"])
    cli.add_argument("--ranking", choices=["ranked_sources", "dense"], default="ranked_sources")
    args = cli.parse_args()
    raise SystemExit(report(load(args.labels), load(args.observations), ranking=args.ranking, split=args.split))


if __name__ == "__main__":
    main()
