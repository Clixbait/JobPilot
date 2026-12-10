"""Resume storage/parsing and cover letter PDF generation."""

import io
import re
import unicodedata
from datetime import date
from pathlib import Path

from fpdf import FPDF
from pypdf import PdfReader
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Resume

MAX_RESUME_BYTES = 5 * 1024 * 1024
MAX_RESUME_TEXT = 8000


def _legacy_path(user_id: int) -> Path:
    """Where JobPilot <= v0.8 kept resumes on disk."""
    return Path(get_settings().uploads_dir) / str(user_id) / "resume.pdf"


def save_resume(db: Session, user_id: int, data: bytes, filename: str = "resume.pdf") -> str:
    """Validate and store a resume PDF in the database. Returns the extracted text."""
    if len(data) > MAX_RESUME_BYTES:
        raise ValueError("Resume must be under 5 MB")
    if not data.startswith(b"%PDF"):
        raise ValueError("Resume must be a PDF file")
    text = extract_pdf_text(data)
    if len(text.strip()) < 50:
        raise ValueError("Couldn't read text from that PDF. Export it from Word/Google Docs as PDF and try again.")
    row = db.get(Resume, user_id)
    if row is None:
        db.add(Resume(user_id=user_id, filename=filename[:300], data=data))
    else:
        row.filename, row.data = filename[:300], data
    return text


def load_resume(db: Session, user_id: int) -> bytes | None:
    row = db.get(Resume, user_id)
    if row is not None:
        return row.data
    # One-off import of a resume uploaded before resumes lived in the database.
    legacy = _legacy_path(user_id)
    if legacy.exists():
        data = legacy.read_bytes()
        db.add(Resume(user_id=user_id, filename="resume.pdf", data=data))
        db.flush()
        return data
    return None


MAX_RESUME_PAGES = 10


def extract_pdf_text(data: bytes) -> str:
    """Text from a PDF. Untrusted input: malformed or huge files are rejected
    with a ValueError rather than crashing or tying up the server."""
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ValueError("That PDF is password-protected. Export an unprotected copy and try again.")
        if len(reader.pages) > MAX_RESUME_PAGES:
            raise ValueError(f"Resume must be {MAX_RESUME_PAGES} pages or fewer")
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
    except ValueError:
        raise
    except Exception as exc:  # pypdf raises many types on broken files
        raise ValueError("Couldn't read that PDF. Export it again from Word/Google Docs and retry.") from exc
    return re.sub(r"[ \t]+", " ", text).strip()[:MAX_RESUME_TEXT]


def safe_filename(*parts: str) -> str:
    joined = "_".join(p for p in parts if p)
    joined = re.sub(r"[^A-Za-z0-9]+", "_", joined).strip("_")
    return joined[:80] or "document"


_REPLACEMENTS = {
    "‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-",
    "…": "...", " ": " ", "•": "-",
}


def _latin1(text: str) -> str:
    """The built-in PDF fonts only cover Latin-1, so normalise smart quotes etc."""
    for k, v in _REPLACEMENTS.items():
        text = text.replace(k, v)
    text = unicodedata.normalize("NFKD", text)
    return text.encode("latin-1", "ignore").decode("latin-1")


def cover_letter_pdf(*, text: str, user_name: str | None, user_email: str) -> bytes:
    pdf = FPDF(format="A4")
    pdf.set_margins(22, 22, 22)
    pdf.set_auto_page_break(auto=True, margin=22)
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 9, _latin1(user_name or "Cover Letter"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(90, 90, 90)
    pdf.cell(0, 6, _latin1(user_email), new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 6, date.today().strftime("%d %B %Y"), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(6)

    pdf.set_text_color(20, 20, 20)
    pdf.set_font("Helvetica", "", 11)
    for paragraph in _latin1(text).split("\n"):
        if paragraph.strip():
            pdf.multi_cell(0, 6, paragraph.strip(), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(2)
        else:
            pdf.ln(2)
    return bytes(pdf.output())
