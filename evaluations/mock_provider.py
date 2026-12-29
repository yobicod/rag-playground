"""Deterministic HTTP responses for the synthetic ranking comparison."""

import json
import re
from collections import Counter
from zlib import crc32

import httpx

DIMENSIONS = 128


def features(value):
    value = " ".join(value.casefold().split())
    return Counter(value[i:i + 3] for i in range(len(value) - 2))


def embedding(value):
    vector = [0.0] * DIMENSIONS
    for gram, count in features(value).items():
        key = crc32(gram.encode())
        vector[key % DIMENSIONS] += count * (-1 if key & DIMENSIONS else 1)
    return vector if any(vector) else [1.0] + vector[1:]


async def respond(request):
    if request.url.host != "openrouter.ai":
        raise AssertionError("Unexpected mock provider host")
    body = json.loads(request.content)
    path = request.url.path
    if path.endswith("/embeddings"):
        inputs = body["input"] if isinstance(body["input"], list) else [body["input"]]
        return httpx.Response(200, json={"model": body["model"], "data": [
            {"index": index, "embedding": embedding(value)} for index, value in enumerate(inputs)
        ]})
    if path.endswith("/responses"):
        result = {"ocr_text": "1. Photograph the scene 2. Call the claims desk 3. Keep receipts",
                  "description": "Claim process diagram", "headers": [], "rows": [], "uncertain": False}
        return httpx.Response(200, json={"status": "completed", "output": [
            {"type": "message", "content": [{"type": "output_text", "text": json.dumps(result)}]}
        ]})
    if path.endswith("/rerank"):
        question = features(body["query"])
        ranked = sorted(range(len(body["documents"])), key=lambda i: -sum(
            (question & features(body["documents"][i])).values()
        ))
        return httpx.Response(200, json={"results": [
            {"index": index, "relevance_score": .9} for index in ranked[:body["top_n"]]
        ]})
    if path.endswith("/chat/completions"):
        prompt = json.loads(body["messages"][-1]["content"])
        question = prompt["question"].casefold()
        answer = "ABSTAIN"
        if not any(term in question for term in ("pets", "pet coverage", "สัตว์เลี้ยง", "osprey")):
            for marker, evidence in prompt["evidence"].items():
                source = evidence["text"]
                if "limit" in question or "วงเงิน" in question:
                    match = re.search(r"(?:Limit|วงเงิน)\s*\|\s*(\d+)", source, re.IGNORECASE)
                    claim = f"{match[1]} THB" if match else ""
                elif "step two" in question or "ขั้นตอนที่สอง" in question:
                    claim = "Call the claims desk" if "Call the claims desk" in source else ""
                else:
                    claim = next((value for value in ("roadside assistance", "บริการช่วยเหลือรถเสีย")
                                  if value in source.casefold()), "")
                if claim and not evidence["uncertain"]:
                    answer = f"{claim} [[{marker}]]"
                    break
        chunk = {"choices": [{"delta": {"content": answer + "\n"}}]}
        return httpx.Response(200, text=f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n")
    raise AssertionError("Unexpected mock provider operation")
