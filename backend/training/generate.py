import argparse
import asyncio
import json
from html import escape
from pathlib import Path
from random import Random

from playwright.async_api import async_playwright
from prices_analyzer.server.schemas import Card

DESIGNS = {
    "train": [
        ("paper", "#f7e9d7", "#271518", "Georgia", "repeat(3, 1fr)", 22),
        ("warehouse", "#dbeafe", "#112944", "Consolas", "repeat(2, 1fr)", 20),
    ],
    "validation": [
        ("contrast", "#25334b", "#fff4d9", "Trebuchet MS", "repeat(2, 1fr)", 23)
    ],
    "test": [("ledger", "#d5eee4", "#16372f", "Verdana", "1fr", 18)],
}
LABELS = {
    "article": "SKU",
    "manufacturer": "Manufacturer",
    "description": "Description",
    "quantity": "Stock quantity",
    "minimum_order_quantity": "Minimum order",
    "old_price": "Was",
    "discount_percent": "Discount",
    "price_unit": "Unit",
}


def product(rng, index):
    amount = rng.randint(10, 2900)
    currency = rng.choice(("RUB", "EUR", "GBP"))
    valid_stock = rng.choice((True, False))
    displayed = f"{amount:,}".replace(",", " ") if currency == "RUB" else f"{amount}.50"
    price = f"{displayed} {currency}" if rng.random() > 0.18 else None
    old_price = None
    discount = None
    if price and currency == "RUB" and rng.random() > 0.55:
        old_price = f"{amount * 2} {currency}"
        discount = rng.choice(("50%", None))
    return Card(
        name=f"{rng.choice(('Paper', 'Binder', 'Fastener', 'Bearing', 'Folder'))} {index}",
        price=price,
        article=f"SKU-{index:06}" if rng.random() > 0.22 else None,
        manufacturer=rng.choice(("Arbor", "Northwind", "Vega", None)),
        description=rng.choice(("Industrial series", "Reinforced packaging", None)),
        availability_status="in_stock" if valid_stock else "out_of_stock",
        quantity=str(rng.randint(1, 150) if valid_stock else 0)
        if rng.random() > 0.35
        else None,
        minimum_order_quantity=rng.choice(("1", "5", "10", None)),
        old_price=old_price,
        discount_percent=discount,
        price_unit=rng.choice(("pcs", "pack", "kg", None)),
    )


def markup(cards, design):
    _, background, color, font, columns, size = design
    content = []
    for card in cards:
        fields = []
        for field, label in LABELS.items():
            value = getattr(card, field)
            if value is not None:
                rendered = escape(value)
                if field == "old_price":
                    rendered = f"<s>{rendered}</s>"
                fields.append(f"<div>{label}: {rendered}</div>")
        price = (
            f"<strong>Current price: {escape(card.price)}</strong>"
            if card.price
            else ""
        )
        status = (
            "In stock" if card.availability_status == "in_stock" else "Out of stock"
        )
        content.append(
            f"<article><h2>{escape(card.name)}</h2>{price}<div>{status}</div>{''.join(fields)}</article>"
        )
    return f"""<!doctype html><meta charset="utf-8"><style>
        body {{margin:24px; background:{background}; color:{color}; font:{size}px "{font}",sans-serif}}
        main {{display:grid; grid-template-columns:{columns}; gap:12px}}
        article {{padding:12px; border:1px solid currentColor}}
        h2 {{font-size:1.15em; margin:0 0 6px}}
    </style><main>{"".join(content)}</main>"""


async def generate(output: Path, per_design: int, seed: int):
    output.mkdir(parents=True, exist_ok=True)
    rng = Random(seed)
    identifier = 0
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        try:
            page = await browser.new_page(viewport={"width": 1280, "height": 900})
            for split, designs in DESIGNS.items():
                directory = output / split
                directory.mkdir(exist_ok=True)
                records = []
                for design in designs:
                    for index in range(per_design):
                        detail = index % 3 == 0
                        count = 1 if detail else rng.randint(2, 3)
                        cards = [
                            product(rng, identifier + offset) for offset in range(count)
                        ]
                        identifier += count
                        stem = f"{design[0]}-{index:04}"
                        html = markup(cards, design)
                        (directory / f"{stem}.html").write_text(html, encoding="utf-8")
                        await page.set_content(html)
                        boxes = await page.locator("article").evaluate_all(
                            "(cards) => cards.map(c => (c.getBoundingClientRect().toJSON()))"
                        )
                        if any(
                            box["bottom"] > 900 or box["right"] > 1280 for box in boxes
                        ):
                            raise ValueError(
                                f"{stem}: rendered annotation would extend outside the viewport"
                            )
                        await page.screenshot(
                            path=directory / f"{stem}.png", animations="disabled"
                        )
                        products = []
                        for card, box in zip(cards, boxes, strict=True):
                            card.currency = next(
                                (
                                    value.split()[-1]
                                    for value in (card.price, card.old_price)
                                    if value
                                ),
                                None,
                            )
                            card.card_bbox = (
                                box["left"] / 1280,
                                box["top"] / 900,
                                box["right"] / 1280,
                                box["bottom"] / 900,
                            )
                            products.append(
                                card.model_dump(
                                    exclude={"confidence", "image_url", "delivery_cost"}
                                )
                            )
                        records.append(
                            {
                                "image": f"{stem}.png",
                                "family": design[0],
                                "detail": detail,
                                "expected": {"blocked": False, "products": products},
                            }
                        )
                with (directory / "manifest.jsonl").open("w", encoding="utf-8") as file:
                    for record in records:
                        file.write(json.dumps(record, ensure_ascii=False) + "\n")
        finally:
            await browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--per-design", type=int, default=30)
    parser.add_argument("--seed", type=int, default=96)
    args = parser.parse_args()
    if args.per_design < 1:
        parser.error("--per-design must be positive")
    asyncio.run(generate(args.output, args.per_design, args.seed))
