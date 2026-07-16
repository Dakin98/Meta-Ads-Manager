"""SQLite-backed state tracking: which campaigns/ad sets/ads belong to which
phase of which product's test, their latest metrics, and evaluation winners.

This is what lets `evaluate` commands be re-run safely, and lets a later
phase look up "what won phase N" without the caller having to pass IDs
around by hand.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from .models import Ad, AdSet, AdWithMetrics, Phase

SCHEMA = """
CREATE TABLE IF NOT EXISTS phases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    phase_number INTEGER NOT NULL,
    product_key TEXT NOT NULL,
    meta_campaign_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'created',
    parent_phase_id INTEGER REFERENCES phases(id),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS adsets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    phase_id INTEGER NOT NULL REFERENCES phases(id),
    meta_adset_id TEXT NOT NULL,
    batch_index INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'ACTIVE'
);

CREATE TABLE IF NOT EXISTS ads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    adset_id INTEGER NOT NULL REFERENCES adsets(id),
    meta_ad_id TEXT NOT NULL,
    meta_creative_id TEXT NOT NULL,
    variant_label TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    is_winner INTEGER NOT NULL DEFAULT 0,
    creative_meta TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ad_id INTEGER NOT NULL REFERENCES ads(id),
    impressions INTEGER NOT NULL,
    clicks INTEGER NOT NULL,
    ctr REAL NOT NULL,
    spend REAL NOT NULL,
    fetched_at TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ad_from_row(row: sqlite3.Row) -> Ad:
    d = dict(row)
    return Ad(
        id=d["id"],
        adset_id=d["adset_id"],
        meta_ad_id=d["meta_ad_id"],
        meta_creative_id=d["meta_creative_id"],
        variant_label=d["variant_label"],
        status=d["status"],
        is_winner=bool(d["is_winner"]),
        creative_meta=json.loads(d["creative_meta"]),
    )


class Store:
    def __init__(self, db_path: str):
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    @contextmanager
    def _cursor(self):
        cur = self._conn.cursor()
        try:
            yield cur
            self._conn.commit()
        finally:
            cur.close()

    # -- phases ------------------------------------------------------------

    def create_phase(
        self,
        *,
        phase_number: int,
        product_key: str,
        meta_campaign_id: str,
        parent_phase_id: int | None = None,
    ) -> Phase:
        with self._cursor() as cur:
            cur.execute(
                """INSERT INTO phases
                   (phase_number, product_key, meta_campaign_id, status, parent_phase_id, created_at)
                   VALUES (?, ?, ?, 'created', ?, ?)""",
                (phase_number, product_key, meta_campaign_id, parent_phase_id, _now()),
            )
            phase_id = cur.lastrowid
        return self.get_phase(phase_id)

    def get_phase(self, phase_id: int) -> Phase:
        row = self._conn.execute("SELECT * FROM phases WHERE id = ?", (phase_id,)).fetchone()
        if row is None:
            raise KeyError(f"No phase with id {phase_id}")
        return Phase(**dict(row))

    def latest_phase(self, product_key: str, phase_number: int) -> Phase | None:
        row = self._conn.execute(
            """SELECT * FROM phases WHERE product_key = ? AND phase_number = ?
               ORDER BY id DESC LIMIT 1""",
            (product_key, phase_number),
        ).fetchone()
        return Phase(**dict(row)) if row else None

    def set_phase_status(self, phase_id: int, status: str) -> None:
        with self._cursor() as cur:
            cur.execute("UPDATE phases SET status = ? WHERE id = ?", (status, phase_id))

    # -- adsets ------------------------------------------------------------

    def add_adset(self, *, phase_id: int, meta_adset_id: str, batch_index: int = 0) -> AdSet:
        with self._cursor() as cur:
            cur.execute(
                "INSERT INTO adsets (phase_id, meta_adset_id, batch_index) VALUES (?, ?, ?)",
                (phase_id, meta_adset_id, batch_index),
            )
            adset_id = cur.lastrowid
        row = self._conn.execute("SELECT * FROM adsets WHERE id = ?", (adset_id,)).fetchone()
        return AdSet(**dict(row))

    def set_adset_status(self, adset_id: int, status: str) -> None:
        with self._cursor() as cur:
            cur.execute("UPDATE adsets SET status = ? WHERE id = ?", (status, adset_id))

    # -- ads -----------------------------------------------------------------

    def add_ad(
        self,
        *,
        adset_id: int,
        meta_ad_id: str,
        meta_creative_id: str,
        variant_label: str,
        creative_meta: dict | None = None,
    ) -> Ad:
        with self._cursor() as cur:
            cur.execute(
                """INSERT INTO ads (adset_id, meta_ad_id, meta_creative_id, variant_label, creative_meta)
                   VALUES (?, ?, ?, ?, ?)""",
                (adset_id, meta_ad_id, meta_creative_id, variant_label, json.dumps(creative_meta or {})),
            )
            ad_id = cur.lastrowid
        row = self._conn.execute("SELECT * FROM ads WHERE id = ?", (ad_id,)).fetchone()
        return _ad_from_row(row)

    def set_ad_status(self, ad_id: int, status: str, is_winner: bool | None = None) -> None:
        with self._cursor() as cur:
            if is_winner is None:
                cur.execute("UPDATE ads SET status = ? WHERE id = ?", (status, ad_id))
            else:
                cur.execute(
                    "UPDATE ads SET status = ?, is_winner = ? WHERE id = ?",
                    (status, int(is_winner), ad_id),
                )

    def record_metric(self, *, ad_id: int, impressions: int, clicks: int, ctr: float, spend: float) -> None:
        with self._cursor() as cur:
            cur.execute(
                """INSERT INTO metrics (ad_id, impressions, clicks, ctr, spend, fetched_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (ad_id, impressions, clicks, ctr, spend, _now()),
            )

    def ads_with_latest_metrics(self, phase_id: int) -> list[AdWithMetrics]:
        rows = self._conn.execute(
            """
            SELECT a.*, s.batch_index AS batch_index,
                   COALESCE(m.impressions, 0) AS impressions,
                   COALESCE(m.clicks, 0) AS clicks,
                   COALESCE(m.ctr, 0.0) AS ctr,
                   COALESCE(m.spend, 0.0) AS spend
            FROM ads a
            JOIN adsets s ON s.id = a.adset_id
            LEFT JOIN metrics m ON m.id = (
                SELECT id FROM metrics WHERE ad_id = a.id ORDER BY id DESC LIMIT 1
            )
            WHERE s.phase_id = ?
            ORDER BY s.batch_index, a.id
            """,
            (phase_id,),
        ).fetchall()
        result = []
        for row in rows:
            d = dict(row)
            result.append(
                AdWithMetrics(
                    ad=_ad_from_row(row),
                    batch_index=d["batch_index"],
                    impressions=d["impressions"],
                    clicks=d["clicks"],
                    ctr=d["ctr"],
                    spend=d["spend"],
                )
            )
        return result

    def winners(self, phase_id: int) -> list[Ad]:
        rows = self._conn.execute(
            "SELECT * FROM ads WHERE is_winner = 1 AND adset_id IN (SELECT id FROM adsets WHERE phase_id = ?)",
            (phase_id,),
        ).fetchall()
        return [_ad_from_row(r) for r in rows]
