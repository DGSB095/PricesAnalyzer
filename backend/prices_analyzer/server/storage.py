import json
import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from .normalization import identity_keys, normalize_url

logger = logging.getLogger(__name__)


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


SCHEMA = """
CREATE TABLE schema_migrations(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL);
CREATE TABLE sources(
    id TEXT PRIMARY KEY, name TEXT NOT NULL, url TEXT NOT NULL UNIQUE, domain TEXT NOT NULL,
    parser_type TEXT NOT NULL DEFAULT 'visual', is_active INTEGER NOT NULL DEFAULT 1,
    mode TEXT NOT NULL DEFAULT 'extended', created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
    last_parsed_at TEXT
);
CREATE TABLE products(
    id TEXT PRIMARY KEY, name TEXT, description TEXT, article TEXT, manufacturer TEXT,
    category TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE parsing_runs(
    id TEXT PRIMARY KEY, source_id TEXT NOT NULL REFERENCES sources(id),
    status TEXT NOT NULL CHECK(status IN ('pending','running','completed','partial','failed','cancelled')),
    started_at TEXT NOT NULL, finished_at TEXT, pages_processed INTEGER NOT NULL DEFAULT 0,
    products_found INTEGER NOT NULL DEFAULT 0, products_created INTEGER NOT NULL DEFAULT 0,
    products_updated INTEGER NOT NULL DEFAULT 0, errors_count INTEGER NOT NULL DEFAULT 0,
    error_message TEXT
);
CREATE UNIQUE INDEX one_active_run ON parsing_runs(source_id) WHERE status IN ('pending','running');
CREATE TABLE offers(
    id TEXT PRIMARY KEY, product_id TEXT REFERENCES products(id), source_id TEXT NOT NULL REFERENCES sources(id),
    external_id TEXT, name TEXT, article TEXT, description TEXT, product_url TEXT, image_url TEXT,
    price TEXT, currency TEXT, quantity TEXT, availability_status TEXT, price_unit TEXT,
    minimum_order_quantity TEXT, price_observed_at TEXT, created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL, last_seen_at TEXT NOT NULL
);
CREATE INDEX offers_source ON offers(source_id);
CREATE INDEX offers_product ON offers(product_id);
CREATE TABLE offer_keys(
    source_id TEXT NOT NULL REFERENCES sources(id), identity_key TEXT NOT NULL,
    offer_id TEXT NOT NULL REFERENCES offers(id), PRIMARY KEY(source_id,identity_key)
);
CREATE TABLE offer_history(
    id TEXT PRIMARY KEY, offer_id TEXT NOT NULL REFERENCES offers(id),
    parsing_run_id TEXT REFERENCES parsing_runs(id), price TEXT, currency TEXT, quantity TEXT,
    availability_status TEXT, price_unit TEXT, minimum_order_quantity TEXT,
    price_kind TEXT NOT NULL, raw_price TEXT, observed_at TEXT NOT NULL,
    provenance TEXT NOT NULL, UNIQUE(offer_id,observed_at)
);
CREATE INDEX history_time ON offer_history(offer_id,observed_at);
CREATE TABLE watchlist(
    id TEXT PRIMARY KEY, product_id TEXT REFERENCES products(id), offer_id TEXT REFERENCES offers(id),
    target_price TEXT, target_currency TEXT, monitoring_interval INTEGER NOT NULL CHECK(monitoring_interval>=60),
    is_active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, last_checked_at TEXT,
    next_check_at TEXT NOT NULL, is_running INTEGER NOT NULL DEFAULT 0, last_error TEXT,
    CHECK((product_id IS NULL) != (offer_id IS NULL))
);
CREATE UNIQUE INDEX watch_offer ON watchlist(offer_id) WHERE offer_id IS NOT NULL;
CREATE UNIQUE INDEX watch_product ON watchlist(product_id) WHERE product_id IS NOT NULL;
CREATE INDEX watch_due ON watchlist(is_active,next_check_at);
CREATE TABLE parsing_errors(
    id TEXT PRIMARY KEY, parsing_run_id TEXT NOT NULL REFERENCES parsing_runs(id), page_url TEXT,
    stage TEXT NOT NULL, error_type TEXT NOT NULL, message TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX errors_run ON parsing_errors(parsing_run_id);
CREATE TABLE legacy_imports(origin TEXT PRIMARY KEY, imported_at TEXT NOT NULL);
INSERT INTO schema_migrations VALUES(1, strftime('%Y-%m-%dT%H:%M:%f+00:00','now'));
"""

