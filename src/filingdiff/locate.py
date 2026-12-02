"""Locate the consolidated three statements and extract rows with page numbers.

Location is conservative: a page joins a statement only when its title or its
table carries a matching header signature or at least two canonical line
labels. Every emitted row keeps the physical page and table ordinal it came
from; a value without a page is never emitted.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .pdf import PdfDocument, PdfPage, PdfTable, load_document
from .schema import (
    STATEMENT_NAMES_ZH,
    STATEMENT_ORDER,
    Period,
    Scope,
    Statement,
    StatementRow,
    Unit,
    canonical_line_key,
    map_period_columns,
    normalize_label,
    parse_amount,
    parse_unit,
    to_yuan,
)

REASON_UNKNOWN_LINE_KEY = "unknown_line_key"
REASON_MISSING_PRIOR_COLUMN = "missing_prior_column"
REASON_MISSING_CURRENT_VALUE = "missing_current_value"
REASON_CROSS_PAGE_BREAK = "cross_page_break"
REASON_MISSING_UNIT = "missing_unit"
REASON_MISSING_TABLE = "missing_table"
REASON_MISSING_HEADER = "missing_header"
REASON_LAYOUT_MISMATCH = "layout_mismatch"
REASON_STATEMENT_NOT_FOUND = "statement_not_found"
REASON_NO_TEXT_LAYER = "no_text_layer"

_CONSOLIDATED_TITLES: dict[str, Statement] = {
    f"合并{name}": statement for statement, name in STATEMENT_NAMES_ZH.items()
}
_PARENT_TITLES: dict[str, Statement] = {
    f"母公司{name}": statement for statement, name in STATEMENT_NAMES_ZH.items()
}

_SECTION_BREAK_RE = re.compile(
    r"^(?:第[一二三四五六七八九十百]+节|财务报表附注|合并财务报表附注|母公司财务报表附注|合并财务报表项目注释)"
)
_WHITESPACE_RE = re.compile(r"\s+")


@dataclass(frozen=True, slots=True)
class ExtractionIssue:
    """A statement-level problem that cannot be attached to an emitted row."""

    statement: Statement | None
    label_raw: str | None
    page: int | None
    reason: str
    detail: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "statement": self.statement,
            "label_raw": self.label_raw,
            "page": self.page,
            "reason": self.reason,
            "detail": self.detail,
        }


@dataclass(frozen=True, slots=True)
class StatementSummary:
    statement: Statement
    scope: Scope
    title: str
    pages: tuple[int, ...]
    row_count: int

    def to_dict(self) -> dict[str, object]:
        return {
            "statement": self.statement,
            "scope": self.scope,
            "title": self.title,
            "pages": list(self.pages),
            "row_count": self.row_count,
        }


@dataclass(frozen=True, slots=True)
class Extraction:
    path: Path
    statements: tuple[StatementSummary, ...]
    rows: tuple[StatementRow, ...]
    issues: tuple[ExtractionIssue, ...]

    def unresolved_by_reason(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for row in self.rows:
            if row.align == "unresolved":
                reason = row.reason or "unresolved"
                counts[reason] = counts.get(reason, 0) + 1
        return counts

    def to_dict(self) -> dict[str, object]:
        return {
            "path": str(self.path),
            "statements": [summary.to_dict() for summary in self.statements],
            "rows": [row.to_dict() for row in self.rows],
            "issues": [issue.to_dict() for issue in self.issues],
        }


@dataclass(slots=True)
class StatementSpan:
    statement: Statement
    scope: Scope
    title: str
    pages: list[PdfPage]


@dataclass(frozen=True, slots=True)
class _PageTitle:
    statement: Statement
    scope: Scope
    raw: str


@dataclass(frozen=True, slots=True)
class _Layout:
    label_col: int
    period_cols: dict[Period, int]
    width: int


def _strip_continuation(text: str) -> tuple[str, bool]:
    for suffix in ("(续)", "（续）"):
        if text.endswith(suffix):
            return text[: -len(suffix)], True
    return text, False


def _page_title(page: PdfPage) -> _PageTitle | None:
    for line in page.text.splitlines():
        text = _WHITESPACE_RE.sub("", line)
        if not text:
            continue
        base, _continuation = _strip_continuation(text)
        statement = _CONSOLIDATED_TITLES.get(base)
        if statement is not None:
            return _PageTitle(statement, "consolidated", line.strip())
        statement = _PARENT_TITLES.get(base)
        if statement is not None:
            return _PageTitle(statement, "parent", line.strip())
    return None


def _row_label_cell(row: tuple[str | None, ...]) -> str | None:
    for cell in row:
        if cell and normalize_label(cell):
            return cell
    return None


def _find_header(
    rows: tuple[tuple[str | None, ...], ...],
) -> tuple[int, int, dict[Period, int]] | None:
    """Find the table header row: a ``项目`` cell plus recognised period cells."""
    for index, row in enumerate(rows):
        cells = [normalize_label(cell) for cell in row]
        if "项目" not in cells:
            continue
        period_cols = map_period_columns(row)
        if period_cols:
            return index, cells.index("项目"), period_cols
    return None


def _canonical_count(table: PdfTable, statement: Statement) -> int:
    return sum(
        1 for row in table.rows if canonical_line_key(statement, _row_label_cell(row))
    )


def _select_table(page: PdfPage, statement: Statement) -> PdfTable | None:
    """Choose the statement table on a page, ignoring note-sized tables."""
    best: PdfTable | None = None
    best_key = (0, 0, 0)
    for table in page.tables:
        has_header = _find_header(table.rows) is not None
        canonical = _canonical_count(table, statement)
        if not has_header and canonical == 0:
            continue
        key = (1 if has_header else 0, canonical, len(table.rows))
        if key > best_key:
            best, best_key = table, key
    return best


def _page_has_statement_content(page: PdfPage, statement: Statement) -> bool:
    for table in page.tables:
        if _find_header(table.rows) is not None:
            return True
        if _canonical_count(table, statement) >= 2:
            return True
    return False


def _is_section_break(page: PdfPage) -> bool:
    for line in page.text.splitlines():
        text = _WHITESPACE_RE.sub("", line)
        if not text:
            continue
        return bool(_SECTION_BREAK_RE.match(text))
    return False


def locate_statements(document: PdfDocument) -> tuple[StatementSpan, ...]:
    """Return the consolidated statement spans, in page order.

    Parent-company statements and pages that only mention a title (for example
    a table of contents) are skipped. Consecutive pages that repeat the same
    title or continue its table stay in one span.
    """
    spans: list[StatementSpan] = []
    active: StatementSpan | None = None

    for page in document.pages:
        title = _page_title(page)

        if title is not None:
            if title.scope != "consolidated" or not _page_has_statement_content(
                page, title.statement
            ):
                active = None
                continue
            if active is not None and active.statement == title.statement:
                active.pages.append(page)
                continue
            active = StatementSpan(
                statement=title.statement,
                scope="consolidated",
                title=title.raw,
                pages=[page],
            )
            spans.append(active)
            continue

        if active is None:
            continue
        if _is_section_break(page):
            active = None
            continue
        if _page_has_statement_content(page, active.statement):
            active.pages.append(page)
        else:
            active = None

    return tuple(spans)


def _cell(cells: tuple[str | None, ...], index: int) -> str | None:
    return cells[index] if 0 <= index < len(cells) else None


def _is_heading_label(label: str) -> bool:
    return label.rstrip().endswith((":", "："))


def _extract_span(span: StatementSpan) -> tuple[list[StatementRow], list[ExtractionIssue]]:
    unit: Unit | None = None
    for page in span.pages:
        unit = parse_unit(page.text)
        if unit is not None:
            break
    if unit is None:
        return [], [
            ExtractionIssue(
                statement=span.statement,
                label_raw=None,
                page=span.pages[0].number,
                reason=REASON_MISSING_UNIT,
                detail="statement header has no 单位; the whole table is unresolved",
            )
        ]

    rows: list[StatementRow] = []
    issues: list[ExtractionIssue] = []
    layout: _Layout | None = None

    for page_index, page in enumerate(span.pages):
        table = _select_table(page, span.statement)
        if table is None:
            if page_index == 0:
                issues.append(
                    ExtractionIssue(
                        statement=span.statement,
                        label_raw=None,
                        page=page.number,
                        reason=REASON_MISSING_TABLE,
                        detail="no statement table on the title page",
                    )
                )
            continue

        header = _find_header(table.rows)
        if header is not None:
            header_index, label_col, period_cols = header
            layout = _Layout(
                label_col=label_col,
                period_cols=period_cols,
                width=max(len(row) for row in table.rows),
            )
            data_start = header_index + 1
        elif layout is not None:
            widths = {len(row) for row in table.rows}
            if widths != {layout.width}:
                issues.append(
                    ExtractionIssue(
                        statement=span.statement,
                        label_raw=None,
                        page=page.number,
                        reason=REASON_LAYOUT_MISMATCH,
                        detail="continuation table does not match the header layout",
                    )
                )
                continue
            data_start = 0
        else:
            issues.append(
                ExtractionIssue(
                    statement=span.statement,
                    label_raw=None,
                    page=page.number,
                    reason=REASON_MISSING_HEADER,
                    detail="table header with 项目 and period columns not found",
                )
            )
            continue

        current_col = layout.period_cols.get("current")
        prior_col = layout.period_cols.get("prior")

        for cells in table.rows[data_start:]:
            label_cell = _cell(cells, layout.label_col)
            label = (label_cell or "").strip()
            normalized = normalize_label(label)

            current = parse_amount(_cell(cells, current_col)) if current_col is not None else None
            prior = parse_amount(_cell(cells, prior_col)) if prior_col is not None else None

            if not normalized:
                if current is not None or prior is not None:
                    issues.append(
                        ExtractionIssue(
                            statement=span.statement,
                            label_raw=None,
                            page=page.number,
                            reason=REASON_CROSS_PAGE_BREAK,
                            detail="numeric row without a label",
                        )
                    )
                continue

            if current is None and prior is None:
                if not _is_heading_label(label):
                    issues.append(
                        ExtractionIssue(
                            statement=span.statement,
                            label_raw=label,
                            page=page.number,
                            reason=REASON_CROSS_PAGE_BREAK,
                            detail="label without values (split across pages?)",
                        )
                    )
                continue

            if current is None:
                issues.append(
                    ExtractionIssue(
                        statement=span.statement,
                        label_raw=label,
                        page=page.number,
                        reason=REASON_MISSING_CURRENT_VALUE,
                        detail="prior-period value without a current-period value",
                    )
                )
                continue

            line_key = canonical_line_key(span.statement, label)
            if prior is None:
                reason: str | None = REASON_MISSING_PRIOR_COLUMN
            elif line_key is None:
                reason = REASON_UNKNOWN_LINE_KEY
            else:
                reason = None
            align = "matched" if line_key is not None and prior is not None else "unresolved"

            rows.append(
                StatementRow(
                    statement=span.statement,
                    scope=span.scope,
                    label_raw=label,
                    line_key=line_key,
                    period="current",
                    value_yuan=to_yuan(current, unit),
                    page=page.number,
                    table_ordinal=table.ordinal,
                    align=align,
                    reason=reason,
                )
            )
            if prior is not None:
                rows.append(
                    StatementRow(
                        statement=span.statement,
                        scope=span.scope,
                        label_raw=label,
                        line_key=line_key,
                        period="prior",
                        value_yuan=to_yuan(prior, unit),
                        page=page.number,
                        table_ordinal=table.ordinal,
                        align=align,
                        reason=reason,
                    )
                )

    return rows, issues


def extract_from_document(document: PdfDocument) -> Extraction:
    """Extract consolidated statement rows from an already loaded document."""
    spans = locate_statements(document)
    span_by_statement: dict[Statement, StatementSpan] = {}
    for span in spans:
        span_by_statement.setdefault(span.statement, span)

    rows: list[StatementRow] = []
    issues: list[ExtractionIssue] = []
    summaries: list[StatementSummary] = []

    if not document.has_text_layer:
        issues.append(
            ExtractionIssue(
                statement=None,
                label_raw=None,
                page=None,
                reason=REASON_NO_TEXT_LAYER,
                detail="no extractable text layer; scanned pages are not OCRed",
            )
        )

    for statement in STATEMENT_ORDER:
        title = f"合并{STATEMENT_NAMES_ZH[statement]}"
        span = span_by_statement.get(statement)
        if span is None:
            summaries.append(
                StatementSummary(
                    statement=statement,
                    scope="consolidated",
                    title=title,
                    pages=(),
                    row_count=0,
                )
            )
            issues.append(
                ExtractionIssue(
                    statement=statement,
                    label_raw=None,
                    page=None,
                    reason=REASON_STATEMENT_NOT_FOUND,
                    detail=f"{title} not found",
                )
            )
            continue

        statement_rows, statement_issues = _extract_span(span)
        rows.extend(statement_rows)
        issues.extend(statement_issues)
        summaries.append(
            StatementSummary(
                statement=statement,
                scope="consolidated",
                title=title,
                pages=tuple(page.number for page in span.pages),
                row_count=len(statement_rows),
            )
        )

    return Extraction(
        path=document.path,
        statements=tuple(summaries),
        rows=tuple(rows),
        issues=tuple(issues),
    )


def extract_document(path: str | Path) -> Extraction:
    """Load a PDF and extract its consolidated three-statement rows."""
    return extract_from_document(load_document(path))
