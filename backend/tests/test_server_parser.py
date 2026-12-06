import asyncio

import httpx
import pytest

from prices_analyzer.server.ai import ModelError, VisionClient
from prices_analyzer.server.browser import AccessRestricted, UrlPolicy, match_link
from prices_analyzer.server.collector import merge_detail
from prices_analyzer.server.normalization import (
    decimal_text,
    normalize_card,
    normalize_price,
    normalize_url,
)
from prices_analyzer.server.schemas import Card
from prices_analyzer.server.settings import Settings


@pytest.mark.parametrize(
    "text,amount,currency,kind",
    [
        ("1 250 ₽", "1250", "RUB", "exact"),
        ("1.250,50 EUR", "1250.50", "EUR", "exact"),
        ("1250 руб.", "1250", "RUB", "exact"),
        ("$19.99", "19.99", None, "exact"),
        ("Цена по запросу", None, None, "ambiguous"),
        ("От 500 рублей", None, "RUB", "from"),
        ("100–200 RUB", None, "RUB", "range"),
        (None, None, None, "missing"),
        ("0 RUB", "0", "RUB", "exact"),
        ("1,250", None, None, "ambiguous"),
    ],
)
def test_normalization(text, amount, currency, kind):
    result = normalize_price(text)
    assert (result["price"], result["currency"], result["price_kind"]) == (
        amount,
        currency,
        kind,
    )


def test_quantity_and_url():
    item = normalize_card(
        Card(
            name="x",
            quantity=None,
            availability_status="Нет в наличии",
            minimum_order_quantity="10",
        )
    )
    assert item["quantity"] is None and item["minimum_order_quantity"] == "10"
    assert item["availability_status"] == "out_of_stock"
    assert decimal_text("3 шт.") is None
    assert (
        normalize_url("https://example.com/p?utm_source=x&id=2#section")
        == "https://example.com/p?id=2"
    )


def test_detail_merging_and_conflicts():
    catalog = normalize_card(Card(name="Paper", price="100 RUB"))
    detail = normalize_card(
        Card(name="Paper", price="120 RUB", article="A4", description="Description")
    )
    merged, conflicts = merge_detail(catalog, detail)
    assert (
        merged["price"] == "100" and merged["article"] == "A4" and "price" in conflicts
    )
    with pytest.raises(ValueError, match="does not match"):
        merge_detail(catalog, dict(detail, name="Folder"))


def test_model_json_retry_and_timeout():
    calls = []

    def handler(request):
        calls.append(request)
        content = (
            "invalid"
            if len(calls) == 1
            else '{"products":[{"name":"Paper","price":"100 RUB"}]}'
        )
        return httpx.Response(200, json={"message": {"content": content}})

    client = VisionClient(Settings(), httpx.MockTransport(handler))
    result = asyncio.run(client.recognize(b"image"))
    assert result.products[0].name == "Paper" and len(calls) == 2

    def timeout(request):
        raise httpx.ReadTimeout("test")

    with pytest.raises(ModelError, match="timed out"):
        asyncio.run(
            VisionClient(Settings(), httpx.MockTransport(timeout)).recognize(b"image")
        )
    invalid = httpx.MockTransport(
        lambda request: httpx.Response(200, json={"message": {"content": "{} junk"}})
    )
    with pytest.raises(ModelError, match="invalid structured JSON"):
        asyncio.run(VisionClient(Settings(), invalid).recognize(b"image"))


def test_navigation_policy():
    policy = UrlPolicy(Settings(allowed_hosts=["example.com"]))
    with pytest.raises(AccessRestricted):
        policy.validate("https://another.com/product")
    with pytest.raises(AccessRestricted):
        policy.validate("https://example.com/checkout")
    with pytest.raises(ValueError):
        policy.validate("javascript:alert(1)")


def test_link_matches_visible_truncated_title_and_resolves_duplicate_labels():
    settings = Settings(allowed_hosts=["example.com"])
    origin = "https://example.com/"
    policy = UrlPolicy(settings)
    link = {
        "url": origin + "book",
        "text": "A Light in the Attic",
        "visible_text": "A Light in the ...",
        "x": 80,
        "y": 120,
        "width": 20,
        "height": 20,
    }
    truncated = Card(name="A Light in the ...", card_bbox=(0.5, 0.1, 0.9, 0.8))
    assert match_link(truncated, [link], settings, policy, origin) == link["url"]

    other = dict(link, url=origin + "other", x=900)
    assert (
        match_link(truncated, [link, other], settings, policy, origin) == other["url"]
    )
    assert (
        match_link(Card(name=link["text"]), [link, other], settings, policy, origin)
        is None
    )


def test_price_with_explicit_unit_and_repeated_title_fields():
    item = normalize_card(
        Card(
            name="Office paper",
            price="349 RUB / pcs",
            article="Office paper",
            description="OFFICE PAPER",
            availability_status="In stock",
        )
    )
    assert (item["price"], item["currency"], item["price_unit"]) == (
        "349",
        "RUB",
        "pcs",
    )
    assert item["raw_price"] == "349 RUB / pcs"
    assert item["article"] is item["description"] is item["quantity"] is None
    assert item["availability_status"] == "in_stock"
