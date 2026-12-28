"""Measure live OCR against the Thai and English synthetic scan references."""

import argparse
import asyncio
import base64
import json
import logging
from pathlib import Path

from apps.api.budget import Budget
from apps.api.config import Settings
from apps.api.main import create_app
from apps.api.openrouter import OpenRouter
from apps.api.parsing import pdf

from evaluations.live import character_error_rate

REFERENCES = [
    ("en", "EN-SYN-01 1. Photograph the scene 2. Call the claims desk 3. Keep receipts"),
    ("th", "กรมธรรม์ตัวอย่าง วงเงิน 2500 บาท"),
]


async def run(fixtures, selected_language):
    config = Settings()
    app = create_app(config)
    async with app.router.lifespan_context(app):
        state = app.state
        provider = OpenRouter(config, state.http, Budget(config, state.engine, state.broker, "ingestion"))

        async def synthetic_only():
            return None

        pages = pdf(fixtures / "bilingual-scans.pdf")
        for (language, reference), page in zip(REFERENCES, pages, strict=True):
            if selected_language and language != selected_language:
                continue
            result = await provider.vision(base64.b64decode(page["png"], validate=True), synthetic_only)
            print(json.dumps({
                "language": language, "page": page["source"]["page"], "expected": reference,
                "observed": result.ocr_text, "character_error_rate": character_error_rate(reference, result.ocr_text),
                "uncertainty_flag": result.uncertain,
            }, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fixtures", type=Path, default=Path("fixtures"))
    cli.add_argument("--confirm-paid", action="store_true", required=True)
    cli.add_argument("--language", choices=["en", "th"])
    args = cli.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(name)s %(message)s")
    logging.getLogger("uvicorn.error").setLevel(logging.INFO)
    asyncio.run(run(args.fixtures, args.language))
