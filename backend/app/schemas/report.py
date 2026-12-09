# backend/app/schemas/report.py
import re
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models import FacilityCategory, ReportStatus


class ReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    reporter_id: UUID
    photo_path: str
    location: str
    description: str
    category: FacilityCategory
    photo_url: str | None
    admin_note: str | None
    ai_category: FacilityCategory | None
    final_category: FacilityCategory
    status: ReportStatus
    status_changed_by: UUID | None = None
    status_changed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ReportStatusUpdate(BaseModel):
    status: ReportStatus
    admin_note: str | None = Field(default=None, max_length=1000)


_HTML_TAG_RE = re.compile(r"<[a-zA-Z!/][^>]*>")


def validate_report_text(value: str, field_name: str, max_length: int) -> str:
    value = value.strip()
    if not value:
        raise ValueError(f"{field_name} tidak boleh kosong.")
    if len(value) > max_length:
        raise ValueError(f"{field_name} maksimal {max_length} karakter.")
    if _HTML_TAG_RE.search(value):
        raise ValueError(f"{field_name} tidak boleh mengandung tag HTML.")
    return value
