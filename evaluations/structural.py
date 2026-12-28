"""Check deterministic extraction against the labeled fixture values without inference."""

from collections import Counter
from pathlib import Path

from apps.api.parsing import docx, pdf

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def main():
    counts = Counter()
    for language in ("EN", "TH"):
        for number in range(1, 6):
            code = f"{language}-SYN-{number:02}"
            cases = [(docx, FIXTURES / f"{code}.docx")]
            if language == "EN":
                cases.append((pdf, FIXTURES / f"{code}.pdf"))
            for parse, sample in cases:
                units = list(parse(sample))
                table, = [item for item in units if item["type"] == "table"]
                expected = [str(2500 + 100 * (number - 1)), str(300 + 25 * (number - 1))]
                for correct, row in zip(expected, table["rows"], strict=True):
                    assert row[1] == correct, (sample.name, correct)
                    counts[f"{language} numeric table cells"] += 1
                assert any(code in item.get("text", "") for item in units), sample.name
                assert any(item["type"] == "image" for item in units), sample.name
                counts[f"{language} source structures"] += 1
    for name, value in sorted(counts.items()):
        print(f"{name}: {value} passed")


if __name__ == "__main__":
    main()
