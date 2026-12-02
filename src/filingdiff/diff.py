"""Current/prior line alignment (m2_align_diff).

Alignment has exactly two levels, per the plan: match on ``line_key`` first and
fall back to an exact label match. Anything else stays ``unresolved`` with a
reason; rows are never fuzzy-matched into a plausible but unverified delta.

Every row the extractor emitted produces exactly one ``LineDelta``. Extraction
issues that never became a row (a line split across a page break, a missing
statement, a page without a text layer) also produce an ``unresolved`` entry so
nothing is silently dropped from the diff.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from .locate import (
    REASON_MISSING_CURRENT_VALUE,
    REASON_MISSING_PRIOR_COLUMN,
    ExtractionIssue,
)
from .schema import (
    STATEMENT_NAMES_ZH,
    Statement,
    StatementRow,
    normalize_label,
)

State = Literal["changed", "unchanged", "unresolved"]

REASON_DUPLICATE_LINE = "duplicate_line"

_CENT = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class Cite:
    """Where a line lives in the source PDF.

    ``table_ordinal`` is None for issue-level entries (for example a split
    row) where the extractor could not tie the finding to one table.
    """

    statement: Statement
    page: int
    table_ordinal: int | None

    def to_dict(self) -> dict[str, object]:
        return {
            "statement": self.statement,
            "page": self.page,
            "table_ordinal": self.table_ordinal,
        }


@dataclass(frozen=True, slots=True)
class LineDelta:
    """One aligned statement line, or one explicit unresolved finding."""

    line_key: str | None
    label: str
    current: int | None
    prior: int | None
    delta: int | None
    delta_pct: float | None
    cite: Cite | None
    state: State
    reason: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "line_key": self.line_key,
            "label": self.label,
            "current": self.current,
            "prior": self.prior,
            "delta": self.delta,
            "delta_pct": self.delta_pct,
            "cite": self.cite.to_dict() if self.cite is not None else None,
            "state": self.state,
            "reason": self.reason,
        }


def _delta_pct(delta: int, prior: int) -> float | None:
    """Percent change against the prior period; None when prior is zero."""
    if prior == 0:
        return None
    value = (Decimal(delta) / Decimal(prior) * 100).quantize(
        _CENT, rounding=ROUND_HALF_UP
    )
    return float(value)


def _cite(row: StatementRow) -> Cite:
    return Cite(
        statement=row.statement,
        page=row.page,
        table_ordinal=row.table_ordinal,
    )


def _group_key(row: StatementRow) -> tuple[Statement, str | None, str]:
    """Group current/prior cells of one line.

    A canonical key wins, so recognised aliases across the two periods still
    meet. An unmapped label stays isolated by its exact normalised text.
    """
    if row.line_key is not None:
        return (row.statement, row.line_key, "")
    return (row.statement, None, normalize_label(row.label_raw))


def _from_rows(rows: Sequence[StatementRow]) -> LineDelta:
    currents = [row for row in rows if row.period == "current"]
    priors = [row for row in rows if row.period == "prior"]
    anchor = currents[0] if currents else priors[0]
    label = anchor.label_raw
    cite = _cite(anchor)

    def unresolved(reason: str) -> LineDelta:
        return LineDelta(
            line_key=anchor.line_key,
            label=label,
            current=currents[0].value_yuan if len(currents) == 1 else None,
            prior=priors[0].value_yuan if len(priors) == 1 else None,
            delta=None,
            delta_pct=None,
            cite=cite,
            state="unresolved",
            reason=reason,
        )

    if len(currents) > 1 or len(priors) > 1:
        return unresolved(REASON_DUPLICATE_LINE)

    reason = next((row.reason for row in rows if row.reason is not None), None)
    if reason is not None:
        return unresolved(reason)
    if not currents:
        return unresolved(REASON_MISSING_CURRENT_VALUE)
    if not priors:
        return unresolved(REASON_MISSING_PRIOR_COLUMN)

    current = currents[0].value_yuan
    prior = priors[0].value_yuan
    delta = current - prior
    return LineDelta(
        line_key=anchor.line_key,
        label=label,
        current=current,
        prior=prior,
        delta=delta,
        delta_pct=_delta_pct(delta, prior),
        cite=cite,
        state="unchanged" if delta == 0 else "changed",
        reason=None,
    )


def _from_issue(issue: ExtractionIssue) -> LineDelta:
    if issue.label_raw:
        label = issue.label_raw
    elif issue.statement is not None and issue.page is not None:
        label = "（无行名的数值行）"
    elif issue.statement is not None:
        label = f"合并{STATEMENT_NAMES_ZH[issue.statement]}"
    else:
        label = "整份报告"

    cite = None
    if issue.statement is not None and issue.page is not None:
        cite = Cite(
            statement=issue.statement,
            page=issue.page,
            table_ordinal=None,
        )
    return LineDelta(
        line_key=None,
        label=label,
        current=None,
        prior=None,
        delta=None,
        delta_pct=None,
        cite=cite,
        state="unresolved",
        reason=issue.reason,
    )


def build_deltas(
    rows: Sequence[StatementRow],
    issues: Sequence[ExtractionIssue] = (),
) -> list[LineDelta]:
    """Align current and prior rows into ``LineDelta`` records.

    Row-level unresolved findings come first, in statement/line order; the
    extraction issues that never produced a row follow, so a split line or a
    scanned filing is visible in the same result instead of being dropped.
    """
    groups: dict[tuple[Statement, str | None, str], list[StatementRow]] = {}
    for row in rows:
        groups.setdefault(_group_key(row), []).append(row)

    deltas = [_from_rows(group_rows) for group_rows in groups.values()]
    deltas.extend(_from_issue(issue) for issue in issues)
    return deltas
