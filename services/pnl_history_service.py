# services/pnl_history_service.py
"""Compute-on-read realized P&L for the consolidated multi-day P&L feature.

Fork-only (SKYSHIELD_PATCHES.md). Backs the /api/v1/pnl/history and
/api/v1/pnl/import REST resources (restx_api/pnl_history.py).

No realized P&L is ever persisted: every request re-reads the raw fills
from db/tradebook.db and re-runs utils/pnl_fifo.py. Matches the intraday
PnL Tracker's own philosophy (blueprints/pnltracker.py) and the user's
explicit design call - "this is how zerodha or broker would be doing" -
extended from one trading day to an arbitrary date range.
"""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, time, timedelta, timezone
from time import monotonic
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_

from database.auth_db import get_auth_token_broker
from database.pnl_db import (
    MODES,
    VALID_SEGMENTS,
    PnlTrade,
    db_session,
    derive_segment,
    fill_exists,
    make_dedup_key,
    normalize_fno_exchange,
    parse_trade_timestamp,
)
from database.strategy_book_db import StrategyBookUnavailable, get_order_tag
from services.pnl_curve import VALID_BASES, build_curve, closes_needed_spans
from utils.httpx_client import get_httpx_client
from utils.keyed_locks import KeyedLocks
from utils.kotak_statement import normalize_company_name, normalize_statement_row
from utils.logging import get_logger
from utils.pnl_fifo import compute_realized_pnl, summarize_by_day
from utils.thread_safe_cache import LockedTTLCache

logger = get_logger(__name__)

# get_pnl_history's FIFO lookback (see fifo_lookback below): F&O contracts
# (and currency/commodity, also expiry-based) always expire well within a
# year, so a leg that's still open can't be older than this - unlike
# equity/mutual_fund holdings, which can genuinely be years old. Keeps the
# widened FIFO query from scanning the whole ledger for the common,
# expiry-bounded segments.
_FNO_LOOKBACK_DAYS = 365
_LONG_HOLD_SEGMENTS = ("equity", "mutual_fund")

_IST = ZoneInfo("Asia/Kolkata")

_MARKET_OPEN = time(9, 15)
_MARKET_CLOSE = time(15, 30)


def _market_is_open(now=None):
    """True on a weekday between the opening and closing bell (IST). Exchange
    holidays are not known here; on one a closed-market read and a live read
    price the same last close anyway for brokers whose quotes are sound."""
    now = now or datetime.now(_IST)
    return now.weekday() < 5 and _MARKET_OPEN <= now.time() < _MARKET_CLOSE


def _last_closes(api_key, wanted, today):
    """{(symbol, exchange): latest daily close on or before today} from the
    broker's daily history, the price the broker's own app shows once the
    market is shut. Instruments with no history are simply absent."""
    out = {}
    start = today - timedelta(days=10)
    for symbol, exchange in wanted:
        closes = _daily_closes(api_key, symbol, exchange, start, today)
        days = [d for d in closes if d <= today]
        if days:
            out[(symbol, exchange)] = closes[max(days)]
    return out


def _live_open_rows(api_key, end_date, segment=None):
    """What is open right now, valued at the live price while the market
    trades and at the latest daily close once it is shut: the source of the
    report's unrealized P&L.

    Equity comes from the broker's holdings, everything else (F&O, currency,
    commodity) from its position book, the way Zerodha Console's Unrealised
    view reads open holdings and positions. The FIFO replay of the ledger is
    deliberately not used here: it cannot see fills from before the ledger
    began and never sees an option settling at expiry, so it invents open
    positions that the broker does not hold.

    Each broker row is split into per-strategy slices by
    services/strategy_attribution.py (an unexplained remainder is untagged).
    Returns (rows, total_unrealized_or_None). The total is None - and rows
    empty - when the range ends before today (unrealized P&L exists only at
    the live price) or the broker rows cannot be read. A row whose price
    cannot be fetched carries ltp/unrealized_pnl of None and is left out of
    the total.
    """
    if end_date < datetime.now(_IST).date().isoformat():
        return [], None

    try:
        from services.holdings_service import get_holdings
        from services.positionbook_service import get_positionbook
        from services.quotes_service import get_multiquotes
        from services.strategy_attribution import KIND_HOLDINGS, KIND_POSITIONS, attribute

        try:
            from database.strategy_book_db import get_strategy_legs as _get_strategy_legs

            legs = _get_strategy_legs()
        except StrategyBookUnavailable:
            # Unknown ownership only costs the strategy label, not the P&L.
            legs = []

        ok, response, _status = get_holdings(api_key=api_key)
        if not ok:
            return [], None
        data = response.get("data")
        holdings = data.get("holdings") if isinstance(data, dict) else data
        holdings = holdings if isinstance(holdings, list) else []

        ok, response, _status = get_positionbook(api_key=api_key)
        if not ok:
            return [], None
        positions = response.get("data")
        positions = positions if isinstance(positions, list) else []
        # Equity is read from holdings only; an open intraday equity position
        # is squared off the same day and would double a same-day delivery buy.
        positions = [r for r in positions if derive_segment(r.get("exchange")) != "equity"]

        open_rows = []
        for kind, raw_rows in ((KIND_HOLDINGS, holdings), (KIND_POSITIONS, positions)):
            attributed = attribute(raw_rows, legs, kind)["rows"]
            for raw, row in zip(raw_rows, attributed, strict=True):
                if abs(row["quantity"]) <= 1e-9:
                    continue
                if segment and derive_segment(row["exchange"]) != segment:
                    continue
                open_rows.append((kind, raw, row))

        wanted = sorted({(row["symbol"], row["exchange"]) for _k, _r, row in open_rows})
        ltps = {}
        sources = {}
        if wanted:
            # Live quotes only while the market trades. Shut, some brokers'
            # quote feeds return prices that are not the session's close
            # (Kotak's did, 24 Oct 2026: CYIENT 1387.9 against a real 1233.0),
            # so the latest daily close is used, as the broker's own app does.
            if not _market_is_open():
                today = datetime.now(_IST).date()
                for key, close in _last_closes(api_key, wanted, today).items():
                    ltps[key] = close
                    sources[key] = "close"
            missing = [key for key in wanted if key not in ltps]
            if missing:
                ok, quotes, _status = get_multiquotes(
                    [{"symbol": sym, "exchange": exch} for sym, exch in missing], api_key=api_key
                )
                if ok:
                    for item in quotes.get("results", []):
                        quote = item.get("data")
                        if isinstance(quote, dict) and quote.get("ltp"):
                            key = (item.get("symbol"), item.get("exchange"))
                            ltps[key] = float(quote["ltp"])
                            sources[key] = "quote"

        rows = []
        total = 0.0
        for kind, raw, row in open_rows:
            key = (row["symbol"], row["exchange"])
            ltp = ltps.get(key)
            price_source = sources.get(key)
            if ltp is None:
                try:
                    ltp = float(raw.get("ltp")) or None
                except (TypeError, ValueError):
                    ltp = None
                price_source = "broker" if ltp is not None else None
            for part in row["slices"]:
                quantity = part["quantity"]
                if abs(quantity) <= 1e-9:
                    continue
                unrealized = None
                if ltp is not None:
                    unrealized = round((ltp - part["average_price"]) * quantity, 2)
                    total += unrealized
                rows.append(
                    {
                        "symbol": row["symbol"],
                        "exchange": row["exchange"],
                        "product": row["product"],
                        "source": kind,
                        "action": "BUY" if quantity > 0 else "SELL",
                        "quantity": abs(quantity),
                        "average_price": round(part["average_price"], 2),
                        "strategy": part["strategy"] if part["attributed"] else None,
                        "ltp": None if ltp is None else round(ltp, 2),
                        "price_source": price_source,
                        "unrealized_pnl": unrealized,
                    }
                )
        return rows, round(total, 2)
    except Exception:
        logger.exception("Could not read live holdings and positions for unrealized P&L")
        return [], None


