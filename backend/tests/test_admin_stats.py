# backend/tests/test_admin_stats.py
"""Admin statistics endpoint: month logic, Jakarta boundaries, aggregation, access control.
Uses a fake session, so the real SQL is not executed."""
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.routes import stats as stats_module
from app.api.routes.stats import WIB, _month_range_utc
from app.core.auth import CurrentUser, get_current_user
from app.db.session import get_db
from app.main import app
from app.models import FacilityCategory, ReportStatus, UserRole

client = TestClient(app)

URL = "/api/admin/stats/summary"
TODAY = datetime(2026, 12, 2, 10, 0, tzinfo=WIB)


def utc(y, m, d, hh=0, mm=0):
    return datetime(y, m, d, hh, mm, tzinfo=timezone.utc)


class _Result:
    def __init__(self, rows, one=(0, 0)):
        self._rows = rows
        self._one = one

    def all(self):
        return self._rows

    def one(self):
        return self._one


class FakeDB:
    def __init__(self, rows=(), previous=0, ai=(0, 0)):
        self.rows = list(rows)
        self.previous = previous
        self.ai = ai  # (checked, matched)
        self.statements = []

    def execute(self, stmt):
        self.statements.append(stmt)
        return _Result(self.rows, self.ai)

    def scalar(self, stmt):
        self.statements.append(stmt)
        return self.previous

    def close(self):
        pass


@pytest.fixture(autouse=True)
def _setup():
    stats_module_now = stats_module._now_wib
    stats_module._now_wib = lambda: TODAY
    yield
    stats_module._now_wib = stats_module_now
    app.dependency_overrides.clear()


def _login(role=UserRole.ADMIN):
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(id=uuid4(), role=role)


def _db(rows=(), previous=0, ai=(0, 0)):
    db = FakeDB(rows, previous, ai)
    app.dependency_overrides[get_db] = lambda: db
    return db


def _row(created_at, category=FacilityCategory.AC, status=ReportStatus.ACCEPTED):
    return (created_at, category, status)


# ---------- access control ----------


def test_requires_token():
    assert client.get(URL).status_code == 401


def test_reporter_forbidden():
    _login(UserRole.REPORTER)
    _db()
    assert client.get(URL).status_code == 403


def test_admin_ok_defaults_to_current_month():
    _login()
    _db()
    r = client.get(URL)
    assert r.status_code == 200
    body = r.json()
    assert body["period"]["month"] == "2026-12"
    assert body["period"]["is_current_month"] is True
    assert body["period"]["timezone"] == "Asia/Jakarta"
    assert body["ai_match"] is None


# ---------- empty / shape ----------


def test_empty_past_month_has_zeros_and_all_days():
    _login()
    _db()
    body = client.get(URL, params={"month": "2026-11"}).json()
    assert body["totals"] == {
        "broken": 0,
        "in_progress": 0,
        "completed": 0,
        "previous_month": 0,
        "change_percent": None,
    }
    assert len(body["daily_trend"]) == 30
    assert all(d["count"] == 0 for d in body["daily_trend"])
    assert body["period"]["start"] == "2026-11-01" and body["period"]["end"] == "2026-11-30"
    assert body["period"]["is_current_month"] is False


def test_all_five_categories_in_fixed_order():
    _login()
    _db()
    cats = [c["category"] for c in client.get(URL).json()["by_category"]]
    assert cats == ["AC", "KURSI", "LAMPU", "PROYEKTOR", "LAINNYA"]


# ---------- aggregation ----------


def test_counts_split_status_and_category():
    _login()
    _db(
        [
            _row(utc(2026, 12, 1, 3), FacilityCategory.AC, ReportStatus.ACCEPTED),
            _row(utc(2026, 12, 1, 4), FacilityCategory.AC, ReportStatus.COMPLETED),
            _row(utc(2026, 12, 2, 1), FacilityCategory.LAMPU, ReportStatus.COMPLETED),
        ]
    )
    body = client.get(URL).json()
    assert body["totals"]["broken"] == 3
    assert body["totals"]["in_progress"] == 1
    assert body["totals"]["completed"] == 2
    counts = {c["category"]: c["count"] for c in body["by_category"]}
    assert counts == {"AC": 2, "KURSI": 0, "LAMPU": 1, "PROYEKTOR": 0, "LAINNYA": 0}
    trend = {d["date"]: d["count"] for d in body["daily_trend"]}
    assert trend == {"2026-12-01": 2, "2026-12-02": 1}


def test_query_only_selects_accepted_and_completed():
    _login()
    db = _db()
    client.get(URL)
    sql = str(db.statements[0].compile(compile_kwargs={"literal_binds": False}))
    assert "status IN" in sql
    params = db.statements[0].compile().params
    values = {getattr(v, "value", v) for v in sum((list(p) if isinstance(p, (list, tuple)) else [p] for p in params.values()), [])}
    assert "accepted" in values and "completed" in values
    assert "pending" not in values and "rejected" not in values


# ---------- Jakarta boundaries ----------


def test_month_range_is_jakarta_month_in_utc():
    start, end = _month_range_utc(2026, 12)
    assert start == utc(2026, 11, 30, 17, 0)
    assert end == utc(2026, 12, 31, 17, 0)


def test_utc_evening_counts_as_next_day_in_jakarta():
    _login()
    # 2026-11-30 17:30 UTC == 2026-12-01 00:30 WIB
    _db([_row(utc(2026, 11, 30, 17, 30))])
    trend = {d["date"]: d["count"] for d in client.get(URL).json()["daily_trend"]}
    assert trend["2026-12-01"] == 1


# ---------- trend length ----------


def test_current_month_trend_stops_at_today():
    _login()
    _db()
    dates = [d["date"] for d in client.get(URL).json()["daily_trend"]]
    assert dates == ["2026-12-01", "2026-12-02"]


# ---------- change percent ----------


@pytest.mark.parametrize(
    "broken,previous,expected",
    [(18, 12, 50.0), (6, 12, -50.0), (5, 0, None)],
)
def test_change_percent(broken, previous, expected):
    _login()
    rows = [_row(utc(2026, 12, 1, 3)) for _ in range(broken)]
    _db(rows, previous=previous)
    totals = client.get(URL).json()["totals"]
    assert totals["previous_month"] == previous
    assert totals["change_percent"] == expected


# ---------- validation ----------


@pytest.mark.parametrize("value", ["2026-13", "2026-00", "abc", "2026-1", "1999-05", "2027-01", "2026-12-01"])
def test_invalid_or_future_month_returns_422(value):
    _login()
    _db()
    assert client.get(URL, params={"month": value}).status_code == 422


# ---------- phase 2: AI match ----------


def test_ai_match_percent():
    _login()
    _db(ai=(20, 17))
    assert client.get(URL).json()["ai_match"] == {"checked": 20, "matched": 17, "percent": 85.0}


def test_ai_match_rounds_to_one_decimal():
    _login()
    _db(ai=(3, 1))
    assert client.get(URL).json()["ai_match"]["percent"] == 33.3


def test_ai_match_is_null_when_nothing_checked():
    _login()
    _db(ai=(0, 0))
    assert client.get(URL).json()["ai_match"] is None


def test_ai_match_query_ignores_status_and_excludes_missing_ai_category():
    _login()
    db = _db(ai=(1, 1))
    client.get(URL)
    sql = str(db.statements[-1].compile())  # the AI query runs last
    assert "ai_category IS NOT NULL" in sql
    assert "status" not in sql
