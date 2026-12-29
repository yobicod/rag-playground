"""Deterministic full-text terms and reciprocal rank fusion."""

import re
from collections import defaultdict
from unicodedata import normalize

from pythainlp.tokenize import word_tokenize

THAI = re.compile(r"[\u0e00-\u0e7f]+")
TOKEN = re.compile(r"[\u0e00-\u0e7f]+|[a-z0-9]+(?:-[a-z0-9]+)*")


def terms(value):
    for match in TOKEN.finditer(normalize("NFKC", value).casefold()):
        token = match.group()
        if THAI.fullmatch(token):
            for word in word_tokenize(token, engine="newmm", keep_whitespace=False):
                # ASCII encoding keeps Thai combining marks inside the same PostgreSQL lexeme.
                yield "0thai" + word.encode().hex()
        elif "-" in token:
            # Keep policy codes intact across PostgreSQL parser configurations.
            yield "0code" + token.encode().hex()
        else:
            yield token


def index_text(value):
    return " ".join(terms(value))


def query_text(value):
    return " | ".join(list(dict.fromkeys(terms(value)))[:128])


def fuse(dense, lexical, limit):
    scores = defaultdict(float)
    records = {}
    for branch in (dense, lexical):
        seen = set()
        for rank, row in enumerate(branch, 1):
            key = row["chunk_id"]
            if key in seen:
                continue
            seen.add(key)
            records.setdefault(key, row)
            scores[key] += 1 / (60 + rank)
    # Stable ordering favors the earlier dense result when fusion scores tie.
    return sorted(records.values(), key=lambda row: -scores[row["chunk_id"]])[:limit]
