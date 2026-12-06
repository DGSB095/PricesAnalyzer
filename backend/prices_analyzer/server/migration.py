import hashlib
import sqlite3
from pathlib import Path

from .storage import Store, backup_database, utcnow


def import_legacy(store: Store, legacy_path: Path) -> dict:
    legacy_path = legacy_path.resolve()
    if legacy_path == store.path.resolve():
        raise ValueError("Legacy source and new database must be different files")
    if not legacy_path.is_file():
        raise FileNotFoundError(legacy_path)
    backup = backup_database(legacy_path)
    store.initialize()
    origin = str(legacy_path)
    if store.rows("SELECT 1 FROM legacy_imports WHERE origin=?", (origin,)):
        return {"already_imported": True, "backup": str(backup)}
    with sqlite3.connect(legacy_path.as_uri() + "?mode=ro", uri=True) as legacy:
        legacy.row_factory = sqlite3.Row
        records = [
            dict(row)
            for row in legacy.execute("""
            SELECT o.source,o.external_id,o.url,o.product_id,p.name,p.unit,s.name supplier_name,
                   n.* FROM observations n JOIN offers o ON o.id=n.offer_id
            JOIN products p ON p.id=o.product_id JOIN suppliers s ON s.id=o.supplier_id
            ORDER BY n.observed_at,n.id
        """)
        ]
    count = 0
    with store.connection() as conn:
        conn.execute("BEGIN IMMEDIATE")
        for row in records:
            from urllib.parse import urlsplit

            source_id = (
                "legacy-"
                + hashlib.sha256((origin + row["source"]).encode()).hexdigest()[:20]
            )
            now = utcnow()
            conn.execute(
                """INSERT OR IGNORE INTO sources(id,name,url,domain,parser_type,is_active,created_at,updated_at)
                         VALUES(?,?,?,?,?,0,?,?)""",
                (
                    source_id,
                    row["source"],
                    f"https://{urlsplit(row['url']).netloc}/?legacy={source_id}",
                    urlsplit(row["url"]).hostname,
                    "legacy",
                    now,
                    now,
                ),
            )
            product_id = (
                "legacy-product-"
                + hashlib.sha256((origin + row["product_id"]).encode()).hexdigest()[:20]
            )
            item = {
                "logical_product_id": product_id,
                "name": row["name"],
                "product_url": row["url"],
                "external_id": row["external_id"],
                "price": row["price"],
                "currency": row["currency"],
                "price_unit": row["unit"],
                "minimum_order_quantity": row["minimum_quantity"],
                "quantity": None,
                "delivery_cost": row["delivery_cost"],
                "availability_status": row["availability"],
                "price_kind": "exact",
                "raw_price": row["price"],
            }
            result = store.save_observation(
                source_id,
                None,
                item,
                row["observed_at"],
                {"origin": "legacy", "record": row},
                connection=conn,
            )
            count += not result["duplicate"]
        conn.execute("INSERT INTO legacy_imports VALUES(?,?)", (origin, utcnow()))
    return {"observations": count, "backup": str(backup)}
