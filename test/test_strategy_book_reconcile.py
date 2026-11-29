"""plan_replay: which tagged orders the strategy book still has to book (fork-only).

Cases from acc4, Nov 2026: the order-update feed was down, the tags existed but
applied_quantity stayed 0, and a carried leg closed later read as a mismatch.
"""

from services.strategy_book_reconcile import plan_replay


def _fill(oid, action, qty, price, ts):
    return {
        "orderid": oid,
        "action": action,
        "quantity": qty,
        "average_price": price,
        "timestamp": ts,
    }


def test_unbooked_order_is_replayed_from_the_ledger():
    tags = [{"orderid": "A", "applied_quantity": 0.0}]
    ledger = [_fill("A", "SELL", 65, 82.5, "2026-11-23 15:15:20")]
    plan = plan_replay(tags, ledger, [])
    assert plan == [
        {
            "orderid": "A",
            "filled_quantity": 65.0,
            "average_price": 82.5,
            "action": "SELL",
            "first_fill": "2026-11-23 15:15:20",
        }
    ]


def test_booked_order_is_left_alone():
    tags = [{"orderid": "A", "applied_quantity": 65.0}]
    ledger = [_fill("A", "SELL", 65, 82.5, "2026-11-23 15:15:20")]
    assert plan_replay(tags, ledger, []) == []


def test_partial_fills_aggregate_to_a_cumulative_quantity_and_weighted_average():
    # apply_fill expects cumulative figures; one call per trade would book only the first.
    tags = [{"orderid": "A", "applied_quantity": 0.0}]
    ledger = [
        _fill("A", "BUY", 40, 100.0, "2026-11-27 11:15:45"),
        _fill("A", "BUY", 25, 104.0, "2026-11-27 11:15:46"),
    ]
    (item,) = plan_replay(tags, ledger, [])
    assert item["filled_quantity"] == 65.0
    assert abs(item["average_price"] - (40 * 100.0 + 25 * 104.0) / 65) < 1e-9
    assert item["first_fill"] == "2026-11-27 11:15:45"


def test_partly_booked_order_is_replayed_with_its_cumulative_figures():
    # apply_fill books only the delta past applied_quantity.
    tags = [{"orderid": "A", "applied_quantity": 40.0}]
    ledger = [
        _fill("A", "BUY", 40, 100.0, "2026-11-27 11:15:45"),
        _fill("A", "BUY", 25, 104.0, "2026-11-27 11:15:46"),
    ]
    (item,) = plan_replay(tags, ledger, [])
    assert item["filled_quantity"] == 65.0


def test_ledger_wins_over_the_tradebook_for_one_order():
    # Both carry today's fills after the 15:40 capture; using both double-counts.
    tags = [{"orderid": "A", "applied_quantity": 0.0}]
    ledger = [_fill("A", "SELL", 65, 90.75, "2026-11-27 11:15:45")]
    tradebook = [_fill("A", "SELL", 65, 90.75, "2026-11-27 11:15:45")]
    (item,) = plan_replay(tags, ledger, tradebook)
    assert item["filled_quantity"] == 65.0


def test_tradebook_fills_in_orders_not_yet_in_the_ledger():
    tags = [{"orderid": "A", "applied_quantity": 0.0}, {"orderid": "B", "applied_quantity": 0.0}]
    ledger = [_fill("A", "SELL", 65, 90.75, "2026-11-27 11:15:45")]
    tradebook = [_fill("B", "BUY", 65, 25.85, "2026-11-27 11:15:52")]
    assert [p["orderid"] for p in plan_replay(tags, ledger, tradebook)] == ["A", "B"]


def test_untagged_orders_are_never_replayed():
    # apply_fill would park them as pending fills for a tag that never comes.
    ledger = [_fill("X", "BUY", 10, 1.0, "2026-11-27 10:00:00")]
    assert plan_replay([], ledger, ledger) == []


def test_orders_without_fills_are_skipped():
    # 26 Nov: a SENSEX order that never traded.
    assert plan_replay([{"orderid": "A", "applied_quantity": 0.0}], [], []) == []


def test_carried_leg_entry_and_exit_replay_in_fill_order():
    # 23 Nov entry missed, 25 Nov exit booked: the entry must still come out
    # first in the plan, before anything later.
    tags = [
        {"orderid": "EXIT_27", "applied_quantity": 0.0},
        {"orderid": "ENTRY_23", "applied_quantity": 0.0},
    ]
    ledger = [
        _fill("EXIT_27", "SELL", 65, 90.75, "2026-11-27 11:15:45"),
        _fill("ENTRY_23", "SELL", 65, 82.5, "2026-11-23 15:15:20"),
    ]
    assert [p["orderid"] for p in plan_replay(tags, ledger, [])] == ["ENTRY_23", "EXIT_27"]
