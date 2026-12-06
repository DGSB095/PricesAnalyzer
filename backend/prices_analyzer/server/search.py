import re
import unicodedata
from difflib import SequenceMatcher


def normalized(value):
    return " ".join(
        re.findall(r"\w+", unicodedata.normalize("NFKC", value or "").casefold())
    )


def identifier(value):
    return unicodedata.normalize("NFKC", value or "").strip().casefold()


def rank_offers(offers, query):
    matches = []
    requested_name = normalized(query.name)
    requested_article = identifier(query.article)
    requested_maker = normalized(query.manufacturer)
    requested_description = set(normalized(query.description).split())
    for offer in offers:
        article = identifier(offer.get("article"))
        maker = normalized(offer.get("manufacturer"))
        exact_article = bool(requested_article and article == requested_article)
        exact_maker = bool(requested_maker and maker == requested_maker)
        if (
            requested_article
            and article
            and not exact_article
            or requested_maker
            and maker
            and not exact_maker
        ):
            continue
        name = normalized(offer.get("name"))
        similarity = (
            SequenceMatcher(None, requested_name, name, autojunk=False).ratio()
            if name
            else 0
        )
        if not exact_article and similarity < 0.65:
            continue
        terms = set(normalized(offer.get("description")).split())
        overlap = len(terms & requested_description) / max(
            1, len(requested_description)
        )
        score = (
            0.60 * exact_article
            + 0.20 * exact_maker
            + 0.18 * similarity
            + 0.02 * overlap
        )
        reasons = ["name_similarity"] if similarity else []
        if exact_article:
            reasons.append("exact_article")
        if exact_maker:
            reasons.append("exact_manufacturer")
        if overlap:
            reasons.append("description_overlap")
        matches.append(
            {
                "offer_id": offer["id"],
                "offer": offer,
                "relevance": round(score, 4),
                "reasons": reasons,
            }
        )
    return sorted(matches, key=lambda match: (-match["relevance"], match["offer_id"]))