def _parse_range_and_build_query(
    start_date, end_date, symbol=None, segment=None, strategy=None, fifo_lookback=False, mode="live"
):
    """Shared by get_pnl_history and get_pnl_trades: parse the date range,
    validate segment, and build the base PnlTrade query. Returns
    (error_response_or_None, query_or_None, start, end).

    strategy is a pre-filter, same as segment/symbol: applied to PnlTrade
    rows *before* get_pnl_history's FIFO matching ever runs, not threaded
    through utils/pnl_fifo.py's lot objects. A closed_trades/daily/scrip
    response filtered to one strategy is therefore already guaranteed
    single-strategy by construction - no ambiguity about which strategy a
    given closed lot (which can span two physical fills) belongs to,
    because only that one strategy's fills were ever in the query.

    fifo_lookback=True (get_pnl_history only) widens the query's lower
    bound past start_date: FIFO matching needs to see a position's actual
    entry fill even when it happened long before the requested range, or a
    sell that's really closing a months/years-old buy gets misread as
    opening a brand-new short and reports the wrong (often zero) realized
    P&L - Zerodha's own convention is to still book it. How far back
    depends on the segment: equity/mutual_fund get no lower bound at all
    (a holding can be years old); everything else (fno/currency/commodity,
    all expiry-based) is capped at _FNO_LOOKBACK_DAYS before end_date,
    since a still-open leg there can't be older than that. get_pnl_trades
    (raw historical fills, no FIFO involved) never sets this - it always
    wants the exact requested range.
    """
    try:
        start = datetime.strptime(start_date, "%Y-%m-%d")
        end = datetime.strptime(end_date, "%Y-%m-%d").replace(hour=23, minute=59, second=59)
    except ValueError:
        return (
            (False, {"status": "error", "message": "start_date/end_date must be YYYY-MM-DD"}, 400),
            None,
            None,
            None,
        )

    if segment and segment not in VALID_SEGMENTS:
        return (
            (
                False,
                {"status": "error", "message": f"segment must be one of {VALID_SEGMENTS}"},
                400,
            ),
            None,
            None,
            None,
        )

    if fifo_lookback:
        lookback_cutoff = end - timedelta(days=_FNO_LOOKBACK_DAYS)
        query = db_session.query(PnlTrade).filter(
            PnlTrade.trade_timestamp <= end,
            or_(
                PnlTrade.segment.in_(_LONG_HOLD_SEGMENTS),
                # Unknown/pre-migration segment: err on the side of
                # scanning more, not silently truncating a real position.
                PnlTrade.segment.is_(None),
                PnlTrade.trade_timestamp >= lookback_cutoff,
            ),
        )
    else:
        query = db_session.query(PnlTrade).filter(
            PnlTrade.trade_timestamp >= start, PnlTrade.trade_timestamp <= end
        )

    if symbol:
        query = query.filter(PnlTrade.symbol == symbol)
    if segment:
        # Filters on the stored segment column (derive_segment(), set once
        # at write time by both writers) rather than re-deriving from
        # exchange on every read. Safe as a pre-filter for get_pnl_history's
        # FIFO matching specifically because exchange - and therefore
        # segment, which is a pure function of it - is already part of the
        # FIFO grouping key (utils/pnl_fifo.py groups by
        # symbol+exchange); for get_pnl_trades it's just a plain row
        # filter with no matching involved at all.
        query = query.filter(PnlTrade.segment == segment)
    if strategy:
        query = query.filter(PnlTrade.strategy == strategy)
    # mode: "live" (default, so every existing report keeps showing only real
    # broker fills), "analyzer" (paper fills only) or "all".
    if mode and mode != "all":
        query = query.filter(PnlTrade.mode == mode)

    return None, query, start, end


