import sys
from datetime import date
from decimal import Decimal

from apiflask import APIBlueprint
from flask import Response, jsonify, request
from sqlalchemy.orm import Session as SQLAlchemySession

from app import get_session
from app.deadline_calc import normalize_day
from app.models import (
    Account,
    BudgetBalanceEntry,
    BudgetSettings,
    BudgetSnapshot,
)
from app.validation import INT32_MAX, parse_amount, parse_int, register_validation

bp = APIBlueprint("budget_snapshots", __name__, tag="Budget Snapshots")
register_validation(bp)

MAX_PAGE_SIZE = 200


def _get_pay_period_start(d: date, payday_day: int) -> date:
    """Get the start date of the pay period containing date `d`.

    The pay period starts on payday_day (inclusive) and runs until the
    day before the next payday_day.  A snapshot on payday_day belongs
    to the NEW period that starts that day.
    """
    actual_day = normalize_day(payday_day, d.year, d.month)
    if d.day >= actual_day:
        # On or after payday this month → period started this month
        return date(d.year, d.month, actual_day)
    else:
        # Before payday → period started last month
        if d.month == 1:
            prev_month, prev_year = 12, d.year - 1
        else:
            prev_month, prev_year = d.month - 1, d.year
        actual_prev_day = normalize_day(payday_day, prev_year, prev_month)
        return date(prev_year, prev_month, actual_prev_day)


def _compare_entries(
    snap: BudgetSnapshot, earlier: BudgetSnapshot | None
) -> tuple[float, list[dict]]:
    """Change in balance over the accounts present in both snapshots.

    Returns the change summed over matched accounts, and the accounts left
    out: ``removed`` ones are only in ``earlier``, ``added`` ones only in
    ``snap``. A snapshot total's difference counts those whole balances, so an
    account dropped from tracking reads as money spent.

    Entries are matched by ``account_id``. An entry whose ``account_id`` is
    null (its account was deleted, or it was entered by hand) is matched by
    ``account_name`` to an otherwise unmatched entry instead.
    """
    if earlier is None:
        return 0.0, []

    current = list(snap.entries)
    previous = list(earlier.entries)
    pairs: list[tuple[BudgetBalanceEntry, BudgetBalanceEntry]] = []

    previous_by_id = {e.account_id: e for e in previous if e.account_id is not None}
    unmatched_current: list[BudgetBalanceEntry] = []
    for entry in current:
        match = (
            previous_by_id.pop(entry.account_id, None)
            if entry.account_id is not None
            else None
        )
        if match is not None:
            pairs.append((entry, match))
        else:
            unmatched_current.append(entry)
    unmatched_previous = [
        e for e in previous if e.account_id is None or e.account_id in previous_by_id
    ]

    # Name matching only where one side has no account_id: two entries with
    # different ids are different accounts, whatever they are called.
    still_current: list[BudgetBalanceEntry] = []
    for entry in unmatched_current:
        match = next(
            (
                e
                for e in unmatched_previous
                if e.account_name == entry.account_name
                and (e.account_id is None or entry.account_id is None)
            ),
            None,
        )
        if match is not None:
            unmatched_previous.remove(match)
            pairs.append((entry, match))
        else:
            still_current.append(entry)

    change = sum((cur.balance - prev.balance for cur, prev in pairs), Decimal("0"))
    not_compared = [
        {"account_name": e.account_name, "side": "removed", "balance": float(e.balance)}
        for e in unmatched_previous
    ] + [
        {"account_name": e.account_name, "side": "added", "balance": float(e.balance)}
        for e in still_current
    ]
    return float(change), not_compared


def _change_fields(
    snap: BudgetSnapshot,
    previous: BudgetSnapshot | None,
    baseline: BudgetSnapshot | None,
    period_start: date,
) -> dict:
    """The computed change fields of one snapshot's response.

    ``previous`` is the snapshot just before it, ``baseline`` the last one
    before its pay period. ``accounts_not_compared`` lists the accounts the
    comparable pay period change left out, and
    ``accounts_not_compared_from_previous`` those the comparable change from
    the previous snapshot left out.
    """
    if baseline is not None:
        pay_period_change = float(snap.current_balance - baseline.current_balance)
    else:
        pay_period_change = 0.0
    comparable_period, period_not_compared = _compare_entries(snap, baseline)
    comparable_previous, previous_not_compared = _compare_entries(snap, previous)
    return {
        "pay_period_change": pay_period_change,
        "pay_period_start": period_start.isoformat(),
        "comparable_change_from_previous": comparable_previous,
        "comparable_pay_period_change": comparable_period,
        "accounts_not_compared": period_not_compared,
        "accounts_not_compared_from_previous": previous_not_compared,
    }


