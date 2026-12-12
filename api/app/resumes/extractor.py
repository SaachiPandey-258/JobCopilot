"""Hardened in-memory PDF and DOCX text extractor."""

import asyncio
import io
import zipfile

from docx import Document
from pypdf import PdfReader

from app.core.config import settings


class ResumeExtractionError(ValueError):
    """Raised when an uploaded resume fails validation or text extraction."""


class ScannedPDFError(ResumeExtractionError):
    """Raised when a PDF contains no selectable text (likely scanned images)."""


def _validate_pdf_bytes(data: bytes) -> None:
    if not data.startswith(b"%PDF-"):
        raise ResumeExtractionError("Invalid PDF file signature.")


def _validate_docx_bytes(data: bytes) -> None:
    if not data.startswith(b"PK\x03\x04"):
        raise ResumeExtractionError("Invalid DOCX file signature.")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = set(zf.namelist())
            if "word/document.xml" not in names:
                raise ResumeExtractionError("File is not a valid DOCX archive.")
            total_uncompressed = sum(info.file_size for info in zf.infolist())
            if total_uncompressed > settings.resume_max_decompressed_bytes:
                raise ResumeExtractionError(
                    "DOCX decompressed size exceeds the allowed safety limit."
                )
    except zipfile.BadZipFile as exc:
        raise ResumeExtractionError("Corrupted DOCX archive.") from exc


def _extract_pdf_sync(data: bytes) -> str:
    _validate_pdf_bytes(data)
    reader = PdfReader(io.BytesIO(data))
    page_count = len(reader.pages)
    if page_count == 0:
        raise ResumeExtractionError("PDF has no pages.")
    if page_count > settings.resume_max_pages:
        raise ResumeExtractionError(
            f"PDF exceeds maximum allowed page limit ({settings.resume_max_pages} pages)."
        )

    chunks: list[str] = []
    for page in reader.pages:
        text = page.extract_text() or ""
        if text.strip():
            chunks.append(text)

    combined = "\n".join(chunks).strip()
    non_ws_len = len("".join(combined.split()))
    if non_ws_len < 50:
        raise ScannedPDFError(
            "This PDF appears to be a scanned image without selectable text. "
            "Please upload a text-based PDF or DOCX file."
        )
    return combined


def _extract_docx_sync(data: bytes) -> str:
    _validate_docx_bytes(data)
    doc = Document(io.BytesIO(data))
    lines: list[str] = []
    for para in doc.paragraphs:
        if para.text.strip():
            lines.append(para.text.strip())
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                lines.append(" | ".join(cells))
    combined = "\n".join(lines).strip()
    if len("".join(combined.split())) < 20:
        raise ResumeExtractionError("DOCX contains too little readable text.")
    return combined


async def extract_resume_text(filename: str, data: bytes) -> str:
    """Validate and extract text from an uploaded PDF or DOCX entirely in memory."""
    if not data:
        raise ResumeExtractionError("Uploaded file is empty.")
    if len(data) > settings.resume_max_bytes:
        max_mb = settings.resume_max_bytes // (1024 * 1024)
        raise ResumeExtractionError(f"File exceeds maximum allowed size ({max_mb} MB).")

    lower = (filename or "").lower()
    if lower.endswith(".pdf"):
        fn = _extract_pdf_sync
    elif lower.endswith(".docx"):
        fn = _extract_docx_sync
    else:
        raise ResumeExtractionError("Only PDF and DOCX files are supported.")

    try:
        return await asyncio.wait_for(
            asyncio.to_thread(fn, data),
            timeout=settings.resume_parse_timeout_seconds,
        )
    except TimeoutError as exc:
        raise ResumeExtractionError("Resume parsing timed out.") from exc