def get_pnl_history(
    api_key: str,
    start_date: str,
    end_date: str,
    symbol: str | None = None,
    segment: str | None = None,
    strategy: str | None = None,
    mode: str = "live",
):
    """Realized P&L for one account over [start_date, end_date] (inclusive,
    "YYYY-MM-DD"), optionally narrowed to one symbol, one segment (one of
    database.pnl_db.VALID_SEGMENTS), and/or one strategy (a free-text name
    from database.strategy_book_db - see PnlTrade.strategy's docstring).

    Returns (success, response_dict, status_code) - same tuple shape as
    every other service in services/ (docs/design/27-service-layer).
    """
    auth_token, broker = get_auth_token_broker(api_key)
    if not auth_token:
        return False, {"status": "error", "message": "Invalid openalgo apikey"}, 403

    error, query, start, end = _parse_range_and_build_query(
        start_date, end_date, symbol=symbol, segment=segment, strategy=strategy, fifo_lookback=True,
        mode=mode,
    )
    if error:
        return error

    try:
        # Chronological order matters for FIFO correctness (utils/pnl_fifo.py
        # sorts again internally, but ties on an identical timestamp then
        # fall back to this insertion/id order rather than an arbitrary one).
        # fifo_lookback=True means these rows can reach back well before
        # start_date - deliberately, so a lot that opened long ago but
        # closed inside the requested range is matched against its real
        # entry fill rather than being misread as a brand-new position.
        rows = query.order_by(PnlTrade.trade_timestamp.asc(), PnlTrade.id.asc()).all()

        trades = [
            {
                "symbol": row.symbol,
                "exchange": row.exchange,
                "product": row.product,
                "segment": row.segment,
                "action": row.action,
                "quantity": row.quantity,
                "average_price": row.average_price,
                "trade_timestamp": row.trade_timestamp.isoformat(),
                "strategy": row.strategy,
                "mode": row.mode or "live",
            }
            for row in rows
        ]

        # FIFO per mode: a paper (analyzer) fill must never close a live lot.
        realized_lots, mode_of = [], {}
        for m in sorted({t["mode"] for t in trades}):
            part = compute_realized_pnl([t for t in trades if t["mode"] == m])
            realized_lots.extend(part.realized_lots)
            mode_of.update({id(lot): m for lot in part.realized_lots})
        result = SimpleNamespace(realized_lots=realized_lots)

        # Only report lots that actually closed within [start_date,
        # end_date] - fills from outside the range were pulled in solely so
        # FIFO could see a position's true entry (see
        # _parse_range_and_build_query's fifo_lookback docstring). A lot
        # that closed last year (or, for F&O, last month) is real,
        # correctly-computed P&L, just not part of *this* report; it will
        # show up when that lot's own date range is queried instead.
        lots_in_range = [
            lot
            for lot in result.realized_lots
            if lot.exit_timestamp and start_date <= str(lot.exit_timestamp)[:10] <= end_date
        ]
        daily = summarize_by_day(lots_in_range)
        # Open positions come from the live broker: none for a paper-only report.
        open_rows, total_unrealised = (
            ([], None) if mode == "analyzer" else _live_open_rows(api_key, end_date, segment)
        )

        # Raw-fill count inside the requested range specifically (not the
        # wider fifo_lookback query above) - matches what "N trades this
        # week" should mean to whoever's reading it.
        trade_count = sum(1 for row in rows if start <= row.trade_timestamp <= end)

        return (
            True,
            {
                "status": "success",
                "data": {
                    "start_date": start_date,
                    "end_date": end_date,
                    "mode": mode,
                    "total_realized_pnl": round(
                        sum(lot.realized_pnl for lot in lots_in_range), 2
                    ),
                    "trade_count": trade_count,
                    "daily": [
                        {
                            "date": day["date"],
                            "realized_pnl": round(day["realized_pnl"], 2),
                            "trade_count": day["trade_count"],
                        }
                        for day in daily
                    ],
                    "closed_trades": [
                        {
                            "symbol": lot.symbol,
                            "exchange": lot.exchange,
                            "product": lot.product,
                            "entry_action": lot.entry_action,
                            "quantity": lot.quantity,
                            "entry_price": round(lot.entry_price, 2),
                            "entry_timestamp": str(lot.entry_timestamp),
                            "exit_price": round(lot.exit_price, 2),
                            "exit_timestamp": str(lot.exit_timestamp),
                            "realized_pnl": round(lot.realized_pnl, 2),
                            "strategy": lot.strategy,
                            "mode": mode_of.get(id(lot), "live"),
                        }
                        for lot in lots_in_range
                    ],
                    "open_positions": open_rows,
                    # None when the range ends before today: unrealized P&L
                    # exists only at the live LTP.
                    "total_unrealized_pnl": total_unrealised,
                },
            },
            200,
        )
    except Exception as e:
        logger.exception(f"Error computing PnL history: {e}")
        return False, {"status": "error", "message": str(e)}, 500
    finally:
        db_session.remove()


def get_pnl_trades(
    api_key: str,
    start_date: str,
    end_date: str,
    symbol: str | None = None,
    segment: str | None = None,
    strategy: str | None = None,
    mode: str = "live",
):
    """Raw fills for one account over [start_date, end_date] - no FIFO
    matching, just the ledger rows as-is. Backs the historical Tradebook
    view (frontend/src/pages/TradeBook.tsx switches to this endpoint once
    the selected date range isn't "today"; the live view keeps using the
    broker's own tradebook API via services/tradebook_service.py, since
    today's trades aren't in the ledger yet - the daily capture job runs
    at 15:40 IST, after close).

    Returns each row in the same shape frontend/src/types/trading.ts's
    Trade interface expects, so the existing Trade Book table needs no
    per-source branching to render either kind of data. `id` is included
    (unlike get_pnl_history's trade shapes) so the frontend can address a
    specific row for the manual strategy-tag fallback
    (set_trade_strategy below).
    """
    auth_token, broker = get_auth_token_broker(api_key)
    if not auth_token:
        return False, {"status": "error", "message": "Invalid openalgo apikey"}, 403

    error, query, start, end = _parse_range_and_build_query(
        start_date, end_date, symbol=symbol, segment=segment, strategy=strategy, mode=mode
    )
    if error:
        return error

    try:
        rows = query.order_by(PnlTrade.trade_timestamp.desc(), PnlTrade.id.desc()).all()
        data = [
            {
                "id": row.id,
                "symbol": row.symbol,
                "exchange": row.exchange,
                "product": row.product or "",
                "action": row.action,
                "quantity": row.quantity,
                "average_price": row.average_price,
                "trade_value": row.trade_value or 0,
                "orderid": row.orderid or "",
                "tradeid": row.tradeid or "",
                "segment": row.segment,
                "strategy": row.strategy,
                "mode": row.mode or "live",
                # Plain isoformat() (T separator) - matches get_pnl_history's
                # closed_trades entry/exit timestamps above (line ~129) and
                # the canonical ISO 8601 shape every timestamp on the wire
                # now uses (see database/pnl_db.py's parse_trade_timestamp
                # and the broker-side normalization in
                # broker/{zerodha,kotak}/mapping/order_data.py). Used to be
                # isoformat(sep=" "), a silent format mismatch between two
                # sibling endpoints for the same underlying column.
                "timestamp": row.trade_timestamp.isoformat(),
            }
            for row in rows
        ]
        return True, {"status": "success", "data": data}, 200
    except Exception as e:
        logger.exception(f"Error fetching PnL trades: {e}")
        return False, {"status": "error", "message": str(e)}, 500
    finally:
        db_session.remove()


