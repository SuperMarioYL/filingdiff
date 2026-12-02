"""Terminal and markdown rendering.

m2 renders the terminal delta report: only changed lines, followed by the
explicit unresolved section. The m3 brief renderer (with ``file#page=N``
links) is still a later milestone.
"""

from __future__ import annotations

from collections.abc import Sequence

from .diff import Cite, LineDelta
from .locate import Extraction
from .schema import STATEMENT_NAMES_ZH, Statement


def _page_range(cites: Sequence[Cite]) -> str:
    pages = sorted({cite.page for cite in cites})
    if not pages:
        return "未定位"
    if pages[0] == pages[-1]:
        return f"p.{pages[0]}"
    return f"p.{pages[0]}-{pages[-1]}"


def _statement_title(statement: Statement) -> str:
    return f"合并{STATEMENT_NAMES_ZH[statement]}"


def _amount(value: int | None) -> str:
    return "—" if value is None else f"{value:,}"


def _change(delta: int | None, delta_pct: float | None) -> str:
    if delta is None:
        return "—"
    amount = f"{delta:+,}"
    if delta_pct is None:
        return f"{amount} (n/a)"
    return f"{amount} ({delta_pct:+.2f}%)"


def _unresolved_line(delta: LineDelta) -> str:
    title = _statement_title(delta.cite.statement) if delta.cite else "整份报告"
    page = f"p.{delta.cite.page}" if delta.cite else "全文"
    values: list[str] = []
    if delta.current is not None:
        values.append(f"本期 {_amount(delta.current)}")
    if delta.prior is not None:
        values.append(f"上期 {_amount(delta.prior)}")
    suffix = f"  {' / '.join(values)}" if values else ""
    return f"  [{delta.reason or 'unresolved'}] {title} · {delta.label}  {page}{suffix}"


def render_delta_report(deltas: Sequence[LineDelta]) -> str:
    """Render aligned deltas for the terminal: changed lines plus unresolved."""
    if not deltas:
        return "未提取到可对齐的报表行。"

    lines: list[str] = []
    statements: list[Statement] = []
    for delta in deltas:
        # Entries not tied to a table row (split lines, missing statements)
        # carry table_ordinal None and are reported in the unresolved section.
        if delta.cite is None or delta.cite.table_ordinal is None:
            continue
        if delta.cite.statement not in statements:
            statements.append(delta.cite.statement)

    for statement in statements:
        scoped = [
            delta
            for delta in deltas
            if delta.cite is not None
            and delta.cite.table_ordinal is not None
            and delta.cite.statement == statement
        ]
        changed = [delta for delta in scoped if delta.state == "changed"]
        unchanged = sum(1 for delta in scoped if delta.state == "unchanged")
        unresolved = sum(1 for delta in scoped if delta.state == "unresolved")
        cites = [delta.cite for delta in scoped if delta.cite is not None]
        lines.append(
            f"{_statement_title(statement)}  {_page_range(cites)}  "
            f"{len(scoped)} 行，变化 {len(changed)}，未变 {unchanged}，"
            f"unresolved {unresolved}"
        )
        for delta in changed:
            page = f"p.{delta.cite.page}" if delta.cite else "全文"
            lines.append(
                f"  {delta.label}  {_amount(delta.current)} → {_amount(delta.prior)}  "
                f"{_change(delta.delta, delta.delta_pct)}  {page}"
            )
        lines.append("")

    unresolved_deltas = [delta for delta in deltas if delta.state == "unresolved"]
    if unresolved_deltas:
        lines.append("unresolved（未猜测）:")
        lines.extend(_unresolved_line(delta) for delta in unresolved_deltas)

    return "\n".join(lines).rstrip()


def render_brief(extraction: Extraction) -> str:
    """Render a markdown brief with page citations (m3)."""
    raise NotImplementedError(
        "brief rendering is scheduled for m3_render_eval; this build implements m1 and m2 only"
    )