MIGRATIONS = {
    1: SCHEMA,
    2: """
        CREATE INDEX runs_source_started ON parsing_runs(source_id,started_at DESC);
        CREATE INDEX offers_latest ON offers(last_seen_at DESC);
        INSERT INTO schema_migrations VALUES(2, strftime('%Y-%m-%dT%H:%M:%f+00:00','now'));
    """,
    3: """
        ALTER TABLE offers ADD COLUMN manufacturer TEXT;
        ALTER TABLE offers ADD COLUMN old_price TEXT;
        ALTER TABLE offers ADD COLUMN discount_percent TEXT;
        ALTER TABLE offers ADD COLUMN delivery_cost TEXT;
        ALTER TABLE offer_history ADD COLUMN old_price TEXT;
        ALTER TABLE offer_history ADD COLUMN discount_percent TEXT;
        ALTER TABLE offer_history ADD COLUMN delivery_cost TEXT;
        CREATE INDEX history_run ON offer_history(offer_id, parsing_run_id);
        CREATE TABLE watch_checks(
            id TEXT PRIMARY KEY, watch_id TEXT REFERENCES watchlist(id) ON DELETE SET NULL,
            started_at TEXT NOT NULL, finished_at TEXT, error TEXT
        );
        CREATE INDEX check_history ON watch_checks(watch_id, started_at);
        CREATE TABLE watch_check_runs(
            check_id TEXT NOT NULL REFERENCES watch_checks(id),
            run_id TEXT NOT NULL REFERENCES parsing_runs(id), PRIMARY KEY(check_id, run_id)
        );
        CREATE TABLE product_searches(
            id TEXT PRIMARY KEY, query TEXT NOT NULL, run_ids TEXT NOT NULL,
            submission_errors TEXT NOT NULL, created_at TEXT NOT NULL
        );
        INSERT INTO schema_migrations VALUES(3, strftime('%Y-%m-%dT%H:%M:%f+00:00','now'));
    """,
}