def _lookup_strategy_for_import(orderid) -> str | None:
    """Same best-effort orderid -> strategy lookup as
    services/pnl_capture_service.py::_lookup_strategy - duplicated rather
    than imported across services/ to avoid coupling the CSV-import path
    to the daily-capture module for a four-line helper.
    """
    if not orderid:
        return None
    tag = get_order_tag(orderid)
    return tag.strategy if tag else None


def _normalize_action(value) -> str:
    """"B"/"S" (Kotak's raw trnsTp) or "buy"/"sell"/"BUY"/"SELL" -> "BUY"/
    "SELL". Anything else is returned upper-cased unchanged so the caller's
    ``action in ("BUY", "SELL")`` validation still rejects it explicitly
    rather than this function guessing.
    """
    normalized = (value or "").strip().upper()
    return {"B": "BUY", "S": "SELL"}.get(normalized, normalized)


def import_trades_csv(api_key: str, rows: list[dict]) -> tuple[bool, dict, int]:
    """Backfill the ledger from an already-parsed CSV (list of dict rows -
    the REST resource owns CSV parsing/validation; this owns normalization,
    dedup, and persistence, matching the service-layer boundary).

    Expects each row to carry at least: symbol, exchange, action ("BUY"/
    "SELL"), quantity, average_price/price, and a trade date/time. Column
    naming varies by broker export (e.g. Zerodha's own tradebook CSV columns
    differ from Kotak's); the REST resource maps broker-specific column
    names to this common shape before calling here, so this function stays
    broker-agnostic.

    Dedup uses the same make_dedup_key as the daily capture job: a CSV
    covering dates the capture job already captured live is a safe,
    idempotent no-op rather than a double-count.
    """
    auth_token, _broker = get_auth_token_broker(api_key)
    if not auth_token:
        return False, {"status": "error", "message": "Invalid openalgo apikey"}, 403

    return _persist_import_rows(rows)


def _statement_equity_resolver():
    """Build ``resolve(company_name, exchange) -> symbol | None`` from the
    symbol master: the one symbol whose master name equals the statement's
    company name once both are normalized, else None (never a guess)."""
    from database.symbol import SymToken

    by_exchange = {}

    def resolve(company_name, exchange):
        if exchange not in by_exchange:
            index = {}
            for symbol, name in (
                SymToken.query.with_entities(SymToken.symbol, SymToken.name)
                .filter(SymToken.exchange == exchange, SymToken.instrumenttype == "EQ")
                .all()
            ):
                index.setdefault(normalize_company_name(name), set()).add(symbol)
            by_exchange[exchange] = index
        matches = by_exchange[exchange].get(normalize_company_name(company_name), set())
        return next(iter(matches)) if len(matches) == 1 else None

    return resolve


def import_kotak_statement(api_key: str, raw_rows: list[dict]) -> tuple[bool, dict, int]:
    """Backfill the ledger from a Kotak "Transaction Statement" CSV (see
    utils/kotak_statement.py for the format and how it differs from the
    Zerodha tradebook).

    Two safeguards the Zerodha path doesn't need:

    - The account's broker must be Kotak. A statement is only meaningful for
      the Kotak account it was exported from; sending it to a Zerodha account
      would write another person's trades into that ledger.
    - Days the daily capture job already holds are skipped. The statement has
      no trade ids and one line per order (the capture stores individual
      fills), so an overlapping day cannot be deduplicated and would be
      double-counted. Only days the capture never saw are imported.
    """
    auth_token, broker = get_auth_token_broker(api_key)
    if not auth_token:
        return False, {"status": "error", "message": "Invalid openalgo apikey"}, 403
    if (broker or "").lower() != "kotak":
        return (
            False,
            {
                "status": "error",
                "message": f"This is a Kotak statement but this account's broker is "
                f"'{broker}'. Upload it to the Kotak account it was exported from.",
            },
            400,
        )

    resolve_equity = _statement_equity_resolver()
    rows = []
    rejected = {}
    unresolved = set()
    for raw in raw_rows:
        row, reason = normalize_statement_row(raw, resolve_equity)
        if row is None:
            rejected[reason] = rejected.get(reason, 0) + 1
            if reason == "unresolved_symbol":
                unresolved.add((raw.get("Security Name") or "").strip())
            continue
        rows.append(row)

    success, body, status = _persist_import_rows(rows, skip_days_with_capture=True)
    if success:
        body["data"]["skipped_invalid"] += sum(rejected.values())
        if rejected:
            body["data"]["rejected_reasons"] = rejected
        if unresolved:
            body["data"]["unresolved_symbols"] = sorted(unresolved)
    return success, body, status