def _compute_pay_period_fields(
    session: SQLAlchemySession, snap: BudgetSnapshot
) -> dict:
    """Compute the pay period and comparable change fields for one snapshot."""
    settings = session.query(BudgetSettings).first()
    payday_day = settings.payday_day if settings else 25

    period_start = _get_pay_period_start(snap.date, payday_day)

    # Find the last snapshot before this pay period as baseline
    baseline = (
        session.query(BudgetSnapshot)
        .filter(BudgetSnapshot.date < period_start)
        .order_by(BudgetSnapshot.date.desc())
        .first()
    )
    previous = (
        session.query(BudgetSnapshot)
        .filter(BudgetSnapshot.date < snap.date)
        .order_by(BudgetSnapshot.date.desc())
        .first()
    )

    return _change_fields(snap, previous, baseline, period_start)


@bp.post("/api/budget/snapshots")
def create_budget_snapshot() -> tuple[Response, int] | Response:
    """Create or update a budget snapshot for today.

    Captures current account balances and the net change from the
    previous snapshot.  If a snapshot already exists for today it is
    overwritten.
    """
    session = get_session()

    data = request.get_json(silent=True) or {}
    notes = data.get("notes")
    if notes is not None:
        notes = str(notes)[:500]

    accounts: list[Account] = session.query(Account).order_by(Account.name).all()
    current_balance = sum((a.balance for a in accounts), Decimal("0"))

    today = date.today()

    # Check for existing snapshot today
    existing = (
        session.query(BudgetSnapshot).filter(BudgetSnapshot.date == today).first()
    )

    # Get previous snapshot for change calculation
    if existing:
        prev = (
            session.query(BudgetSnapshot)
            .filter(BudgetSnapshot.date < today)
            .order_by(BudgetSnapshot.date.desc())
            .first()
        )
    else:
        prev = (
            session.query(BudgetSnapshot).order_by(BudgetSnapshot.date.desc()).first()
        )

    prev_balance = prev.current_balance if prev else None
    change = (
        current_balance - prev_balance if prev_balance is not None else Decimal("0")
    )

    if existing:
        existing.current_balance = current_balance
        existing.change_from_previous = change
        if notes is not None:
            existing.notes = notes

        # Replace entries
        session.query(BudgetBalanceEntry).filter(
            BudgetBalanceEntry.snapshot_id == existing.id
        ).delete()

        for account in accounts:
            session.add(
                BudgetBalanceEntry(
                    snapshot_id=existing.id,
                    account_id=account.id,
                    account_name=account.name,
                    balance=account.balance,
                    is_credit=account.is_credit,
                )
            )

        session.commit()
        session.refresh(existing)
        snap_dict = existing.to_dict()
        snap_dict.update(_compute_pay_period_fields(session, existing))
        return jsonify({"snapshot": snap_dict, "updated": True})
    else:
        snapshot = BudgetSnapshot(
            date=today,
            current_balance=current_balance,
            change_from_previous=change,
            notes=notes,
        )
        session.add(snapshot)
        session.flush()

        for account in accounts:
            session.add(
                BudgetBalanceEntry(
                    snapshot_id=snapshot.id,
                    account_id=account.id,
                    account_name=account.name,
                    balance=account.balance,
                    is_credit=account.is_credit,
                )
            )

        session.commit()
        session.refresh(snapshot)
        snap_dict = snapshot.to_dict()
        snap_dict.update(_compute_pay_period_fields(session, snapshot))
        return jsonify({"snapshot": snap_dict, "updated": False}), 201


