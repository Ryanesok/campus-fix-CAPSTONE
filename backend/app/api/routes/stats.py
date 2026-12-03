# backend/app/api/routes/stats.py
import re
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser, require_role
from app.db.session import get_db
from app.models import FacilityCategory, Report, ReportStatus, UserRole
from app.schemas.stats import (
    AiMatch,
    CategoryCount,
    DailyCount,
    StatsPeriod,
    StatsSummary,
    StatsTotals,
)

router = APIRouter(prefix="/api/admin/stats", tags=["stats"])

# Asia/Jakarta (WIB) tidak memakai daylight saving, jadi offset tetap UTC+7 sudah tepat
# dan tidak membutuhkan paket tzdata di Windows.
WIB = timezone(timedelta(hours=7))
TIMEZONE_NAME = "Asia/Jakarta"

# "Properti rusak" = laporan yang diterima admin (yang sudah selesai juga pernah diterima).
BROKEN_STATUSES = (ReportStatus.ACCEPTED, ReportStatus.COMPLETED)

_MONTH_RE = re.compile(r"^(\d{4})-(\d{2})$")


def _now_wib() -> datetime:
    return datetime.now(WIB)


def _parse_month(value: str | None, today: date) -> tuple[int, int]:
    if value is None:
        return today.year, today.month
    match = _MONTH_RE.match(value.strip())
    if not match:
        raise HTTPException(status_code=422, detail="Format month harus YYYY-MM.")
    year, month = int(match.group(1)), int(match.group(2))
    if not 1 <= month <= 12 or year < 2000:
        raise HTTPException(status_code=422, detail="Nilai month tidak valid.")
    if (year, month) > (today.year, today.month):
        raise HTTPException(status_code=422, detail="Bulan tidak boleh di masa depan.")
    return year, month


def _shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    index = year * 12 + (month - 1) + delta
    return index // 12, index % 12 + 1


def _month_range_utc(year: int, month: int) -> tuple[datetime, datetime]:
    """Rentang [awal bulan, awal bulan berikutnya) dalam WIB, dikonversi ke UTC."""
    ny, nm = _shift_month(year, month, 1)
    start = datetime(year, month, 1, tzinfo=WIB).astimezone(timezone.utc)
    end = datetime(ny, nm, 1, tzinfo=WIB).astimezone(timezone.utc)
    return start, end


def _to_wib_date(value: datetime) -> date:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(WIB).date()


def _count_in_range(db: Session, start: datetime, end: datetime) -> int:
    stmt = (
        select(func.count())
        .select_from(Report)
        .where(Report.created_at >= start, Report.created_at < end)
        .where(Report.status.in_(BROKEN_STATUSES))
    )
    return int(db.scalar(stmt) or 0)


def _ai_match(db: Session, start: datetime, end: datetime) -> AiMatch | None:
    """Seberapa sering kategori AI sama dengan kategori final.

    Cakupan: semua laporan bulan itu yang punya ai_category, apa pun statusnya,
    karena akurasi AI tidak bergantung pada keputusan admin.
    """
    stmt = (
        select(
            func.count().label("checked"),
            func.count().filter(Report.ai_category == Report.final_category).label("matched"),
        )
        .select_from(Report)
        .where(Report.created_at >= start, Report.created_at < end)
        .where(Report.ai_category.is_not(None))
    )
    row = db.execute(stmt).one()
    checked, matched = int(row[0] or 0), int(row[1] or 0)
    if checked == 0:
        return None
    return AiMatch(checked=checked, matched=matched, percent=round(matched / checked * 100, 1))


@router.get("/summary", response_model=StatsSummary)
def get_stats_summary(
    month: str | None = Query(None, description="Format YYYY-MM; default bulan berjalan (WIB)."),
    _admin: CurrentUser = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> StatsSummary:
    today = _now_wib().date()
    year, mon = _parse_month(month, today)
    is_current = (year, mon) == (today.year, today.month)

    start_utc, end_utc = _month_range_utc(year, mon)
    rows = db.execute(
        select(Report.created_at, Report.final_category, Report.status)
        .where(Report.created_at >= start_utc, Report.created_at < end_utc)
        .where(Report.status.in_(BROKEN_STATUSES))
    ).all()

    days_in_month = monthrange(year, mon)[1]
    last_day = today.day if is_current else days_in_month
    per_day = {day: 0 for day in range(1, last_day + 1)}
    per_category = {category: 0 for category in FacilityCategory}
    in_progress = completed = 0

    for created_at, category, status in rows:
        if status is ReportStatus.ACCEPTED:
            in_progress += 1
        elif status is ReportStatus.COMPLETED:
            completed += 1
        else:
            continue
        per_category[category] += 1
        local = _to_wib_date(created_at)
        if local.day in per_day:
            per_day[local.day] += 1

    broken = in_progress + completed

    py, pm = _shift_month(year, mon, -1)
    prev_start, prev_end = _month_range_utc(py, pm)
    previous = _count_in_range(db, prev_start, prev_end)
    change = round((broken - previous) / previous * 100, 1) if previous else None

    return StatsSummary(
        period=StatsPeriod(
            month=f"{year:04d}-{mon:02d}",
            start=date(year, mon, 1).isoformat(),
            end=date(year, mon, days_in_month).isoformat(),
            timezone=TIMEZONE_NAME,
            is_current_month=is_current,
        ),
        totals=StatsTotals(
            broken=broken,
            in_progress=in_progress,
            completed=completed,
            previous_month=previous,
            change_percent=change,
        ),
        by_category=[CategoryCount(category=c, count=n) for c, n in per_category.items()],
        daily_trend=[
            DailyCount(date=date(year, mon, day).isoformat(), count=count)
            for day, count in per_day.items()
        ],
        ai_match=_ai_match(db, start_utc, end_utc),
    )
