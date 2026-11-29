# services/strategy_book_reconcile.py
"""Catch the strategy book up with fills the order-update feed never delivered.

Fork-only (SKYSHIELD_PATCHES.md, 2026-11-27). The book (database/strategy_book_db.py)
records which strategy placed each order at ``order.placed`` and books its fills
only when an ``order.update`` event arrives. When that feed is down, the fills are
lost for good:

* 27 Nov 2026, acc4: the bot's morning login resumed the existing Kotak session,
  the order-update adapter never started, and none of the day's ten orders was
  booked;
* 23 Nov 2026, acc4: the feed dropped at 15:14:39 IST and reconnected at
  15:15:43, and the NDS roll filled at 15:15:20, inside the gap.

A carried leg closed after such a gap reads as a "mismatch", so the Positions
page falls back to the broker's since-settlement P&L. Worse, a missed entry
turns the later exit into a new opposite position in the book.

This pass replays, through the book's own ``apply_fill``, every tagged order
whose filled quantity is larger than what the book applied. Fills come from the
ledger (``tradebook_fills``, written by the 15:40 capture) and, for orders the
ledger does not have yet, today's broker tradebook. It is idempotent: an order
already booked contributes nothing.

``plan_replay`` is pure and unit-tested; ``reconcile_strategy_book`` does the
I/O and never raises.
"""

import threading
import time
from datetime import datetime, timedelta
from typing import Any

from utils.logging import get_logger

logger = get_logger(__name__)

_EPS = 1e-9
# Tags older than this are not looked at (the book prunes tags after 30 days).
LOOKBACK_DAYS = 14
# The attribution endpoint is read on every Positions refresh; one pass a minute
# is plenty.
THROTTLE_SECONDS = 60

_last_run = 0.0
_run_lock = threading.Lock()


def _f(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _aggregate(fills: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Per orderid: cumulative quantity, notional, action, first fill time."""
    out: dict[str, dict[str, Any]] = {}
    for fill in fills or []:
        oid = str(fill.get("orderid") or "").strip()
        qty = abs(_f(fill.get("quantity")))
        if not oid or qty <= _EPS:
            continue
        row = out.setdefault(
            oid,
            {
                "quantity": 0.0,
                "notional": 0.0,
                "action": str(fill.get("action") or "").upper(),
                "first": str(fill.get("timestamp") or ""),
            },
        )
        row["quantity"] += qty
        row["notional"] += qty * _f(fill.get("average_price"))
        ts = str(fill.get("timestamp") or "")
        if ts and (not row["first"] or ts < row["first"]):
            row["first"] = ts
    return out


def plan_replay(
    tags: list[dict[str, Any]],
    ledger_fills: list[dict[str, Any]],
    tradebook_fills: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Orders to replay, oldest first fill first.

    tags            [{orderid, applied_quantity}], the book's tagged orders
    ledger_fills    [{orderid, action, quantity, average_price, timestamp}]
    tradebook_fills same shape, today's broker tradebook

    The ledger is preferred per order; the tradebook only fills in orders the
    ledger does not have yet (today, before the 15:40 capture). Using both for
    one order would count its fills twice. Untagged orders are never returned:
    apply_fill would buffer them as pending fills for a tag that never comes.
    """
    applied = {str(t.get("orderid")): _f(t.get("applied_quantity")) for t in tags or []}
    ledger = _aggregate(ledger_fills)
    tradebook = _aggregate(tradebook_fills)
    plan = []
    for oid, done in applied.items():
        agg = ledger.get(oid) or tradebook.get(oid)
        if not agg or agg["action"] not in ("BUY", "SELL"):
            continue
        if agg["quantity"] - done <= _EPS:
            continue
        plan.append(
            {
                "orderid": oid,
                "filled_quantity": agg["quantity"],
                "average_price": agg["notional"] / agg["quantity"],
                "action": agg["action"],
                "first_fill": agg["first"],
            }
        )
    plan.sort(key=lambda p: (p["first_fill"], p["orderid"]))
    return plan


def _ledger_fills(orderids: list[str]) -> list[dict[str, Any]]:
    from database.pnl_db import PnlTrade, db_session

    if not orderids:
        return []
    try:
        rows = db_session.query(PnlTrade).filter(PnlTrade.orderid.in_(orderids)).all()
        return [
            {
                "orderid": r.orderid,
                "action": r.action,
                "quantity": r.quantity,
                "average_price": r.average_price,
                "timestamp": r.trade_timestamp.isoformat(sep=" ") if r.trade_timestamp else "",
            }
            for r in rows
        ]
    finally:
        db_session.remove()


def _tradebook_fills(auth_token: str | None, broker: str | None) -> list[dict[str, Any]]:
    """Today's broker tradebook, read with the direct (auth_token, broker) call so
    analyzer mode can never route it to sandbox trades (as the daily capture does)."""
    if not auth_token or not broker:
        return []
    from database.pnl_db import parse_trade_timestamp
    from services.tradebook_service import get_tradebook

    success, response, _status = get_tradebook(auth_token=auth_token, broker=broker)
    if not success:
        return []
    out = []
    for trade in response.get("data") or []:
        ts = parse_trade_timestamp(trade.get("timestamp"), fallback=None)
        out.append(
            {
                "orderid": trade.get("orderid"),
                "action": trade.get("action"),
                "quantity": trade.get("quantity"),
                "average_price": trade.get("average_price"),
                "timestamp": ts.isoformat(sep=" ") if ts else "",
            }
        )
    return out


def reconcile_strategy_book(
    auth_token: str | None = None, broker: str | None = None, force: bool = False
) -> dict[str, Any]:
    """Replay missed fills into the strategy book. Never raises.

    Throttled to one pass per THROTTLE_SECONDS unless ``force``; a pass already
    running is skipped, not waited for.
    """
    global _last_run
    if not force and time.monotonic() - _last_run < THROTTLE_SECONDS:
        return {"status": "skipped", "reason": "throttled"}
    if not _run_lock.acquire(blocking=False):
        return {"status": "skipped", "reason": "running"}
    try:
        _last_run = time.monotonic()
        from database import strategy_book_db as book

        since = datetime.now() - timedelta(days=LOOKBACK_DAYS)
        tags = book.list_order_tags_since(since)
        orderids = [t["orderid"] for t in tags]
        plan = plan_replay(tags, _ledger_fills(orderids), _tradebook_fills(auth_token, broker))
        if not plan:
            return {"status": "ok", "replayed": 0}

        session_day = book._session_date()
        by_oid = {t["orderid"]: t for t in tags}
        replayed = 0
        for item in plan:
            result = book.apply_fill(
                item["orderid"], item["filled_quantity"], item["average_price"], item["action"]
            )
            if not result:
                continue
            replayed += 1
            fill_day = str(item["first_fill"])[:10]
            if fill_day and fill_day < session_day:
                # A fill from an earlier session booked now is stamped with
                # today's date; give the leg back the date of its last order.
                tag = by_oid[item["orderid"]]
                book.restore_leg_trade_date(
                    tag["user_id"], tag["strategy"], tag["symbol"], tag["exchange"], tag["product"]
                )
        logger.warning(
            f"Strategy book: replayed {replayed} missed fill(s) the order-update feed did not deliver"
        )
        return {"status": "ok", "replayed": replayed}
    except Exception:
        logger.exception("Strategy book reconcile failed")
        return {"status": "error"}
    finally:
        _run_lock.release()
