# backend/app/core/images.py
"""Deteksi tipe gambar dari isi file (magic bytes), bukan dari Content-Type klien."""


def detect_image_type(data: bytes) -> str | None:
    """Kembalikan MIME type asli (jpeg/png/webp) atau None jika tidak dikenali."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def is_allowed_image(data: bytes) -> bool:
    return detect_image_type(data) is not None
