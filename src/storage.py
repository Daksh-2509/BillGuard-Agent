"""SQLite persistence for BillGuard (``data/billguard.db``).

Rollback-safe transactions + a **commit-time kill guard**:

- explicit ``BEGIN IMMEDIATE`` ... ``COMMIT`` / ``ROLLBACK``;
- any exception in the body rolls back;
- ``kill_check`` (optional callable) is invoked **immediately inside the
  transaction, immediately before COMMIT**, for *every* write transaction;
- if ``kill_check()`` returns truthy **or raises**, the transaction is rolled
  back and nothing is committed (truthy -> :class:`KillCheckTriggered`).

Money is stored as exact decimal TEXT, never float. Windows PowerShell safe.
"""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Callable, Iterator

from src.models import BillRecord

KillCheck = Callable[[], bool]

SCHEMA = """
CREATE TABLE IF NOT EXISTS bills (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    vendor      TEXT NOT NULL,
    amount      TEXT NOT NULL,              -- exact decimal string
    currency    TEXT NOT NULL DEFAULT 'USD',
    bill_date   TEXT,                        -- ISO-8601 date or NULL
    category    TEXT,
    account_ref TEXT,
    source      TEXT,
    created_at  TEXT NOT NULL                -- ISO-8601 UTC
);
CREATE INDEX IF NOT EXISTS idx_bills_vendor ON bills(vendor);
CREATE INDEX IF NOT EXISTS idx_bills_vendor_currency ON bills(vendor, currency);
"""


class KillCheckTriggered(RuntimeError):
    """Raised when ``kill_check`` reports kill immediately before commit.

    The transaction has already been rolled back; nothing was committed.
    """


