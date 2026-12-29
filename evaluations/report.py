"""Score JSONL retrieval observations against labeled synthetic cases."""

import argparse
import json
from collections import defaultdict
from math import ceil
from pathlib import Path
import re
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


def compare(labels, path, *, split=None):
    modes = ("dense", "reranked", "hybrid_reranked")
    observations = defaultdict(dict)
    evidence = set()
    for line in Path(path).read_text().splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        mode = row["mode"]
        if mode not in modes or row["id"] in observations[mode]:
            raise ValueError("Unexpected mode or duplicate comparison observation")
        evidence.add(row["evidence"])
        observations[mode][row["id"]] = row
    if len(evidence) != 1 or not evidence <= {"mock", "live"}:
        raise ValueError("Compare one evidence type at a time")

    selected = {key: row for key, row in labels.items() if not split or row.get("split") == split}
    failed = False
    for mode in modes:
        rows = observations[mode]
        missing = sorted((set(selected) | {"forbidden-control"}) - rows.keys())
        disclosures = sum(row["unauthorized_disclosures"] for row in rows.values())
        failed |= bool(missing or disclosures)
        positives, citations, latencies, exact_failures = [], [], [], []
        exact_cases = 0
        for key, label in selected.items():
            if key not in rows:
                continue
            row = rows[key]
            latencies.append(row["latency_ms"])
            if row["citation_correctness"] is not None:
                citations.append(row["citation_correctness"])
            gold = set(label["sources"])
            if not gold:
                continue
            ranks = row["ranked_sources"]
            rank = next((i for i, source in enumerate(ranks, 1) if source in gold), None)
            recall_5 = len(gold.intersection(ranks[:5])) / len(gold)
            recall_20 = len(gold.intersection(row["expanded_candidates"][:20])) / len(gold)
            positive_answer = row["status"] == "answered" and row["citation_correctness"] == 1
            positives.append((recall_5, recall_20, 1 / rank if rank else 0, positive_answer))
            if label["language"] == "th" and re.search(r"\bTH-SYN-\d+\b", label["question"]):
                exact_cases += 1
                if recall_5 < 1:
                    exact_failures.append(key)
        latencies.sort()
        print(json.dumps({
            "mode": mode, "evidence": next(iter(evidence)), "observed": len(selected.keys() & rows.keys()),
            "labeled": len(selected), "missing": missing,
            "recall_at_5": mean(row[0] for row in positives) if positives else None,
            "candidate_recall_at_20": mean(row[1] for row in positives) if positives else None,
            "mrr": mean(row[2] for row in positives) if positives else None,
            "citation_correctness": mean(citations) if citations else None,
            "cited_positive_fraction": mean(row[3] for row in positives) if positives else None,
            "latency_p95_ms": latencies[ceil(.95 * len(latencies)) - 1] if latencies else None,
            "thai_exact_term_cases": exact_cases, "thai_exact_term_failures_at_5": exact_failures,
            "unauthorized_disclosures": disclosures,
        }, ensure_ascii=False))
    return int(failed)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("labels")
    cli.add_argument("observations")
    cli.add_argument("--split", choices=["tune", "held_out"])
    cli.add_argument("--ranking", choices=["ranked_sources", "dense"], default="ranked_sources")
    cli.add_argument("--comparison", action="store_true")
    args = cli.parse_args()
    labels = load(args.labels)
    if args.comparison:
        raise SystemExit(compare(labels, args.observations, split=args.split))
    raise SystemExit(report(labels, load(args.observations), ranking=args.ranking, split=args.split))


if __name__ == "__main__":
    main()
