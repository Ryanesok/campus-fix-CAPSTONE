# Plan: Admin Dashboard Statistics (backend)

Request from the project lead: a statistics report in the admin dashboard showing this month's broken property and the trend of the month.

## Decisions (from the lead)

| Topic | Decision |
| --- | --- |
| What is "broken property" | Reports the admin **accepted**. Rejected and pending reports are not counted. |
| Timezone | Asia/Jakarta (WIB, UTC+7) |
| AI match rate | Nice-to-have extra, built (Phase 2) |

### Interpretation to confirm

Status flow is `pending -> accepted -> completed`. A completed report was accepted earlier, so "accepted" is implemented as **status in (`accepted`, `completed`)**. If only `accepted` were counted, a repaired item would disappear from the statistics. The response also splits the total into `in_progress` (accepted) and `completed`, so the dashboard can show both.

### Known limits (no schema change is planned)

- The month a report belongs to is decided by `created_at` (when it was reported). The date it was accepted is not stored, and `updated_at` also changes on admin-note edits, so it cannot be used.
- Status is the **current** status. A report created in October and accepted in November counts in October's statistics once accepted, so a past month can change slightly.

## Endpoint

`GET /api/admin/stats/summary?month=YYYY-MM`

- Admin only, using the existing `require_role(UserRole.ADMIN)`. No token gives 401, a reporter gives 403.
- `month` is optional and defaults to the current month in Jakarta time.
- A malformed month, or a month in the future, returns 422.

### Response shape

```json
{
  "period": {
    "month": "2026-12",
    "start": "2026-12-01",
    "end": "2026-12-31",
    "timezone": "Asia/Jakarta",
    "is_current_month": true
  },
  "totals": {
    "broken": 18,
    "in_progress": 11,
    "completed": 7,
    "previous_month": 12,
    "change_percent": 50.0
  },
  "by_category": [
    {"category": "AC", "count": 7},
    {"category": "KURSI", "count": 4},
    {"category": "LAMPU", "count": 5},
    {"category": "PROYEKTOR", "count": 2},
    {"category": "LAINNYA", "count": 0}
  ],
  "daily_trend": [
    {"date": "2026-12-01", "count": 0},
    {"date": "2026-12-02", "count": 3}
  ],
  "ai_match": null
}
```

Rules:

- `by_category` always lists all five categories in a fixed order, with zero counts included.
- `daily_trend` has one entry per day with zeros filled in. For the **current month** it stops at today, so a chart does not fall to zero for days that have not happened yet.
- `change_percent` is `null` when the previous month has no reports (no division by zero). It can be negative.
- `ai_match` is `null` only when no report that month has an `ai_category` (see Phase 2).

## Design choice: aggregate in Python

The query fetches only `created_at`, `final_category` and `status` for reports in the month's UTC range, then Python converts to Jakarta dates and counts. A second `COUNT` query gives the previous month.

- Why: the logic is testable with the same fake-session approach the other tests use, and it avoids database-specific timezone SQL.
- Trade-off: it loads one row per report in the month. This is fine for campus volumes (hundreds per month). If it ever reaches tens of thousands, move the grouping into SQL.

## Files

| File | Change |
| --- | --- |
| `backend/app/schemas/stats.py` | New: response models |
| `backend/app/api/routes/stats.py` | New: route and month/timezone logic |
| `backend/app/main.py` | Register the new router |
| `backend/tests/test_admin_stats.py` | New: tests |
| `docs/ADMIN_STATS_FRONTEND_HANDOFF.md` | New: contract for the frontend team |

No migration, no new dependency, no new setting.

## Phases

**Phase 1: core (required)**

1. Response schemas.
2. Month parsing and range: Jakarta month start/end converted to UTC, `[start, next_month_start)`.
3. Queries: month rows (status in accepted/completed) and the previous-month count.
4. Aggregation: totals, by category, zero-filled daily trend.
5. Register the router, run the whole suite.

**Phase 2: AI match rate (nice-to-have), built**

- Share of reports in the month where `ai_category` equals `final_category`.
- Scope: all reports submitted that month that have an `ai_category`, regardless of status, because AI accuracy has nothing to do with whether the admin accepted the report.
- Returned as `{"checked": n, "matched": m, "percent": p}`, or `null` when `checked` is 0.
- Caveat: the AI only knows four classes, so a report the user filed as `LAINNYA` always counts as a mismatch. Reports without `ai_category` (the field is optional on submit) are excluded.

## Tests (`test_admin_stats.py`)

- 401 without a token, 403 for a reporter, 200 for an admin.
- Only accepted and completed reports are counted. Pending and rejected are ignored.
- An empty month returns zeros and a full list of days.
- All five categories are present, in fixed order.
- Jakarta boundaries: a report at 2026-11-30 17:30 UTC is 1 December in Jakarta and counts in December. A report at 2026-12-31 17:30 UTC counts in January.
- The current month's trend stops at today. A past month returns every day.
- `change_percent` for a normal case, a decrease, and a zero previous month (`null`).
- Invalid month and future month return 422.
- Phase 2: match rate, zero checked returns `null`, reports without `ai_category` are excluded.

## Risks

- The tests use a fake session, so the real query is not exercised. After building it, open the endpoint in `/docs` against your Supabase data and compare one month with a manual count.
- No index on `created_at`. This is fine at this volume, and no migration is planned.
- The frontend must handle `ai_match: null` and zero-filled data.

## Deployment

A new endpoint only. The deployment team needs just the new commit: no migration, no new variable, no new dependency.

## Open questions for the lead

1. Is `accepted + completed` the right reading of "accepted"?
2. Should the month ever be chosen by the admin (the `month` parameter supports it), or is "this month" enough for now?
