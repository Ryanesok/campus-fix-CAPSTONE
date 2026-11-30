# backend/app/api/routes/predictions.py
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from app.ai.classifier import ImageClassifier, get_classifier
from app.ai.policy import apply_prediction_policy
from app.ai.preprocessing import ImageDecodeError
from app.core.auth import CurrentUser, get_current_user
from app.core.config import Settings, get_settings
from app.schemas.prediction import PredictionResponse

router = APIRouter(tags=["predictions"])

# Periksa isi file (magic bytes), bukan hanya ekstensi atau Content-Type.
_SIGNATURES = (b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")


def _is_allowed_image(data: bytes) -> bool:
    if data.startswith(_SIGNATURES):
        return True
    return data[:4] == b"RIFF" and data[8:12] == b"WEBP"


@router.post("/api/predictions", response_model=PredictionResponse)
@router.post("/api/ai/predict", response_model=PredictionResponse)
async def predict(
    photo: UploadFile = File(...),
    _user: CurrentUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    classifier: ImageClassifier = Depends(get_classifier),
) -> PredictionResponse:
    data = await photo.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(413, f"Ukuran foto maksimal {settings.max_upload_mb} MB.")
    if not _is_allowed_image(data):
        raise HTTPException(415, "Format foto harus JPEG, PNG, atau WebP.")

    try:
        raw_result = await run_in_threadpool(classifier.predict_raw, data)
    except ImageDecodeError as exc:
        raise HTTPException(422, "Gambar rusak atau tidak dapat diproses.") from exc
    prediction, _ = apply_prediction_policy(raw_result)
    return PredictionResponse(prediction=prediction)