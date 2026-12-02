# backend/app/schemas/stats.py
from pydantic import BaseModel

from app.models import FacilityCategory


class StatsPeriod(BaseModel):
    month: str  # YYYY-MM
    start: str  # YYYY-MM-DD (WIB)
    end: str  # YYYY-MM-DD (WIB), hari terakhir bulan
    timezone: str
    is_current_month: bool


class StatsTotals(BaseModel):
    broken: int
    in_progress: int
    completed: int
    previous_month: int
    change_percent: float | None


class CategoryCount(BaseModel):
    category: FacilityCategory
    count: int


class DailyCount(BaseModel):
    date: str  # YYYY-MM-DD (WIB)
    count: int


class AiMatch(BaseModel):
    checked: int
    matched: int
    percent: float


class StatsSummary(BaseModel):
    period: StatsPeriod
    totals: StatsTotals
    by_category: list[CategoryCount]
    daily_trend: list[DailyCount]
    ai_match: AiMatch | None = None
