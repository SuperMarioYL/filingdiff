"""Terminal and markdown rendering.

The terminal delta report lists changed lines followed by the explicit
unresolved section. The m3 brief adds a markdown document in which every
changed line carries a ``file#page=N`` link back to the source PDF page.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote

from .diff import Cite, LineDelta
from .schema import STATEMENT_NAMES_ZH, STATEMENT_ORDER, Statement

_YI = Decimal(100_000_000)
_WAN = Decimal(10_000)

NOT_ADVICE = "只呈现报表事实与页码，不构成任何投资建议。"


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


def _compact(value: int | None) -> str:
    """Display a yuan value in 亿/万 so a brief stays readable."""
    if value is None:
        return "—"
    sign = "-" if value < 0 else ""
    magnitude = abs(value)
    if magnitude >= _YI:
        scaled = (Decimal(magnitude) / _YI).quantize(Decimal("0.01"))
        return f"{sign}{scaled:,.2f} 亿"
    if magnitude >= _WAN:
        scaled = (Decimal(magnitude) / _WAN).quantize(Decimal("0.01"))
        return f"{sign}{scaled:,.2f} 万"
    return f"{value:,} 元"


def _compact_signed(value: int) -> str:
    text = _compact(abs(value))
    if text.endswith(" 元"):
        return f"{value:+,} 元"
    return f"{'+' if value > 0 else '-'}{text}"


def _change(delta: int | None, delta_pct: float | None) -> str:
    if delta is None:
        return "—"
    amount = f"{delta:+,}"
    if delta_pct is None:
        return f"{amount} (n/a)"
    return f"{amount} ({delta_pct:+.2f}%)"


def _link_target(source: Path, link_base: Path, page: int) -> str:
    """Relative URL from the markdown file to the source PDF page."""
    relative = os.path.relpath(source.resolve(), link_base.resolve())
    return f"{quote(Path(relative).as_posix(), safe='/')}#page={page}"


def _page_link(source: Path, link_base: Path, page: int) -> str:
    return f"[p.{page}]({_link_target(source, link_base, page)})"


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


def _table_deltas(deltas: Sequence[LineDelta]) -> list[LineDelta]:
    """Deltas tied to a real table row, in extraction order."""
    return [
        delta
        for delta in deltas
        if delta.cite is not None and delta.cite.table_ordinal is not None
    ]


def render_delta_report(
    deltas: Sequence[LineDelta], source: Path | None = None
) -> str:
    """Render aligned deltas for the terminal: changed lines plus unresolved.

    When ``source`` is given each page citation also names the PDF page
    fragment, so the terminal brief and the markdown brief agree on provenance.
    """
    if not deltas:
        return "未提取到可对齐的报表行。"

    lines: list[str] = []
    statements: list[Statement] = []
    for delta in _table_deltas(deltas):
        if delta.cite is not None and delta.cite.statement not in statements:
            statements.append(delta.cite.statement)

    for statement in statements:
        scoped = [
            delta
            for delta in _table_deltas(deltas)
            if delta.cite is not None and delta.cite.statement == statement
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
            if delta.cite is None:
                continue
            page = f"p.{delta.cite.page}"
            if source is not None:
                page = f"{page} {source.name}#page={delta.cite.page}"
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


def render_brief_terminal(deltas: Sequence[LineDelta], source: Path) -> str:
    """Terminal brief: the delta report plus the source and the caveat."""
    header = [
        f"FilingDiff 简报 — {source.name}",
        NOT_ADVICE,
        "",
    ]
    return "\n".join(header) + render_delta_report(deltas, source)


def _summary_row(
    statement: Statement,
    scoped: Sequence[LineDelta],
) -> str:
    cites = [delta.cite for delta in scoped if delta.cite is not None]
    changed = sum(1 for delta in scoped if delta.state == "changed")
    unchanged = sum(1 for delta in scoped if delta.state == "unchanged")
    unresolved = sum(1 for delta in scoped if delta.state == "unresolved")
    return (
        f"| {_statement_title(statement)} | {_page_range(cites)} | {len(scoped)} "
        f"| {changed} | {unchanged} | {unresolved} |"
    )


def _markdown_unresolved(delta: LineDelta, source: Path, link_base: Path) -> str:
    statement = _statement_title(delta.cite.statement) if delta.cite else "整份报告"
    if delta.cite is not None:
        page = _page_link(source, link_base, delta.cite.page)
    else:
        page = "全文"
    return (
        f"| `{delta.reason or 'unresolved'}` | {statement} | {delta.label} | {page} "
        f"| {_compact(delta.current)} | {_compact(delta.prior)} |"
    )


def render_brief_markdown(
    deltas: Sequence[LineDelta],
    source: Path,
    *,
    link_base: Path | None = None,
    generated_on: str | None = None,
) -> str:
    """Render the markdown brief with a ``file#page=N`` link per changed line.

    ``link_base`` is the directory the markdown file is written to; page links
    are relative to it so the brief works next to the PDF and from the repo
    root alike.
    """
    base = link_base if link_base is not None else Path.cwd()
    today = generated_on if generated_on is not None else date.today().isoformat()
    source_link = quote(Path(os.path.relpath(source.resolve(), base.resolve())).as_posix(), safe="/")

    lines: list[str] = [
        f"# FilingDiff 简报 — {source.name}",
        "",
        NOT_ADVICE,
        "",
        f"- 源文件：[{source.name}]({source_link})",
        f"- 生成日期：{today}",
        "- 范围：合并资产负债表 / 合并利润表 / 合并现金流量表（本期 / 上期列）",
        "",
        "## 概览",
        "",
        "| 报表 | 页码 | 行数 | 变化 | 未变 | unresolved |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]

    table_deltas = _table_deltas(deltas)
    for statement in STATEMENT_ORDER:
        scoped = [
            delta
            for delta in table_deltas
            if delta.cite is not None and delta.cite.statement == statement
        ]
        if scoped:
            lines.append(_summary_row(statement, scoped))

    for statement in STATEMENT_ORDER:
        scoped = [
            delta
            for delta in table_deltas
            if delta.cite is not None
            and delta.cite.statement == statement
            and delta.state == "changed"
        ]
        if not scoped:
            continue
        lines.extend(
            [
                "",
                f"## {_statement_title(statement)}",
                "",
                "| 行名 | 本期 | 上期 | 差额 | 变化 | 引用 |",
                "| --- | ---: | ---: | ---: | ---: | --- |",
            ]
        )
        for delta in scoped:
            assert delta.cite is not None
            lines.append(
                f"| {delta.label} | {_compact(delta.current)} | {_compact(delta.prior)} "
                f"| {_compact_signed(delta.delta) if delta.delta is not None else '—'} "
                f"| {_fmt_pct(delta.delta_pct)} "
                f"| {_page_link(source, base, delta.cite.page)} |"
            )

    unresolved = [delta for delta in deltas if delta.state == "unresolved"]
    if unresolved:
        lines.extend(
            [
                "",
                "## unresolved（未猜测）",
                "",
                "| 原因 | 报表 | 行名 | 页码 | 本期 | 上期 |",
                "| --- | --- | --- | --- | ---: | ---: |",
            ]
        )
        lines.extend(
            _markdown_unresolved(delta, source, base) for delta in unresolved
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "叙述性内容（董事会讨论、业绩说明）不在本简报范围内。",
            "",
        ]
    )
    return "\n".join(lines)


def _fmt_pct(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value:+.2f}%"
