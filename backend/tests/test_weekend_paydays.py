"""Paydays and pay falling on a weekend move to the Friday before (opt-in).

payday_day is 15 throughout unless stated. 15 Nov 2026 is a Sunday, so with the
setting on that month's pay lands on Friday 13 Nov. 15 Dec 2026 is a Tuesday.
Example figures only.
"""

from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

from app.deadline_calc import (
    calculate_period_flow,
    expense_movements,
    get_item_occurrences,
    get_next_payday,
    get_payday_after,
    get_previous_payday,
    income_window_start,
    normalize_day,
    preceding_weekday,
)


class _Item:
    """Duck-typed income or expense item, as the calculator reads it."""

    def __init__(self, **overrides):
        self.name = "Salary"
        self.due_day = 15
        self.frequency_value = 1
        self.frequency_unit = "months"
        self.start_date = None
        self.end_date = None
        self.is_ephemeral = False
        self.archived_at = None
        self.settled_occurrence = None
        self.pending_occurrence = None
        self.is_deduction = False
        self.is_savings_goal = False
        self.amount = Decimal("0")
        self.net = Decimal("3000")
        self.__dict__.update(overrides)

    def calculate_net(self, default_tax_pct):
        return self.net


class TestPrecedingWeekday:
    def test_weekend_moves_to_friday(self):
        assert preceding_weekday(date(2026, 11, 14)) == date(2026, 11, 13)
        assert preceding_weekday(date(2026, 11, 15)) == date(2026, 11, 13)

    def test_weekday_unchanged(self):
        assert preceding_weekday(date(2026, 11, 13)) == date(2026, 11, 13)
        assert preceding_weekday(date(2026, 12, 15)) == date(2026, 12, 15)


class TestShiftedPaydays:
    def test_previous_payday(self):
        assert get_previous_payday(date(2026, 11, 14), 15, True) == date(2026, 11, 13)
        assert get_previous_payday(date(2026, 11, 13), 15, True) == date(2026, 11, 13)
        assert get_previous_payday(date(2026, 11, 12), 15, True) == date(2026, 10, 15)

    def test_next_payday(self):
        assert get_next_payday(date(2026, 11, 12), 15, True) == date(2026, 11, 13)
        assert get_next_payday(date(2026, 11, 13), 15, True) == date(2026, 12, 15)

    def test_payday_after(self):
        assert get_payday_after(date(2026, 10, 15), 15, True) == date(2026, 11, 13)
        assert get_payday_after(date(2026, 11, 13), 15, True) == date(2026, 12, 15)

    def test_weekday_payday_unaffected(self):
        assert get_next_payday(date(2026, 12, 1), 15, True) == date(2026, 12, 15)
        assert get_previous_payday(date(2026, 12, 15), 15, True) == date(2026, 12, 15)
        assert get_previous_payday(date(2026, 12, 14), 15, True) == date(2026, 11, 13)

    def test_normalization_applies_before_shift(self):
        # 31 normalizes to 28 Feb 2027, a Sunday, then shifts to Friday 26 Feb.
        assert get_next_payday(date(2027, 2, 20), 31, True) == date(2027, 2, 26)
        assert get_previous_payday(date(2027, 2, 27), 31, True) == date(2027, 2, 26)
        assert get_payday_after(date(2027, 1, 29), 31, True) == date(2027, 2, 26)
        # Without the setting the normalized date stands.
        assert get_next_payday(date(2027, 2, 20), 31) == date(2027, 2, 28)

    def test_shift_across_month_boundary(self):
        # 1 Aug 2026 is a Saturday, so August's pay lands on Friday 31 July.
        assert get_next_payday(date(2026, 7, 30), 1, True) == date(2026, 7, 31)
        assert get_previous_payday(date(2026, 7, 31), 1, True) == date(2026, 7, 31)
        assert get_next_payday(date(2026, 7, 31), 1, True) == date(2026, 9, 1)
        assert get_payday_after(date(2026, 7, 31), 1, True) == date(2026, 9, 1)
        assert get_payday_after(date(2026, 7, 1), 1, True) == date(2026, 7, 31)

    def test_setting_off_moves_nothing(self):
        assert get_previous_payday(date(2026, 11, 14), 15) == date(2026, 10, 15)
        assert get_next_payday(date(2026, 11, 12), 15) == date(2026, 11, 15)
        assert get_payday_after(date(2026, 10, 15), 15) == date(2026, 11, 15)

    def test_paydays_are_weekdays_and_consistent(self):
        """Every day of three years, every payday_day: the shifted paydays are
        weekdays at most two days early, and bracket today consistently."""
        day = date(2026, 1, 1)
        while day < date(2029, 1, 1):
            for payday_day in range(1, 32):
                previous = get_previous_payday(day, payday_day, True)
                following = get_next_payday(day, payday_day, True)
                assert previous <= day < following
                assert get_payday_after(previous, payday_day, True) == following
                assert following.weekday() < 5
                nominal = date(
                    following.year,
                    following.month,
                    normalize_day(payday_day, following.year, following.month),
                )
                if nominal < following:
                    # The shift crossed into the previous month.
                    month = following.month % 12 + 1
                    year = following.year + (following.month == 12)
                    nominal = date(year, month, normalize_day(payday_day, year, month))
                assert timedelta(0) <= nominal - following <= timedelta(days=2)
            day += timedelta(days=1)