def _persist_import_rows(rows, skip_days_with_capture=False):
    """Validate, dedup and store already-normalized rows (shared by both CSV
    formats). With ``skip_days_with_capture`` a row is skipped when the daily
    capture job already holds any fill for that day."""
    imported = 0
    skipped_duplicate = 0
    skipped_invalid = 0
    skipped_covered = 0
    # The session has autoflush off, so a row added earlier in this same file
    # is invisible to fill_exists(); track its key here or a repeated row
    # would only fail at commit and roll the whole file back.
    seen_keys = set()

    try:
        captured_days = set()
        if skip_days_with_capture:
            captured_days = {
                str(day)
                for (day,) in db_session.query(func.date(PnlTrade.trade_timestamp))
                .filter(PnlTrade.source == "capture")
                .distinct()
                .all()
            }

        for row in rows:
            symbol = row.get("symbol")
            exchange = row.get("exchange")
            # Some broker exports use single-letter codes (Kotak's raw
            # trnsTp: "B"/"S") rather than the full word.
            action = _normalize_action(row.get("action"))
            quantity = row.get("quantity")
            price = row.get("average_price")

            if not (symbol and exchange and action in ("BUY", "SELL") and quantity and price):
                skipped_invalid += 1
                continue

            parsed_timestamp = parse_trade_timestamp(row.get("trade_timestamp"))

            if captured_days and parsed_timestamp.strftime("%Y-%m-%d") in captured_days:
                skipped_covered += 1
                continue

            dedup_key = make_dedup_key(
                tradeid=row.get("tradeid"),
                orderid=row.get("orderid"),
                symbol=symbol,
                exchange=exchange,
                action=action,
                quantity=quantity,
                average_price=price,
                timestamp=parsed_timestamp,
            )

            if dedup_key in seen_keys or fill_exists(
                db_session, dedup_key, row.get("tradeid"), parsed_timestamp
            ):
                skipped_duplicate += 1
                continue
            seen_keys.add(dedup_key)

            # A CSV that carries its own segment (e.g. Zerodha Console's
            # EQ/FO column, already mapped to VALID_SEGMENTS by the REST
            # resource) wins over the exchange guess - Console sets exchange
            # to the plain NSE/BSE code even for F&O rows, which
            # derive_segment alone would mis-tag as equity. The daily capture
            # job's own rows never carry a "segment" key at all, so this is
            # a no-op for that path.
            segment = row.get("segment") or derive_segment(exchange)

            db_session.add(
                PnlTrade(
                    dedup_key=dedup_key,
                    tradeid=row.get("tradeid") or None,
                    orderid=row.get("orderid") or None,
                    symbol=symbol,
                    # Stored as NFO/BFO for an F&O row Console labelled
                    # NSE/BSE, matching what the capture job stores. The
                    # dedup key above deliberately keeps the raw exchange.
                    exchange=normalize_fno_exchange(segment, exchange),
                    product=row.get("product"),
                    segment=segment,
                    # Best-effort - a CSV row's orderid only matches the
                    # strategy book when it happens to be a real OpenAlgo
                    # order still within the order-tag's 30-day retention;
                    # older/pre-OpenAlgo history stays unattributed unless
                    # manually tagged later (set_trade_strategy below).
                    strategy=row.get("strategy") or _lookup_strategy_for_import(row.get("orderid")),
                    action=action,
                    quantity=float(quantity),
                    average_price=float(price),
                    trade_value=float(quantity) * float(price),
                    trade_timestamp=parsed_timestamp,
                    source=row.get("source") or "import",
                    mode=row.get("mode") if row.get("mode") in MODES else "live",
                )
            )
            imported += 1

        db_session.commit()
        data = {
            "imported": imported,
            "skipped_duplicate": skipped_duplicate,
            "skipped_invalid": skipped_invalid,
        }
        if skip_days_with_capture:
            data["skipped_covered_by_capture"] = skipped_covered
        return True, {"status": "success", "data": data}, 200
    except Exception as e:
        db_session.rollback()
        logger.exception(f"Error importing PnL CSV: {e}")
        return False, {"status": "error", "message": str(e)}, 500
    finally:
        db_session.remove()


def add_paper_fill(api_key: str, fill: dict) -> tuple[bool, dict, int]:
    """Store one paper fill (mode=analyzer) in the ledger, e.g. from the
    SkyShield client, which paper-trades the server's signals. Writes a
    ledger row only: nothing is sent to the broker. Only the OpenAlgo API key
    is checked (not the broker session), so a paper fill is kept even when the
    broker login has lapsed. Idempotent on tradeid via the usual dedup key.
    """
    from database.auth_db import verify_api_key

    if not verify_api_key(api_key):
        return False, {"status": "error", "message": "Invalid openalgo apikey"}, 403
    row = {**fill, "mode": fill.get("mode") or "analyzer", "source": "paper"}
    if row["mode"] not in MODES:
        return False, {"status": "error", "message": f"mode must be one of {MODES}"}, 400
    ok, body, code = _persist_import_rows([row])
    if ok and body.get("data", {}).get("skipped_invalid"):
        return False, {"status": "error", "message": "invalid fill (symbol/exchange/action/quantity/price)"}, 400
    return ok, body, code


def get_strategy_legs(api_key: str, strategy: str | None = None):
    """Every currently-tracked strategy leg for this account - a thin read
    wrapper over database.strategy_book_db.get_strategy_legs(), the
    already-running upstream strategy book (see PnlTrade.strategy's
    docstring). Each leg carries quantity, average_price and cumulative
    realized_pnl per (strategy, symbol, exchange, product) - this is
    "holdings, per strategy", already computed, not derived from
    pnl_trades/the FIFO ledger at all.

    Unlike get_pnl_history/get_pnl_trades this isn't scoped by date range -
    the strategy book tracks current open legs, not historical trades.
    """
    from database.strategy_book_db import get_strategy_legs as _get_strategy_legs

    auth_token, broker = get_auth_token_broker(api_key)
    if not auth_token:
        return False, {"status": "error", "message": "Invalid openalgo apikey"}, 403

    try:
        legs = _get_strategy_legs(strategy=strategy)
        return True, {"status": "success", "data": legs}, 200
    except StrategyBookUnavailable as e:
        # Distinguished from "no legs" (an empty list is a legitimate,
        # correct answer) - an unavailable book must never be reported as
        # a flat/zero strategy (see strategy_book_db.py's own docstring).
        return False, {"status": "error", "message": str(e)}, 503
    except Exception as e:
        logger.exception(f"Error reading strategy legs: {e}")
        return False, {"status": "error", "message": str(e)}, 500


def _m2m_for_positions(api_key: str, positions: list[dict]):
    """Today's M2M per position row, from today's fills and yesterday's close
    (services/position_m2m.py). Returns (results keyed by row, error message).
    A failed fetch is reported, never turned into zeros: the page then falls
    back to the broker's own P&L instead of showing a wrong M2M."""
    from services.position_m2m import SUPPORTED_EXCHANGES, compute_m2m
    from services.quotes_service import get_multiquotes
    from services.tradebook_service import get_tradebook

    # No broker call when nothing here can use the answer (no positions, or only
    # exchanges M2M is not computed for): it would only spend rate-limited quota.
    if not any(row.get("exchange") in SUPPORTED_EXCHANGES for row in positions):
        return compute_m2m(positions, [], {}), None

    ok, tradebook, _ = get_tradebook(api_key=api_key)
    if not ok:
        return {}, "today's trades are unavailable"
    trades = tradebook.get("data") or []

    symbols = sorted(
        {
            (row.get("symbol"), row.get("exchange"))
            for row in positions
            if row.get("exchange") in SUPPORTED_EXCHANGES
        }
    )
    prev_closes: dict[tuple, float | None] = {}
    if symbols:
        ok, quotes, _ = get_multiquotes(
            [{"symbol": symbol, "exchange": exchange} for symbol, exchange in symbols],
            api_key=api_key,
        )
        if not ok:
            return {}, "previous closes are unavailable"
        for item in quotes.get("results") or []:
            prev = (item.get("data") or {}).get("prev_close")
            prev_closes[(item.get("symbol"), item.get("exchange"))] = prev

    return compute_m2m(positions, trades, prev_closes), None


