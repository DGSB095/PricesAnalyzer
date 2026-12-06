import hashlib
import re
from decimal import Decimal, InvalidOperation
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .schemas import Card

PRICE_UNITS = {"шт": "pcs", "шт.": "pcs", "кг": "kg", "kg": "kg", "pcs": "pcs"}
PRICE_UNIT_SUFFIX = re.compile(r"\s*/\s*(шт\.?|pcs|кг|kg)$", re.IGNORECASE)


def clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    text = " ".join(value.split()).strip()
    return (
        None
        if text.lower() in {"", "unknown", "none", "null", "n/a", "неизвестно"}
        else text
    )


def decimal_text(value: str | None) -> str | None:
    text = clean_text(value)
    if text is None:
        return None
    if " " in text and not re.fullmatch(r"\d{1,3}(?: \d{3})+(?:[.,]\d+)?", text):
        return None
    text = text.replace(" ", "")
    if not re.fullmatch(r"\d+(?:[.,]\d+)*", text):
        return None
    if "," in text and "." in text:
        decimal_separator = "," if text.rfind(",") > text.rfind(".") else "."
        grouping = "." if decimal_separator == "," else ","
        integer, fraction = text.rsplit(decimal_separator, 1)
        if not re.fullmatch(rf"\d{{1,3}}(?:\{grouping}\d{{3}})+", integer):
            return None
        text = integer.replace(grouping, "") + "." + fraction
    elif text.count(",") + text.count(".") == 1:
        # A lone separator followed by three digits is ambiguous without locale.
        if len(re.split(r"[.,]", text)[1]) == 3:
            return None
        text = text.replace(",", ".")
    elif text.count(",") + text.count(".") > 1:
        return None
    try:
        number = Decimal(text)
        if not number.is_finite() or number < 0 or len(number.as_tuple().digits) > 28:
            return None
        return format(number, "f")
    except InvalidOperation:
        return None


def normalize_price(raw: str | None, currency: str | None = None) -> dict:
    text = clean_text(raw)
    code = clean_text(currency)
    code = code.upper() if code else None
    aliases = {
        "₽": "RUB",
        "руб": "RUB",
        "рублей": "RUB",
        "рубля": "RUB",
        "€": "EUR",
        "£": "GBP",
    }
    if code in {"$", "¥"}:
        code = None
    if code and not re.fullmatch("[A-Z]{3}", code):
        code = aliases.get(code.lower())
    kind = "missing"
    amount = None
    if text:
        lowered = text.lower()
        codes = re.findall(r"\b(RUB|USD|EUR|GBP|CNY)\b", text.upper())
        inferred = codes[0] if len(set(codes)) == 1 else None
        for symbol, candidate in aliases.items():
            if symbol in lowered:
                inferred = candidate
        if code and inferred and code != inferred:
            return {
                "price": None,
                "currency": None,
                "price_kind": "ambiguous",
                "raw_price": text,
            }
        code = code or inferred
        if re.search(r"\b(от|from)\b", lowered):
            kind = "from"
        elif re.search(r"\d\s*[-–—]\s*\d", lowered):
            kind = "range"
        else:
            cleaned = re.sub(
                r"RUB|USD|EUR|GBP|CNY|рублей|рубля|руб\.?|[₽€£$¥]", "", text, flags=re.I
            ).strip()
            cleaned = PRICE_UNIT_SUFFIX.sub("", cleaned).strip()
            amount = decimal_text(cleaned)
            kind = "exact" if amount is not None else "ambiguous"
    return {"price": amount, "currency": code, "price_kind": kind, "raw_price": text}


def normalize_url(url: str) -> str:
    parts = urlsplit(url)
    if (
        parts.scheme not in {"http", "https"}
        or not parts.hostname
        or parts.username
        or parts.password
    ):
        raise ValueError("Only HTTP(S) URLs without credentials are supported")
    query = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if not key.lower().startswith("utm_") and key.lower() not in {"fbclid", "gclid"}
    ]
    return urlunsplit(
        (
            parts.scheme.lower(),
            parts.netloc.lower(),
            parts.path or "/",
            urlencode(sorted(query)),
            "",
        )
    )


def normalize_card(card: Card, url: str | None = None) -> dict:
    result = {
        key: clean_text(getattr(card, key))
        for key in ("name", "article", "description", "price_unit", "manufacturer")
    }
    result.update(normalize_price(card.price, card.currency))
    for field in ("old_price", "delivery_cost"):
        amount = normalize_price(getattr(card, field), result["currency"])
        result[field] = (
            amount["price"]
            if result["currency"] and amount["currency"] == result["currency"]
            else None
        )
    discount = decimal_text((card.discount_percent or "").removesuffix("%"))
    result["discount_percent"] = (
        discount if discount is not None and Decimal(discount) <= 100 else None
    )
    result["image_url"] = None
    result["quantity"] = decimal_text(card.quantity)
    result["minimum_order_quantity"] = decimal_text(card.minimum_order_quantity)
    availability = clean_text(card.availability_status)
    statuses = {
        "in_stock": "in_stock",
        "в наличии": "in_stock",
        "in stock": "in_stock",
        "out_of_stock": "out_of_stock",
        "нет в наличии": "out_of_stock",
        "out of stock": "out_of_stock",
    }
    result["availability_status"] = statuses.get((availability or "").lower())
    if result["price_unit"] is None and result["price"] is not None:
        suffix = PRICE_UNIT_SUFFIX.search(result["raw_price"])
        if suffix:
            result["price_unit"] = suffix[1]
    result["price_unit"] = PRICE_UNITS.get(
        (result["price_unit"] or "").casefold(), result["price_unit"]
    )
    name = (result["name"] or "").casefold()
    if (result["article"] or "").casefold() in {name, *statuses}:
        result["article"] = None
    if (result["description"] or "").casefold() == name:
        result["description"] = None
    result["product_url"] = normalize_url(url) if url else None
    return result


def identity_keys(item: dict) -> list[str]:
    keys = []
    for field in ("external_id", "product_url", "article"):
        if item.get(field):
            keys.append(f"{field}:{item[field]}")
    if not keys:
        stable = "|".join(
            item.get(field) or "" for field in ("name", "description", "price_unit")
        )
        if not item.get("name"):
            raise ValueError("Offer has no stable identifier or name")
        keys.append("fallback:" + hashlib.sha256(stable.encode()).hexdigest())
    return keys