def backup_database(path: Path) -> Path:
    destination = path.with_name(
        path.name + ".backup-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    )
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as original:
        with sqlite3.connect(destination) as backup:
            original.backup(backup)
    return destination


class Store:
    def __init__(self, path: Path | str):
        self.path = Path(path)

    @contextmanager
    def connection(self):
        conn = sqlite3.connect(self.path, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            if tables and "schema_migrations" not in tables:
                raise ValueError(
                    "Legacy database detected. Use a separate DATABASE_PATH and import-legacy."
                )
            if "schema_migrations" in tables:
                version = conn.execute(
                    "SELECT max(version) FROM schema_migrations"
                ).fetchone()[0]
                if version not in MIGRATIONS:
                    raise ValueError(f"Unsupported schema version: {version}")
            else:
                version = 0
            if version == max(MIGRATIONS):
                return
            if version:
                backup_database(self.path)
            for number in sorted(MIGRATIONS):
                if number <= version:
                    continue
                statement = ""
                for line in MIGRATIONS[number].splitlines(keepends=True):
                    statement += line
                    if sqlite3.complete_statement(statement):
                        conn.execute(statement)
                        statement = ""
            conn.commit()
            conn.execute("PRAGMA journal_mode=WAL")

    def rows(self, sql: str, params=()) -> list[dict]:
        with self.connection() as conn:
            return [dict(row) for row in conn.execute(sql, params)]

    def one(self, table: str, identifier: str) -> dict:
        if table not in {"sources", "offers", "products", "parsing_runs", "watchlist"}:
            raise ValueError("Unsupported table")
        rows = self.rows(f"SELECT * FROM {table} WHERE id=?", (identifier,))
        if not rows:
            raise KeyError(f"{table}: {identifier} not found")
        return rows[0]

    def source(
        self, name: str, url: str, is_active=True, mode="extended", identifier=None
    ) -> dict:
        from urllib.parse import urlsplit

        url = normalize_url(url)
        now = utcnow()
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if identifier:
                self.one("sources", identifier)
                if conn.execute(
                    "SELECT 1 FROM parsing_runs WHERE source_id=? AND status IN ('pending','running')",
                    (identifier,),
                ).fetchone():
                    raise ValueError("Source is currently being parsed")
                conn.execute(
                    "UPDATE sources SET name=?,url=?,domain=?,is_active=?,mode=?,updated_at=? WHERE id=?",
                    (
                        name,
                        url,
                        urlsplit(url).hostname,
                        is_active,
                        mode,
                        now,
                        identifier,
                    ),
                )
            else:
                identifier = str(uuid4())
                conn.execute(
                    "INSERT INTO sources(id,name,url,domain,is_active,mode,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
                    (
                        identifier,
                        name,
                        url,
                        urlsplit(url).hostname,
                        is_active,
                        mode,
                        now,
                        now,
                    ),
                )
        return self.one("sources", identifier)

    def create_run(self, source_id: str, watch_check_id: str | None = None) -> dict:
        identifier = str(uuid4())
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            source = conn.execute(
                "SELECT is_active FROM sources WHERE id=?", (source_id,)
            ).fetchone()
            if source is None:
                raise KeyError("Source not found")
            if not source[0]:
                raise ValueError("Source is disabled")
            conn.execute(
                "INSERT INTO parsing_runs(id,source_id,status,started_at) VALUES(?,?,'pending',?)",
                (identifier, source_id, utcnow()),
            )
            if watch_check_id:
                conn.execute(
                    "INSERT INTO watch_check_runs VALUES(?,?)",
                    (watch_check_id, identifier),
                )
        return self.one("parsing_runs", identifier)

    def error(self, run_id: str, url: str | None, stage: str, error: Exception):
        logger.warning("run=%s stage=%s url=%s error=%s", run_id, stage, url, error)
        with self.connection() as conn:
            conn.execute(
                "INSERT INTO parsing_errors VALUES(?,?,?,?,?,?,?)",
                (
                    str(uuid4()),
                    run_id,
                    url,
                    stage,
                    type(error).__name__,
                    str(error)[:2000],
                    utcnow(),
                ),
            )
            conn.execute(
                "UPDATE parsing_runs SET errors_count=errors_count+1,error_message=? WHERE id=?",
                (str(error)[:1000], run_id),
            )

    def save_observation(
        self,
        source_id: str,
        run_id: str | None,
        item: dict,
        observed_at: str | None = None,
        provenance: dict | None = None,
        offer_id: str | None = None,
        connection=None,
        count_for_run=False,
    ) -> dict:
        if connection is None:
            with self.connection() as conn:
                conn.execute("BEGIN IMMEDIATE")
                return self.save_observation(
                    source_id,
                    run_id,
                    item,
                    observed_at,
                    provenance,
                    offer_id,
                    conn,
                    count_for_run,
                )
        conn = connection
        now = observed_at or utcnow()
        stamp = datetime.fromisoformat(now)
        if stamp.tzinfo is None:
            raise ValueError("Observation timestamp must include a timezone")
        now = stamp.astimezone(timezone.utc).isoformat(timespec="microseconds")
        keys = identity_keys(item)
        matches = {
            row[0]
            for key in keys
            for row in conn.execute(
                "SELECT offer_id FROM offer_keys WHERE source_id=? AND identity_key=?",
                (source_id, key),
            )
        }
        if offer_id:
            if (
                conn.execute("SELECT 1 FROM offers WHERE id=?", (offer_id,)).fetchone()
                is None
            ):
                raise KeyError("Offer not found")
            matches.add(offer_id)
        if len(matches) > 1:
            raise ValueError("Conflicting offer identity; manual review required")
        identifier = next(iter(matches), str(uuid4()))
        old = conn.execute("SELECT * FROM offers WHERE id=?", (identifier,)).fetchone()
        if old and old["source_id"] != source_id:
            raise ValueError("Offer belongs to another source")
        if (
            old
            and item.get("product_url")
            and old["product_url"]
            and item["product_url"] != old["product_url"]
        ):
            if not (
                item.get("external_id") and item["external_id"] == old["external_id"]
            ):
                raise ValueError(
                    "Offer URLs disagree for the same identity; manual review required"
                )
        if (
            count_for_run
            and conn.execute(
                "SELECT 1 FROM offer_history WHERE offer_id=? AND parsing_run_id=?",
                (identifier, run_id),
            ).fetchone()
        ):
            return {"id": identifier, "created": False, "duplicate": True}
        created = old is None
        if created:
            product_id = item.get("logical_product_id") or str(uuid4())
            conn.execute(
                "INSERT OR IGNORE INTO products(id,name,description,article,manufacturer,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                (
                    product_id,
                    item.get("name"),
                    item.get("description"),
                    item.get("article"),
                    item.get("manufacturer"),
                    now,
                    now,
                ),
            )
            conn.execute(
                "INSERT INTO offers(id,product_id,source_id,created_at,updated_at,last_seen_at) VALUES(?,?,?,?,?,?)",
                (identifier, product_id, source_id, now, now, now),
            )
        for key in keys:
            conn.execute(
                "INSERT OR IGNORE INTO offer_keys VALUES(?,?,?)",
                (source_id, key, identifier),
            )
        fields = (
            "price",
            "currency",
            "quantity",
            "availability_status",
            "price_unit",
            "minimum_order_quantity",
            "price_kind",
            "raw_price",
            "old_price",
            "discount_percent",
            "delivery_cost",
        )
        history_values = [item.get(field) for field in fields]
        previous = conn.execute(
            "SELECT * FROM offer_history WHERE offer_id=? AND observed_at=?",
            (identifier, now),
        ).fetchone()
        if previous:
            amounts = {
                "price",
                "quantity",
                "minimum_order_quantity",
                "old_price",
                "discount_percent",
                "delivery_cost",
            }
            for field, value in zip(fields, history_values, strict=True):
                stored = previous[field]
                if field in amounts and stored is not None and value is not None:
                    stored, value = Decimal(stored), Decimal(value)
                if stored != value:
                    raise ValueError("Conflicting observation at the same timestamp")
            return {"id": identifier, "created": False, "duplicate": True}
        conn.execute(
            """INSERT INTO offer_history(
                id,offer_id,parsing_run_id,price,currency,quantity,availability_status,price_unit,
                minimum_order_quantity,price_kind,raw_price,old_price,discount_percent,delivery_cost,observed_at,provenance
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                str(uuid4()),
                identifier,
                run_id,
                *history_values,
                now,
                json.dumps(provenance or {"origin": "visual"}, ensure_ascii=False),
            ),
        )
        if old is None or now >= old["last_seen_at"]:
            static_fields = (
                "name",
                "article",
                "description",
                "product_url",
                "image_url",
                "external_id",
                "manufacturer",
            )
            assignments = ",".join(f"{key}=COALESCE(?,{key})" for key in static_fields)
            conn.execute(
                f"UPDATE offers SET {assignments},quantity=?,availability_status=?,updated_at=?,last_seen_at=? WHERE id=?",
                (
                    *(item.get(key) for key in static_fields),
                    item.get("quantity"),
                    item.get("availability_status"),
                    now,
                    now,
                    identifier,
                ),
            )
        if (
            item.get("price") is not None
            and item.get("price_kind") == "exact"
            and (
                old is None
                or not old["price_observed_at"]
                or now >= old["price_observed_at"]
            )
        ):
            conn.execute(
                "UPDATE offers SET price=?,currency=?,price_unit=?,minimum_order_quantity=?,old_price=?,discount_percent=?,delivery_cost=?,price_observed_at=? WHERE id=?",
                (
                    item["price"],
                    item.get("currency"),
                    item.get("price_unit"),
                    item.get("minimum_order_quantity"),
                    item.get("old_price"),
                    item.get("discount_percent"),
                    item.get("delivery_cost"),
                    now,
                    identifier,
                ),
            )
        if count_for_run:
            counter = "products_created" if created else "products_updated"
            conn.execute(
                f"UPDATE parsing_runs SET products_found=products_found+1,{counter}={counter}+1 WHERE id=?",
                (run_id,),
            )
        logger.info(
            "%s offer=%s source=%s",
            "Created" if created else "Updated",
            identifier,
            source_id,
        )
        return {"id": identifier, "created": created, "duplicate": False}

    def history(self, offer_id: str) -> list[dict]:
        self.one("offers", offer_id)
        return self.rows(
            "SELECT * FROM offer_history WHERE offer_id=? ORDER BY observed_at",
            (offer_id,),
        )

    def watch(self, values: dict, identifier: str | None = None) -> dict:
        target_table = "offers" if values.get("offer_id") else "products"
        self.one(target_table, values.get("offer_id") or values["product_id"])
        now = utcnow()
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if identifier:
                old = self.one("watchlist", identifier)
                if old["is_running"]:
                    raise ValueError("Monitoring task is running")
                conn.execute(
                    """UPDATE watchlist SET product_id=?,offer_id=?,target_price=?,target_currency=?,
                             monitoring_interval=?,is_active=?,next_check_at=? WHERE id=?""",
                    (
                        values.get("product_id"),
                        values.get("offer_id"),
                        values.get("target_price"),
                        values.get("target_currency"),
                        values["monitoring_interval"],
                        values["is_active"],
                        now,
                        identifier,
                    ),
                )
            else:
                identifier = str(uuid4())
                conn.execute(
                    """INSERT INTO watchlist(id,product_id,offer_id,target_price,target_currency,
                             monitoring_interval,is_active,created_at,next_check_at) VALUES(?,?,?,?,?,?,?,?,?)""",
                    (
                        identifier,
                        values.get("product_id"),
                        values.get("offer_id"),
                        values.get("target_price"),
                        values.get("target_currency"),
                        values["monitoring_interval"],
                        values["is_active"],
                        now,
                        now,
                    ),
                )
        return self.one("watchlist", identifier)
