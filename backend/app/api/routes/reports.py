# backend/app/api/routes/reports.py
from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser, get_current_user, require_role
from app.core.config import get_settings
from app.core.images import detect_image_type, is_allowed_image
from app.core.rate_limit import rate_limit
from app.db.session import get_db
from app.models import FacilityCategory, Report, ReportStatus, UserRole
from app.models.sso import UserSession
from app.schemas.report import ReportResponse, ReportStatusUpdate, validate_report_text
from app.services.sso import report_meaningful_activity
from app.services.storage import (
    delete_report_photo,
    get_report_photo_url,
    get_report_photo_urls,
    upload_report_photo,
)

router = APIRouter(prefix="/api", tags=["reports"])
ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
CATEGORY_ALIASES = {
    "ac": FacilityCategory.AC,
    "kursi": FacilityCategory.KURSI,
    "lampu": FacilityCategory.LAMPU,
    "proyektor": FacilityCategory.PROYEKTOR,
    "lainnya": FacilityCategory.LAINNYA,
}


# Alias dipertahankan karena dipakai oleh tes yang sudah ada.
_is_allowed_image = is_allowed_image


def _get_report_or_404(report_id: UUID, db: Session, *, for_update: bool = False) -> Report:
    report = db.get(Report, report_id, with_for_update=for_update)
    if report is None:
        raise HTTPException(status_code=404, detail="Laporan tidak ditemukan.")
    return report


def _parse_category(value: str, field_name: str) -> FacilityCategory:
    category = CATEGORY_ALIASES.get(value.strip().casefold())
    if category is None:
        allowed = ", ".join(item.value for item in FacilityCategory)
        raise HTTPException(
            status_code=422,
            detail=f"{field_name} tidak valid. Pilih salah satu: {allowed}.",
        )
    return category


def _serialize_report(report: Report, photo_urls: dict[str, str] | None = None) -> ReportResponse:
    response = ReportResponse.model_validate(report)
    if not response.photo_url and report.photo_path:
        url = (photo_urls or {}).get(report.photo_path) or get_report_photo_url(report.photo_path)
        response = response.model_copy(update={"photo_url": url})
    return response


def _serialize_reports(reports: list[Report]) -> list[ReportResponse]:
    # Satu panggilan batch ke Supabase untuk semua foto, bukan satu per laporan.
    photo_urls = get_report_photo_urls([r.photo_path for r in reports if r.photo_path])
    return [_serialize_report(report, photo_urls) for report in reports]


@router.post(
    "/reports",
    response_model=ReportResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("create_report", 15, 60))],
)
async def create_report(
    photo: UploadFile = File(...),
    location: str = Form(...),
    description: str = Form(...),
    category: str = Form(...),
    ai_category: str | None = Form(None),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReportResponse:
    if photo.content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(status_code=415, detail="Format foto harus JPEG, PNG, atau WebP.")

    settings = get_settings()
    data = await photo.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail=f"Ukuran foto maksimal {settings.max_upload_mb} MB.")
    detected_type = detect_image_type(data)
    if detected_type is None or detected_type != photo.content_type:
        raise HTTPException(status_code=415, detail="Isi foto tidak valid.")

    try:
        clean_location = validate_report_text(location, "Lokasi", 255)
        clean_description = validate_report_text(description, "Deskripsi", 5000)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    final_category = _parse_category(category, "Kategori")
    parsed_ai_category = _parse_category(ai_category, "Kategori AI") if ai_category else None

    report_id = uuid4()
    extension = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}[photo.content_type]
    photo_path = f"{current_user.id}/{report_id}.{extension}"
    await run_in_threadpool(upload_report_photo, photo_path, data, photo.content_type)

    report = Report(
        id=report_id,
        reporter_id=current_user.id,
        photo_path=photo_path,
        location=clean_location,
        description=clean_description,
        ai_category=parsed_ai_category,
        final_category=final_category,
        status=ReportStatus.PENDING,
    )
    db.add(report)
    try:
        db.commit()
    except Exception as exc:
        db.rollback()
        # Hindari foto yatim: baris DB gagal tersimpan, jadi foto ikut dihapus.
        await run_in_threadpool(delete_report_photo, photo_path)
        raise HTTPException(status_code=500, detail="Laporan gagal disimpan.") from exc
    db.refresh(report)
    if current_user.session_id is not None and hasattr(db, "get"):
        session_row = db.get(UserSession, current_user.session_id)
        if session_row is not None:
            # httpx sinkron (timeout 3 dtk): jalankan di threadpool agar event loop tidak terblokir.
            await run_in_threadpool(
                report_meaningful_activity, session_row, "create_report", settings
            )
    return _serialize_report(report)


@router.get("/reports/me", response_model=list[ReportResponse])
def get_my_reports(
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ReportResponse]:
    reports = list(
        db.scalars(
            select(Report)
            .where(Report.reporter_id == current_user.id)
            .order_by(Report.created_at.desc())
        )
    )
    return _serialize_reports(reports)


@router.get("/admin/reports", response_model=list[ReportResponse])
def get_admin_reports(
    _admin: CurrentUser = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> list[ReportResponse]:
    reports = list(db.scalars(select(Report).order_by(Report.created_at.desc())))
    return _serialize_reports(reports)


@router.patch("/admin/reports/{report_id}/status", response_model=ReportResponse)
def update_report_status(
    report_id: UUID,
    update: ReportStatusUpdate,
    _admin: CurrentUser = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> ReportResponse:
    # Kunci baris (SELECT ... FOR UPDATE) agar dua admin tidak lolos cek transisi bersamaan.
    report = _get_report_or_404(report_id, db, for_update=True)
    allowed_transitions = {
        ReportStatus.PENDING: {ReportStatus.ACCEPTED, ReportStatus.REJECTED},
        ReportStatus.ACCEPTED: {ReportStatus.COMPLETED},
        ReportStatus.REJECTED: set(),
        ReportStatus.COMPLETED: set(),
    }
    if update.status not in allowed_transitions[report.status]:
        raise HTTPException(
            status_code=409,
            detail=f"Status {report.status.value} tidak dapat diubah menjadi {update.status.value}.",
        )
    note = (update.admin_note or "").strip() or None
    if note is not None:
        try:
            note = validate_report_text(note, "Catatan admin", 1000)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    if update.status is ReportStatus.REJECTED and note is None:
        raise HTTPException(status_code=422, detail="Alasan penolakan wajib diisi.")
    report.status = update.status
    if note is not None:
        report.admin_note = note
    report.status_changed_by = _admin.id
    report.status_changed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(report)
    if _admin.session_id is not None and hasattr(db, "get"):
        session_row = db.get(UserSession, _admin.session_id)
        if session_row is not None:
            report_meaningful_activity(session_row, "update_report_status", get_settings())
    return _serialize_report(report)