@bp.get("/api/budget/snapshots")
def list_budget_snapshots() -> Response:
    """List budget snapshots, newest first.

    Each snapshot includes:
    - ``pay_period_change``: cumulative balance change since pay period start
    - ``pay_period_start``: ISO date string for the period this snapshot belongs to
    - ``comparable_change_from_previous`` and ``comparable_pay_period_change``:
      the same changes summed over the accounts present in both snapshots, so
      an account added to or removed from tracking does not count as money in
      or out
    - ``accounts_not_compared``: ``{account_name, side, balance}`` for each
      account the comparable pay period change left out, where ``side`` is
      ``removed`` (only in the baseline) or ``added`` (only in this snapshot)
    - ``accounts_not_compared_from_previous``: the same for the comparable
      change from the previous snapshot

    Entries are matched by ``account_id``, or by ``account_name`` when an
    entry's ``account_id`` is null.

    Query params:
    - ``limit``: max snapshots to return (default 50, max 200)
    - ``offset``: number of snapshots to skip (default 0)

    Response includes ``total`` for pagination.
    """
    session = get_session()

    # Pagination
    # A limit above the page size is clamped to it, as before.
    limit = min(
        parse_int(
            request.args.get("limit", 50),
            "limit",
            0,
            sys.maxsize,
            "limit must be a non-negative integer",
        ),
        MAX_PAGE_SIZE,
    )
    offset = parse_int(request.args.get("offset", 0), "offset", 0, INT32_MAX)

    snapshots, total = list_budget_snapshot_dicts(session, limit, offset)
    return jsonify({"snapshots": snapshots, "total": total})


