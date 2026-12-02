"""PDF access. This is the only module that opens a PDF.

``pdfplumber`` page numbers are 1-based physical page numbers; that value is
carried through unchanged so every emitted row can point back to the original
page (``file#page=N`` in later milestones).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pdfplumber


@dataclass(frozen=True, slots=True)
class PdfTable:
    """A table on one page; ``ordinal`` is its 1-based position on that page."""

    ordinal: int
    rows: tuple[tuple[str | None, ...], ...]


@dataclass(frozen=True, slots=True)
class PdfPage:
    number: int
    text: str
    tables: tuple[PdfTable, ...]


@dataclass(frozen=True, slots=True)
class PdfDocument:
    path: Path
    pages: tuple[PdfPage, ...]

    @property
    def has_text_layer(self) -> bool:
        """False for a scanned/image-only PDF (all pages extract to "")."""
        return any(page.text.strip() for page in self.pages)


def load_document(path: str | Path) -> PdfDocument:
    """Load page text, tables, and physical page numbers from a PDF."""
    pdf_path = Path(path)
    if not pdf_path.is_file():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    with pdfplumber.open(pdf_path) as pdf:
        pages = tuple(
            PdfPage(
                number=page.page_number,
                text=page.extract_text() or "",
                tables=tuple(
                    PdfTable(
                        ordinal=ordinal,
                        rows=tuple(tuple(row) for row in table),
                    )
                    for ordinal, table in enumerate(page.extract_tables() or (), start=1)
                ),
            )
            for page in pdf.pages
        )

    return PdfDocument(path=pdf_path, pages=pages)