def get_strategy_attribution(api_key: str, kind: str, include_m2m: bool = False):
    """Live positions or holdings split into per-strategy slices.

    Reads the broker's own rows (positionbook / holdings services) and the
    strategy book's legs, and joins them with services/strategy_attribution.py
    - the single place that decides who owns what. Upstream's /positionbook
    and /holdings responses are left untouched.
    """
    from database.strategy_book_db import get_strategy_legs as _get_strategy_legs
    from services.holdings_service import get_holdings
    from services.positionbook_service import get_positionbook
    from services.strategy_attribution import KIND_HOLDINGS, KIND_POSITIONS, attribute

    if kind not in (KIND_POSITIONS, KIND_HOLDINGS):
        return False, {"status": "error", "message": "kind must be positions or holdings"}, 400

    auth_token, broker = get_auth_token_broker(api_key)
    if not auth_token:
        return False, {"status": "error", "message": "Invalid openalgo apikey"}, 403

    # Book any fills the order-update feed missed before reading the legs
    # (throttled, never raises): see services/strategy_book_reconcile.py.
    from services.strategy_book_reconcile import reconcile_strategy_book

    reconcile_strategy_book(auth_token=auth_token, broker=broker)

    try:
        # An unreadable book is unknown, not empty: reporting everything as
        # unattributed would look like a healthy answer.
        try:
            legs = _get_strategy_legs()
        except StrategyBookUnavailable as e:
            return False, {"status": "error", "message": str(e)}, 503

        if kind == KIND_POSITIONS:
            success, response, status_code = get_positionbook(api_key=api_key)
        else:
            success, response, status_code = get_holdings(api_key=api_key)
        if not success:
            return False, response, status_code

        data = response.get("data")
        rows = data.get("holdings") if kind == KIND_HOLDINGS and isinstance(data, dict) else data
        if not isinstance(rows, list):
            rows = []

        data = attribute(rows, legs, kind)

        if include_m2m and kind == KIND_POSITIONS:
            m2m_results, m2m_error = _m2m_for_positions(api_key, rows)
            data["m2m_error"] = m2m_error
            for raw, out in zip(rows, data["rows"], strict=True):
                m2m = m2m_results.get((raw.get("symbol"), raw.get("exchange"), raw.get("product")))
                if m2m is None:
                    out["m2m_available"] = False
                    out["m2m_reason"] = m2m_error or "not computed"
                    out["m2m_fixed"] = None
                    out["m2m"] = None
                    out["overnight_quantity"] = None
                    out["prev_close"] = None
                    out["pnl_equals_m2m"] = False
                    continue
                out["m2m_available"] = m2m["available"]
                out["m2m_reason"] = m2m["reason"]
                out["m2m_fixed"] = m2m["m2m_fixed"]
                out["m2m"] = m2m["m2m"]
                out["overnight_quantity"] = m2m["overnight_quantity"]
                out["prev_close"] = m2m["prev_close"]
                # Kotak's own P&L on a carried leg is already the day's M2M
                # (it values the leg at the previous settlement), so the two
                # views coincide there; the page says so.
                out["pnl_equals_m2m"] = (
                    raw.get("average_price_basis") == "carry_forward_valuation"
                    and abs(m2m["overnight_quantity"]) > 1e-9
                )

        return True, {"status": "success", "data": data}, 200
    except Exception as e:
        logger.exception(f"Error computing strategy attribution: {e}")
        return False, {"status": "error", "message": str(e)}, 500


def set_trade_strategy(api_key: str, trade_id: int, strategy: str):
    """Manual strategy-tag fallback for one historical trade row - for
    CSV-imported history and any trade with no orderid to automatically
    join against the strategy book (see PnlTrade.strategy's docstring).
    Overwrites whatever strategy value (if any) the row already has,
    automatic or manual, and does the same for every other fill of the same
    order and symbol (the reply lists them in `updated_ids`).
    """
    auth_token, broker = get_auth_token_broker(api_key)
    if not auth_token:
        return False, {"status": "error", "message": "Invalid openalgo apikey"}, 403

    strategy = (strategy or "").strip()
    if not strategy:
        return False, {"status": "error", "message": "strategy is required"}, 400

    try:
        row = db_session.query(PnlTrade).filter_by(id=trade_id).one_or_none()
        if row is None:
            return False, {"status": "error", "message": "Trade not found"}, 404

        row.strategy = strategy
        # One order is filled in many pieces, each its own row with its own
        # trade id. The tag belongs to the order, so it goes onto every fill
        # of the same order and symbol in one step. Rows with no order id
        # (some CSV imports) have nothing to group on and stay single.
        sibling_ids = []
        if row.orderid:
            siblings = (
                db_session.query(PnlTrade)
                .filter(
                    PnlTrade.orderid == row.orderid,
                    PnlTrade.symbol == row.symbol,
                    PnlTrade.id != row.id,
                )
                .all()
            )
            for sibling in siblings:
                sibling.strategy = strategy
                sibling_ids.append(sibling.id)
        db_session.commit()
        return (
            True,
            {
                "status": "success",
                "data": {
                    "id": row.id,
                    "strategy": row.strategy,
                    "updated_ids": [row.id, *sibling_ids],
                },
            },
            200,
        )
    except Exception as e:
        db_session.rollback()
        logger.exception(f"Error setting strategy tag on trade {trade_id}: {e}")
        return False, {"status": "error", "message": str(e)}, 500
    finally:
        db_session.remove()


# ---------------------------------------------------------------------------
# P&L curve: daily realized + unrealized per strategy (equity only)
# ---------------------------------------------------------------------------

# Daily closes per instrument, in memory only: {(symbol, exchange): entry} where
# entry = {"start", "end", "closes": {date: close}, "fetched": monotonic secs}.
# One entry serves every range inside [start, end], so a year-to-date load fetches
# each symbol once and later loads of any sub-range cost no broker calls. Past
# closes never change; today's bar is refreshed once the market is shut
# (_tail_is_stale). Held for 12 h and lost on restart: nothing is stored on disk.
_daily_close_cache = LockedTTLCache(maxsize=1024, ttl=43200)
# Per-instrument single flight, and the small shared pool that fills the cache
# in parallel (green threads under eventlet, so a broker wait yields).
_CLOSES_LOCKS = KeyedLocks(name="pnl-daily-closes")
_CLOSES_POOL = ThreadPoolExecutor(
    max_workers=int(os.getenv("PNL_CLOSES_WORKERS", "4")), thread_name_prefix="pnl-closes"
)
_TODAY_BAR_REFRESH_SECONDS = 900
_TAIL_REFETCH_DAYS = 5

