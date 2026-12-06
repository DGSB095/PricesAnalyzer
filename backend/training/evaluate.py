import argparse
import asyncio
import json
from collections import Counter
from io import BytesIO
from pathlib import Path
from time import perf_counter

from prices_analyzer.server import prompts
from prices_analyzer.server.ai import ModelError, VisionClient
from prices_analyzer.server.normalization import normalize_card
from prices_analyzer.server.schemas import Recognition
from prices_analyzer.server.search import identifier, normalized
from prices_analyzer.server.settings import Settings

FIELDS = (
    "name",
    "price",
    "currency",
    "article",
    "quantity",
    "description",
    "manufacturer",
    "price_unit",
    "availability_status",
    "minimum_order_quantity",
    "old_price",
    "discount_percent",
)


def canonical(card):
    row = normalize_card(card)
    for field in ("name", "description", "manufacturer"):
        row[field] = normalized(row[field]) or None
    row["article"] = identifier(row["article"]) or None
    from decimal import Decimal

    for field in (
        "price",
        "quantity",
        "old_price",
        "discount_percent",
        "minimum_order_quantity",
    ):
        if row[field] is not None:
            row[field] = Decimal(row[field])
    return row


def score(expected, predicted, counts):
    expected = [canonical(card) for card in expected.products]
    predicted = [canonical(card) for card in predicted.products]
    pairs = []
    for index, truth in enumerate(expected):
        for other, guess in enumerate(predicted):
            article_match = truth["article"] and truth["article"] == guess["article"]
            name_match = truth["name"] and truth["name"] == guess["name"]
            if article_match or name_match:
                pairs.append(
                    (int(bool(article_match)), int(bool(name_match)), index, other)
                )
    used_truth, used_guesses = set(), set()
    for _, _, index, other in sorted(pairs, reverse=True):
        if index in used_truth or other in used_guesses:
            continue
        used_truth.add(index)
        used_guesses.add(other)
        for field in FIELDS:
            truth, guess = expected[index][field], predicted[other][field]
            if truth is None:
                counts["absent"] += 1
                counts["invented"] += guess is not None
            else:
                counts[f"{field}_correct"] += truth == guess
    for truth in expected:
        for field in FIELDS:
            counts[f"{field}_visible"] += truth[field] is not None
    counts["matched"] += len(used_truth)
    counts["missed"] += len(expected) - len(used_truth)
    counts["false_positives"] += len(predicted) - len(used_guesses)


class AdapterModel:
    def __init__(self, base, adapter):
        from peft import PeftModel
        from transformers import AutoProcessor, Qwen3VLForConditionalGeneration

        model = Qwen3VLForConditionalGeneration.from_pretrained(
            base, device_map="auto", dtype="auto"
        )
        self.model = PeftModel.from_pretrained(model, adapter).eval()
        self.processor = AutoProcessor.from_pretrained(base)

    async def recognize(self, image, detail=False):
        from PIL import Image
        from torch import inference_mode

        messages = [
            {
                "role": "system",
                "content": prompts.DETAIL if detail else prompts.CATALOG,
            },
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "image": Image.open(BytesIO(image)).convert("RGB"),
                    },
                    {
                        "type": "text",
                        "text": "Extract the visible product information.",
                    },
                ],
            },
        ]
        inputs = self.processor.apply_chat_template(
            messages,
            tokenize=True,
            add_generation_prompt=True,
            return_dict=True,
            return_tensors="pt",
        ).to(self.model.device)
        with inference_mode():
            tokens = self.model.generate(**inputs, max_new_tokens=4096, do_sample=False)
        content = self.processor.decode(
            tokens[0, inputs.input_ids.shape[1] :], skip_special_tokens=True
        )
        return Recognition.model_validate_json(content)


def rate(numerator, denominator):
    return numerator / denominator if denominator else None


async def evaluate(manifest, model):
    rows = [
        json.loads(line)
        for line in manifest.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not rows:
        raise ValueError("Evaluation requires a nonempty manifest")
    counts = Counter()
    failures = []
    seconds = 0.0
    for row in rows:
        expected = Recognition.model_validate(row["expected"])
        image = (manifest.parent / row["image"]).read_bytes()
        start = perf_counter()
        try:
            predicted = await model.recognize(image, detail=row["detail"])
            counts["valid_json"] += 1
        except (ValueError, ModelError) as error:
            failures.append({"image": row["image"], "error": str(error)})
            predicted = Recognition()
        seconds += perf_counter() - start
        score(expected, predicted, counts)
    if not counts["valid_json"]:
        raise RuntimeError(
            f"No valid responses from model. First error: {failures[0]['error']}"
        )
    precision = rate(counts["matched"], counts["matched"] + counts["false_positives"])
    recall = rate(counts["matched"], counts["matched"] + counts["missed"])
    return {
        "counts": dict(counts),
        "images": len(rows),
        "precision": precision,
        "recall": recall,
        "f1": rate(
            2 * counts["matched"],
            2 * counts["matched"] + counts["missed"] + counts["false_positives"],
        ),
        "accuracy": {
            field: rate(counts[f"{field}_correct"], counts[f"{field}_visible"])
            for field in FIELDS
        },
        "absent_accuracy_on_matched": rate(
            counts["absent"] - counts["invented"], counts["absent"]
        ),
        "valid_json_fraction": counts["valid_json"] / len(rows),
        "mean_seconds": seconds / len(rows),
        "failures": failures,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--adapter", type=Path)
    parser.add_argument("--base", default="Qwen/Qwen3-VL-2B-Instruct")
    args = parser.parse_args()
    model = (
        AdapterModel(args.base, args.adapter)
        if args.adapter
        else VisionClient(Settings())
    )
    report = asyncio.run(evaluate(args.manifest, model))
    print(json.dumps(report, ensure_ascii=False, indent=2))