def list_budget_snapshot_dicts(
    session: SQLAlchemySession, limit: int, offset: int = 0
) -> tuple[list[dict], int]:
    """One page of budget snapshots, newest first, with computed fields.

    Returns the serialized page and the total number of snapshots.
    """
    settings = session.query(BudgetSettings).first()
    payday_day = settings.payday_day if settings else 25

    total = session.query(BudgetSnapshot).count()

    snapshots = (
        session.query(BudgetSnapshot)
        .order_by(BudgetSnapshot.date.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    if not snapshots:
        return [], total

    # To compute pay_period_change we need the last snapshot before the
    # oldest pay period on this page as a potential baseline.
    oldest_date = snapshots[-1].date
    oldest_period_start = _get_pay_period_start(oldest_date, payday_day)

    baseline_snap = (
        session.query(BudgetSnapshot)
        .filter(BudgetSnapshot.date < oldest_period_start)
        .order_by(BudgetSnapshot.date.desc())
        .first()
    )
    # The oldest snapshot's predecessor may be on the next page, after the
    # baseline, so the change from previous needs it separately.
    prev_snap: BudgetSnapshot | None = (
        session.query(BudgetSnapshot)
        .filter(BudgetSnapshot.date < oldest_date)
        .order_by(BudgetSnapshot.date.desc())
        .first()
    )

    # Single pass, oldest first: track the baseline per pay period.
    # When the period changes, the last snapshot of the previous period
    # becomes the new baseline. Within a period, all snapshots compare
    # against the same baseline.
    computed: dict[int, dict] = {}
    current_period: date | None = None
    period_baseline: BudgetSnapshot | None = None

    for snap in reversed(snapshots):
        period_start = _get_pay_period_start(snap.date, payday_day)

        if period_start != current_period:
            # Entering a new pay period — baseline is the last snapshot
            # from the previous period
            period_baseline = baseline_snap if current_period is None else prev_snap
            current_period = period_start

        computed[snap.id] = _change_fields(
            snap, prev_snap, period_baseline, period_start
        )
        prev_snap = snap

    result = []
    for snap in snapshots:
        d = snap.to_dict()
        d.update(computed[snap.id])
        result.append(d)

    return result, total


@bp.put("/api/budget/snapshots/<int:snapshot_id>")
def update_budget_snapshot(snapshot_id: int) -> tuple[Response, int] | Response:
    """Update a budget snapshot's entries and/or notes.

    Accepts JSON with:
    - ``entries``: list of ``{account_name, balance, is_credit, account_id?}``
    - ``notes``: optional string (max 500 chars)

    Recalculates current_balance and change_from_previous. Also updates
    the next snapshot's change_from_previous if one exists.
    """
    session = get_session()
    snapshot = session.get(BudgetSnapshot, snapshot_id)
    if not snapshot:
        return jsonify({"error": "Snapshot not found"}), 404

    data = request.get_json(silent=True) or {}

    if "notes" in data:
        notes = data["notes"]
        snapshot.notes = str(notes)[:500] if notes is not None else None

    if "entries" in data:
        entries = data["entries"]
        if not isinstance(entries, list):
            return jsonify({"error": "entries must be a list"}), 400

        # Validate every entry before replacing any
        new_entries: list[BudgetBalanceEntry] = []
        account_ids: set[int] = set()
        for i, entry_data in enumerate(entries):
            if not isinstance(entry_data, dict):
                return jsonify({"error": f"entries[{i}] must be an object"}), 400
            account_name = entry_data.get("account_name", "")
            if not account_name:
                return jsonify({"error": "Each entry needs account_name"}), 400

            account_id = entry_data.get("account_id")
            if account_id is not None:
                account_id = parse_int(account_id, f"entries[{i}].account_id")
                if account_id in account_ids:
                    msg = f"entries[{i}].account_id {account_id} appears more than once"
                    return jsonify({"error": msg}), 400
                if session.get(Account, account_id) is None:
                    msg = f"entries[{i}].account_id {account_id} not found"
                    return jsonify({"error": msg}), 400
                account_ids.add(account_id)

            new_entries.append(
                BudgetBalanceEntry(
                    snapshot_id=snapshot.id,
                    account_id=account_id,
                    account_name=str(account_name)[:100],
                    balance=parse_amount(
                        entry_data.get("balance", 0), f"entries[{i}].balance"
                    ),
                    is_credit=bool(entry_data.get("is_credit", False)),
                )
            )

        # Replace all entries
        session.query(BudgetBalanceEntry).filter(
            BudgetBalanceEntry.snapshot_id == snapshot.id
        ).delete()
        session.add_all(new_entries)

        # Recalculate current_balance from new entries
        session.flush()
        snapshot.current_balance = sum(
            (e.balance for e in snapshot.entries), Decimal("0")
        )

    # Recalculate change_from_previous
    prev = (
        session.query(BudgetSnapshot)
        .filter(BudgetSnapshot.date < snapshot.date)
        .order_by(BudgetSnapshot.date.desc())
        .first()
    )
    snapshot.change_from_previous = (
        snapshot.current_balance - prev.current_balance if prev else Decimal("0")
    )

    # Update next snapshot's change_from_previous too
    next_snap = (
        session.query(BudgetSnapshot)
        .filter(BudgetSnapshot.date > snapshot.date)
        .order_by(BudgetSnapshot.date.asc())
        .first()
    )
    if next_snap:
        next_snap.change_from_previous = (
            next_snap.current_balance - snapshot.current_balance
        )

    session.commit()
    session.refresh(snapshot)
    snap_dict = snapshot.to_dict()
    snap_dict.update(_compute_pay_period_fields(session, snapshot))
    return jsonify({"snapshot": snap_dict})


@bp.delete("/api/budget/snapshots/<int:snapshot_id>")
def delete_budget_snapshot(snapshot_id: int) -> tuple[Response, int] | Response:
    """Delete a budget snapshot.

    After deletion, the next snapshot's ``change_from_previous`` is
    recalculated against the new previous snapshot so the displayed
    delta stays consistent.
    """
    session = get_session()
    snapshot = session.get(BudgetSnapshot, snapshot_id)
    if not snapshot:
        return jsonify({"error": "Snapshot not found"}), 404

    next_snap = (
        session.query(BudgetSnapshot)
        .filter(BudgetSnapshot.date > snapshot.date)
        .order_by(BudgetSnapshot.date.asc())
        .first()
    )

    session.delete(snapshot)
    session.flush()

    if next_snap:
        new_prev = (
            session.query(BudgetSnapshot)
            .filter(BudgetSnapshot.date < next_snap.date)
            .order_by(BudgetSnapshot.date.desc())
            .first()
        )
        next_snap.change_from_previous = (
            next_snap.current_balance - new_prev.current_balance
            if new_prev
            else Decimal("0")
        )

    session.commit()
    return jsonify({"message": "Snapshot deleted"})