_INDEX_FOR_CALENDAR = ("NIFTY", "NSE_INDEX")


def _bars_to_closes(records) -> dict[date, float]:
    """{trading date: close} from a broker daily history response.

    A daily bar's epoch is midnight IST written either as 00:00 UTC of that
    date or as 18:30 UTC of the day before; adding 5h30m lands on the right
    date for both.
    """
    out: dict[date, float] = {}
    for rec in records or []:
        try:
            ts = int(rec["timestamp"])
            close = float(rec["close"])
        except (KeyError, TypeError, ValueError):
            continue
        out[datetime.fromtimestamp(ts + 19800, tz=UTC).date()] = close
    return out


_FALLBACK_TIMEOUT_SECONDS = 15


def _fallback_daily_closes(symbol: str, exchange: str, start: date, end: date):
    """Daily closes from another OpenAlgo instance whose broker still serves
    history, or {} when no fallback is configured or it has none.

    For an account whose own broker cannot return daily history (Zerodha
    without the paid Kite Connect subscription, or a lapsed session), so its
    P&L curve is not left unvalued. Opt-in: both PNL_HISTORY_FALLBACK_URL (base
    URL of the other instance) and PNL_HISTORY_FALLBACK_API_KEY (an API key
    on it) must be set. Prices are exchange data, so any broker's daily bars
    for the same symbol are the same. Nothing is stored beyond the usual
    in-memory span cache.
    """
    base_url = (os.getenv("PNL_HISTORY_FALLBACK_URL") or "").strip().rstrip("/")
    fallback_key = (os.getenv("PNL_HISTORY_FALLBACK_API_KEY") or "").strip()
    if not base_url or not fallback_key:
        return {}
    try:
        response = get_httpx_client().post(
            f"{base_url}/api/v1/history",
            json={
                "apikey": fallback_key,
                "symbol": symbol,
                "exchange": exchange,
                "interval": "D",
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
            },
            timeout=_FALLBACK_TIMEOUT_SECONDS,
        )
        if response.status_code != 200:
            logger.warning(
                f"Fallback daily history for {exchange}:{symbol} answered {response.status_code}"
            )
            return {}
        body = response.json()
    except Exception:
        # Never log the request: it carries the fallback API key.
        logger.exception(f"Fallback daily history failed for {exchange}:{symbol}")
        return {}
    if not isinstance(body, dict) or body.get("status") != "success":
        return {}
    return _bars_to_closes(body.get("data"))


def _fetch_closes(api_key: str, symbol: str, exchange: str, start: date, end: date):
    """One broker round trip: the account's own history first, then the optional
    fallback instance (see _fallback_daily_closes). PNL_HISTORY_FALLBACK_FIRST=1
    skips the account's own broker, for one known to have no history (a lapsed
    Kite Connect subscription), so each symbol costs one call, not two.
    """
    from services.history_service import get_history

    closes = {}
    if os.getenv("PNL_HISTORY_FALLBACK_FIRST") != "1":
        try:
            ok, response, _ = get_history(
                symbol=symbol,
                exchange=exchange,
                interval="D",
                start_date=start.isoformat(),
                end_date=end.isoformat(),
                api_key=api_key,
            )
            closes = _bars_to_closes(response.get("data")) if ok else {}
        except Exception:
            logger.exception(f"Daily history failed for {exchange}:{symbol}")
    if not closes:
        closes = _fallback_daily_closes(symbol, exchange, start, end)
    return closes


def _tail_is_stale(entry: dict, end: date) -> bool:
    """True when a range reaching today was cached before the market shut and is
    older than the refresh interval, so the final bar of today must be fetched.
    While the market trades, the cached bar is kept: live quotes price open lots
    then, and a 100-symbol refetch would outlast the caller's timeout."""
    if end < datetime.now(_IST).date() or _market_is_open():
        return False
    return monotonic() - entry["fetched"] > _TODAY_BAR_REFRESH_SECONDS


def _slice_closes(closes: dict, start: date, end: date) -> dict:
    return {d: c for d, c in closes.items() if start <= d <= end}


def _daily_closes(api_key: str, symbol: str, exchange: str, start: date, end: date):
    """Daily closes for one instrument over [start, end], or {} when no source
    has any. One fetch per instrument at a time: a request that arrives while
    another is fetching the same instrument waits and then reads the cache, so a
    caller that timed out and retried (its first request keeps running here)
    does not repeat the broker calls the first one is still making.
    """
    with _CLOSES_LOCKS.hold((symbol, exchange)):
        return _daily_closes_locked(api_key, symbol, exchange, start, end)


# A close is also needed for a few days before a span opens, so a day the
# instrument did not trade (a suspension) can carry the last known close forward.
_SPAN_LEAD_DAYS = 5


def _span_range(span: tuple[date, date]) -> tuple[date, date]:
    first, last = span
    return first - timedelta(days=_SPAN_LEAD_DAYS), last


def _prefetch_closes(api_key: str, spans: dict) -> None:
    """Fill the cache for every instrument over its own span, a few at a time.
    Each broker round trip is a second or more, and a book of several hundred
    symbols takes half an hour one by one. Results are read back from the cache
    by the caller; a failed instrument is simply left to the caller's own
    (serial) lookup."""
    futures = [
        _CLOSES_POOL.submit(_daily_closes, api_key, symbol, exchange, *_span_range(span))
        for (symbol, exchange), span in spans.items()
    ]
    for future in futures:
        try:
            future.result()
        except Exception:
            logger.exception("Prefetching daily closes failed for one instrument")


def _daily_closes_locked(api_key: str, symbol: str, exchange: str, start: date, end: date):
    """The body of _daily_closes, run under the instrument's lock. Served from
    the in-memory cache when it covers the range; otherwise only what is
    missing is fetched (the whole span when it starts earlier than the cache,
    the last few days when it ends later)."""
    key = (symbol, exchange)
    entry = _daily_close_cache.get(key)

    if entry and entry["start"] <= start:
        if entry["end"] >= end and not _tail_is_stale(entry, end):
            return _slice_closes(entry["closes"], start, end)
        tail_start = max(entry["start"], entry["end"] - timedelta(days=_TAIL_REFETCH_DAYS))
        fetched = _fetch_closes(api_key, symbol, exchange, tail_start, end)
        if not fetched:
            return _slice_closes(entry["closes"], start, end)
        merged = {**entry["closes"], **fetched}
        _daily_close_cache[key] = {
            "start": entry["start"],
            "end": max(entry["end"], end),
            "closes": merged,
            "fetched": monotonic(),
        }
        return _slice_closes(merged, start, end)

    fetched = _fetch_closes(api_key, symbol, exchange, start, end)
    if not fetched:
        return {}
    merged = {**entry["closes"], **fetched} if entry else fetched
    _daily_close_cache[key] = {
        "start": start,
        "end": max(entry["end"], end) if entry else end,
        "closes": merged,
        "fetched": monotonic(),
    }
    return _slice_closes(merged, start, end)