class TestShiftedIncome:
    def test_income_window_start_on_shifted_payday(self):
        # Pay that landed on the shifted payday is already in the balance.
        assert income_window_start(date(2026, 11, 13), 15, True) == date(2026, 11, 14)
        assert income_window_start(date(2026, 11, 15), 15, True) == date(2026, 11, 15)
        assert income_window_start(date(2026, 11, 13), 15) == date(2026, 11, 13)

    def test_occurrences_move_to_friday(self):
        pay = _Item()
        assert get_item_occurrences(
            pay, date(2026, 11, 13), date(2026, 12, 15), True
        ) == [date(2026, 11, 13)]
        # The window ending on the shifted payday holds only its own pay.
        assert get_item_occurrences(
            pay, date(2026, 10, 15), date(2026, 11, 13), True
        ) == [date(2026, 10, 15)]
        assert (
            get_item_occurrences(pay, date(2026, 11, 14), date(2026, 12, 15), True)
            == []
        )
        # Off: the scheduled date stands.
        assert get_item_occurrences(pay, date(2026, 11, 13), date(2026, 12, 15)) == [
            date(2026, 11, 15)
        ]

    def flow(self, today, start, end, expenses=()):
        return calculate_period_flow(
            [_Item()],
            list(expenses),
            [],
            Decimal("25"),
            15,
            today,
            start,
            end,
            shift_weekend=True,
        )

    def test_pay_on_shifted_payday_not_counted_again(self):
        """Today is the shifted payday: the pay is in the balance already."""
        current = self.flow(date(2026, 11, 13), date(2026, 11, 13), date(2026, 12, 15))
        assert current.money_in == Decimal("0")

    def test_next_period_shows_pay_on_friday(self):
        """The day before, the next period opens with the pay on the Friday."""
        today = date(2026, 11, 12)
        assert get_next_payday(today, 15, True) == date(2026, 11, 13)

        current = self.flow(today, today, date(2026, 11, 13))
        assert current.money_in == Decimal("0")

        following = self.flow(today, date(2026, 11, 13), date(2026, 12, 15))
        assert [(m.date, m.kind) for m in following.movements] == [
            (date(2026, 11, 13), "pay")
        ]
        assert following.money_in == Decimal("3000")

    def test_bills_keep_their_dates(self):
        rent = _Item(name="Rent", amount=Decimal("1500"))
        movements = expense_movements([rent], date(2026, 11, 13), date(2026, 12, 15))
        assert [m.date for m in movements] == [date(2026, 11, 15)]


class TestShiftWeekendSettingsApi:
    def test_round_trip(self, client):
        assert client.get("/api/settings").json["shift_weekend_paydays"] is False

        response = client.put("/api/settings", json={"shift_weekend_paydays": True})
        assert response.status_code == 200
        assert response.json["shift_weekend_paydays"] is True
        assert client.get("/api/settings").json["shift_weekend_paydays"] is True

        response = client.put("/api/settings", json={"shift_weekend_paydays": False})
        assert response.json["shift_weekend_paydays"] is False

    def test_rejects_non_boolean(self, client):
        response = client.put("/api/settings", json={"shift_weekend_paydays": "yes"})
        assert response.status_code == 400
        assert "shift_weekend_paydays must be a boolean" in response.json["error"]