def _decimal(value: Any) -> Decimal:
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        # exact float -> Decimal via repr string, never binary artifacts
        return Decimal(str(value))
    try:
        return Decimal(str(value).strip())
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"not a decimal amount: {value!r}") from exc


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _iso_date(value: date | str | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


class Storage:
    """SQLite ledger with rollback-safe transactions and kill guard."""

    def __init__(
        self,
        db_path: str | os.PathLike[str],
        *,
        kill_check: KillCheck | None = None,
    ) -> None:
        self.db_path = os.fspath(db_path)
        self.kill_check = kill_check
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path, isolation_level=None)  # explicit txn control
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._init_schema()

    # -- lifecycle --------------------------------------------------------
    def _init_schema(self) -> None:
        # Schema bootstrap in autocommit (executescript manages its own
        # transaction); idempotent CREATE TABLE IF NOT EXISTS.
        self._conn.executescript(SCHEMA)

    def close(self) -> None:
        try:
            self._conn.close()
        except sqlite3.Error:
            pass

    def __enter__(self) -> "Storage":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    @property
    def connection(self) -> sqlite3.Connection:
        return self._conn

    # -- transactions -----------------------------------------------------
    @contextmanager
    def transaction(self, kill_check: KillCheck | None = None) -> Iterator[sqlite3.Connection]:
        """Atomic write transaction with commit-time kill guard.

        ``BEGIN IMMEDIATE`` ... body ... **kill_check()** ... ``COMMIT``.
        On ANY failure (body exception, kill, kill_check raising, commit
        error) -> ``ROLLBACK`` and re-raise. kill_check ordering is
        immediately inside the transaction, immediately before COMMIT.
        """
        kill = kill_check if kill_check is not None else self.kill_check
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
            # --- commit-time kill guard: immediately inside txn, before COMMIT ---
            killed = False
            if kill is not None:
                killed = bool(kill())  # if kill_check raises, we roll back below
            if killed:
                raise KillCheckTriggered(
                    "kill_check returned truthy immediately before commit; transaction rolled back"
                )
            conn.execute("COMMIT")
        except BaseException:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise

    # -- writes -----------------------------------------------------------
    def add_bill(self, record: BillRecord | dict[str, Any], *, kill_check: KillCheck | None = None) -> BillRecord:
        """Insert one bill inside a guarded atomic transaction."""
        rec = record if isinstance(record, BillRecord) else BillRecord.model_validate(record)
        created_at = rec.created_at.isoformat() if rec.created_at.tzinfo else rec.created_at.replace(tzinfo=timezone.utc).isoformat()
        with self.transaction(kill_check=kill_check) as conn:
            cur = conn.execute(
                """
                INSERT INTO bills (vendor, amount, currency, bill_date, category, account_ref, source, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rec.vendor,
                    str(rec.amount),
                    rec.currency,
                    _iso_date(rec.bill_date),
                    rec.category,
                    rec.account_ref,
                    rec.source,
                    created_at,
                ),
            )
            new_id = int(cur.lastrowid)
        return rec.model_copy(update={"id": new_id})

    # -- reads ------------------------------------------------------------
    def get_bill(self, bill_id: int) -> BillRecord | None:
        row = self._conn.execute("SELECT * FROM bills WHERE id = ?", (bill_id,)).fetchone()
        return _row_to_bill(row) if row is not None else None

    def list_bills(
        self,
        *,
        vendor: str | None = None,
        currency: str | None = None,
        limit: int | None = None,
    ) -> list[BillRecord]:
        sql = "SELECT * FROM bills"
        clauses: list[str] = []
        params: list[Any] = []
        if vendor is not None:
            clauses.append("lower(trim(vendor)) = lower(trim(?))")
            params.append(vendor)
        if currency is not None:
            clauses.append("upper(trim(currency)) = upper(trim(?))")
            params.append(currency)
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY (bill_date IS NULL), bill_date, created_at, id"
        if limit is not None:
            sql += " LIMIT ?"
            params.append(int(limit))
        rows = self._conn.execute(sql, params).fetchall()
        return [_row_to_bill(r) for r in rows]

    def count_bills(self) -> int:
        return int(self._conn.execute("SELECT COUNT(*) FROM bills").fetchone()[0])

    # -- price-hike lookup ------------------------------------------------
    def check_price_hike(
        self,
        vendor: str,
        current_amount: Decimal | int | float | str,
        *,
        currency: str = "USD",
        min_increase_pct: Decimal | int | float | str = Decimal("0"),
        exclude_id: int | None = None,
    ) -> dict[str, Any] | None:
        """Compare ``current_amount`` against historical bills for ``vendor``.

        Returns ``None`` if no prior history exists. Otherwise a dict:
        ``count``, ``previous_amount``, ``previous_date``, ``baseline``,
        ``historical_min``, ``historical_max``, ``historical_avg``,
        ``delta``, ``percent_change``, ``is_hike``, ``is_new_max``.

        ``baseline`` = most recent prior bill (by bill_date, then created_at,
        then id); ``is_hike`` = current exceeds baseline by at least
        ``min_increase_pct`` percent; ``is_new_max`` = current exceeds every
        historical amount. The current bill is never its own baseline.
        """
        current = _decimal(current_amount)
        threshold = _decimal(min_increase_pct)
        cur_currency = currency.strip().upper()

        sql = """
            SELECT id, amount, bill_date, created_at FROM bills
            WHERE lower(trim(vendor)) = lower(trim(?)) AND upper(trim(currency)) = ?
        """
        params: list[Any] = [vendor, cur_currency]
        if exclude_id is not None:
            sql += " AND id != ?"
            params.append(int(exclude_id))
        sql += " ORDER BY (bill_date IS NULL), bill_date, created_at, id"

        rows = self._conn.execute(sql, params).fetchall()
        if not rows:
            return None

        historical = [_decimal(r["amount"]) for r in rows]
        last_row = rows[-1]
        previous_amount = _decimal(last_row["amount"])
        previous_date = last_row["bill_date"]

        count = len(historical)
        historical_min = min(historical)
        historical_max = max(historical)
        historical_avg = sum(historical, Decimal("0")) / Decimal(count)

        delta = current - previous_amount
        if previous_amount != 0:
            percent_change: Decimal | None = (delta / previous_amount) * Decimal("100")
        else:
            percent_change = None

        required = previous_amount * (Decimal("1") + threshold / Decimal("100"))
        is_hike = current > required
        is_new_max = current > historical_max

        return {
            "vendor": vendor,
            "currency": cur_currency,
            "current_amount": current,
            "count": count,
            "previous_amount": previous_amount,
            "previous_date": previous_date,
            "baseline": previous_amount,
            "historical_min": historical_min,
            "historical_max": historical_max,
            "historical_avg": historical_avg,
            "delta": delta,
            "percent_change": percent_change,
            "is_hike": is_hike,
            "is_new_max": is_new_max,
        }


def _row_to_bill(row: sqlite3.Row) -> BillRecord:
    bill_date = date.fromisoformat(row["bill_date"]) if row["bill_date"] else None
    created_raw = row["created_at"]
    try:
        created_at = datetime.fromisoformat(created_raw)
    except (TypeError, ValueError):
        created_at = datetime.now(timezone.utc)
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    return BillRecord(
        id=int(row["id"]),
        vendor=row["vendor"],
        amount=_decimal(row["amount"]),
        currency=row["currency"],
        bill_date=bill_date,
        category=row["category"],
        account_ref=row["account_ref"],
        source=row["source"],
        created_at=created_at,
    )