def _price_today(api_key: str, closes: dict, spans: dict, today: date) -> None:
    """Give every lot still held today a price for today, in place.

    The curve reads one close per day and, for a day with no bar, carries the
    previous close forward. Daily history has no bar for today while the market
    trades (and a cached partial bar goes stale), so unrealized P&L for today
    was silently valued at yesterday's close: on acc4, 2026-11-17, five lots
    worth +9,042 showed -372. While the market trades every held instrument is
    priced at its live quote; once it is shut only an instrument whose bar for
    today is missing is (the bar is the close, and Kotak's quotes are not
    trusted after hours, see _live_open_rows). A quote that cannot be read
    leaves the carried-forward close, as before.
    """
    open_now = _market_is_open()
    wanted = [
        key
        for key, span in spans.items()
        if span[1] >= today and (open_now or today not in closes.get(key, {}))
    ]
    if not wanted:
        return
    try:
        from services.quotes_service import get_multiquotes

        ok, quotes, _status = get_multiquotes(
            [{"symbol": sym, "exchange": exch} for sym, exch in wanted], api_key=api_key
        )
    except Exception:
        logger.exception("Could not read live quotes to price today in the P&L curve")
        return
    if not ok:
        return
    for item in quotes.get("results", []):
        quote = item.get("data")
        key = (item.get("symbol"), item.get("exchange"))
        if key in spans and isinstance(quote, dict) and quote.get("ltp"):
            # A new dict: the one in `closes` may be the shared cache's own.
            closes[key] = {**closes.get(key, {}), today: float(quote["ltp"])}


def get_pnl_curve(
    api_key: str,
    start_date: str,
    end_date: str,
    basis: str = "range_start",
    symbol_contains: str | None = None,
):
    """Daily realized and unrealized P&L per strategy, equity segment only.

    Returns {dates, by_strategy: {name: {realized: [...], unrealized: [...]}},
    basis, base_date, notes}. realized is a daily amount; unrealized is the
    level of the open lots at that day's close. Everything is derived from the
    ledger and the broker's daily closes on every call; nothing is stored.
    """
    auth_token, broker = get_auth_token_broker(api_key)
    if not auth_token:
        return False, {"status": "error", "message": "Invalid openalgo apikey"}, 403
    if basis not in VALID_BASES:
        return False, {"status": "error", "message": f"basis must be one of {VALID_BASES}"}, 400

    error, query, start_dt, end_dt = _parse_range_and_build_query(
        start_date, end_date, segment="equity", fifo_lookback=True
    )
    if error:
        return error
    start, end = start_dt.date(), end_dt.date()
    if end < start:
        return False, {"status": "error", "message": "end_date is before start_date"}, 400

    try:
        rows = query.order_by(PnlTrade.trade_timestamp.asc(), PnlTrade.id.asc()).all()
        fills = [
            {
                "symbol": r.symbol,
                "exchange": r.exchange,
                "product": r.product,
                "action": r.action,
                "quantity": r.quantity,
                "average_price": r.average_price,
                "timestamp": r.trade_timestamp,
                "strategy": r.strategy,
            }
            for r in rows
        ]
    except Exception as e:
        db_session.rollback()
        logger.exception(f"Error reading fills for the P&L curve: {e}")
        return False, {"status": "error", "message": str(e)}, 500
    finally:
        db_session.remove()

    # A symbol filter is safe before matching: a position is one symbol.
    needle = (symbol_contains or "").strip().upper()
    if needle:
        fills = [f for f in fills if needle in (f["symbol"] or "").upper()]

    # Trading days: the index's own daily bars (holidays and special sessions
    # come for free); weekdays when the broker returns none.
    lookback_start = start - timedelta(days=10)
    index_closes = _daily_closes(api_key, *_INDEX_FOR_CALENDAR, lookback_start, end)
    calendar_note = None
    if index_closes:
        all_days = sorted(index_closes)
    else:
        calendar_note = "weekdays (no index history from the broker)"
        span = (end - lookback_start).days + 1
        all_days = [
            d
            for d in (lookback_start + timedelta(days=i) for i in range(span))
            if d.weekday() < 5
        ]
    # A source that lags (acc3 reads the shared price store, which stopped at the
    # 17th for two days) must not end the curve there: weekdays after its last bar,
    # up to today, are kept so today can be priced from a live quote. Only when a
    # finished day is missing is it reported; today's own bar is normally absent
    # while the market trades.
    prices_end = None
    today_ist = datetime.now(_IST).date()
    if index_closes and end >= today_ist:
        last_bar = max(index_closes)
        gap = [
            d
            for d in (last_bar + timedelta(days=i) for i in range(1, (today_ist - last_bar).days + 1))
            if d.weekday() < 5
        ]
        if gap:
            all_days = sorted({*all_days, *gap})
            if any(d < today_ist for d in gap):
                prices_end = last_bar
    trading_dates = [d for d in all_days if start <= d <= end]
    prior = [d for d in all_days if d < start]
    base_date = prior[-1] if prior else None

    closes = {}
    if trading_dates:
        span_start = base_date or start
        spans = closes_needed_spans(fills, span_start, end)
        _prefetch_closes(api_key, spans)
        for (symbol, exchange), span in sorted(spans.items()):
            got = _daily_closes(api_key, symbol, exchange, *_span_range(span))
            if got:
                closes[(symbol, exchange)] = got
        if trading_dates[-1] == datetime.now(_IST).date():
            _price_today(api_key, closes, spans, trading_dates[-1])

    result = build_curve(fills, closes, trading_dates, base_date, basis)
    if calendar_note:
        result["notes"]["calendar"] = calendar_note
    if prices_end:
        result["notes"]["prices_end"] = prices_end.isoformat()
    return (
        True,
        {
            "status": "success",
            "data": {
                "basis": basis,
                "segment": "equity",
                "base_date": base_date.isoformat() if base_date else None,
                **result,
            },
        },
        200,
    )