def _freeze(monkeypatch, today):
    import datetime

    from app.routes import budget as budget_route
    from app.routes import income as income_route

    class _FixedDate(datetime.date):
        @classmethod
        def today(cls):
            return cls(today.year, today.month, today.day)

    for module in (budget_route, income_route):
        monkeypatch.setattr(module, "date", _FixedDate)


def _setup(client, shift):
    client.put("/api/settings", json={"payday_day": 15, "shift_weekend_paydays": shift})
    return client.post(
        "/api/income",
        json={
            "name": "Salary",
            "gross_amount": 3000,
            "is_taxed": False,
            "due_day": 15,
        },
    ).json["id"]


class TestShiftedBudget:
    def test_on_shifted_payday(self, client, monkeypatch):
        _freeze(monkeypatch, date(2026, 11, 13))
        _setup(client, True)

        payload = client.get("/api/budget/current").json
        totals = payload["totals"]
        assert totals["next_payday"] == "2026-12-15"
        # Already in the balance, so not counted again in the current period.
        assert totals["income_before_payday"] == 0.0
        assert totals["income_next_period"] == 3000.0

        salary = payload["income"][0]
        assert salary["next_occurrence_date"] == "2026-11-13"
        assert salary["is_settled"] is True

    def test_day_before_shifted_payday(self, client, monkeypatch):
        _freeze(monkeypatch, date(2026, 11, 12))
        income_id = _setup(client, True)

        totals = client.get("/api/budget/current").json["totals"]
        assert totals["next_payday"] == "2026-11-13"
        assert totals["next_period_end"] == "2026-12-15"
        assert totals["income_before_payday"] == 0.0
        assert totals["income_next_period"] == 3000.0

        # The shifted occurrence is the one that can be ticked off early.
        response = client.put(
            f"/api/income/{income_id}/occurrence",
            json={"occurrence_date": "2026-11-13", "settled": True},
        )
        assert response.status_code == 200
        assert response.json["settled_occurrence"] == "2026-11-13"

    def test_setting_off_keeps_nominal_payday(self, client, monkeypatch):
        _freeze(monkeypatch, date(2026, 11, 12))
        _setup(client, False)

        totals = client.get("/api/budget/current").json["totals"]
        assert totals["next_payday"] == "2026-11-15"
        assert totals["next_period_end"] == "2026-12-15"


class TestShiftedSnapshots:
    def snapshot_on(self, client, day):
        with patch("app.routes.budget_snapshots.date") as mock_date:
            mock_date.today.return_value = day
            mock_date.side_effect = lambda *args, **kw: date(*args, **kw)
            return client.post("/api/budget/snapshots").json["snapshot"]

    def take_snapshots(self, client, shift):
        client.put(
            "/api/settings", json={"payday_day": 15, "shift_weekend_paydays": shift}
        )
        account_id = client.post(
            "/api/accounts", json={"name": "Checking", "balance": 1000}
        ).json["id"]
        self.snapshot_on(client, date(2026, 11, 10))
        # Pay lands on Friday the 13th.
        client.put(f"/api/accounts/{account_id}", json={"balance": 4000})
        return self.snapshot_on(client, date(2026, 11, 13))

    def test_snapshot_on_shifted_payday_opens_new_period(self, client):
        snapshot = self.take_snapshots(client, True)
        assert snapshot["pay_period_start"] == "2026-11-13"
        # Baseline is the last snapshot before 13 Nov.
        assert snapshot["pay_period_change"] == 3000.0

        listed = client.get("/api/budget/snapshots").json["snapshots"]
        by_date = {s["date"]: s for s in listed}
        assert by_date["2026-11-13"]["pay_period_start"] == "2026-11-13"
        assert by_date["2026-11-13"]["pay_period_change"] == 3000.0
        assert by_date["2026-11-10"]["pay_period_start"] == "2026-10-15"

    def test_setting_off_keeps_previous_period(self, client):
        snapshot = self.take_snapshots(client, False)
        assert snapshot["pay_period_start"] == "2026-10-15"
        assert snapshot["pay_period_change"] == 0.0
