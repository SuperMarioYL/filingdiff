from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from filingdiff.cli import app
from filingdiff.diff import build_deltas
from filingdiff.locate import extract_document
from filingdiff.schema import StatementRow


def _diff(path: Path):
    extraction = extract_document(path)
    return build_deltas(extraction.rows, extraction.issues), extraction


def _row(
    label: str,
    period: str,
    value: int,
    *,
    line_key: str | None = "revenue",
    reason: str | None = None,
    page: int = 1,
) -> StatementRow:
    return StatementRow(
        statement="income",
        scope="consolidated",
        label_raw=label,
        line_key=line_key,
        period=period,  # type: ignore[arg-type]
        value_yuan=value,
        page=page,
        table_ordinal=1,
        align="unresolved" if reason is not None else "matched",
        reason=reason,
    )


def test_annual_report_has_changed_unchanged_and_unresolved_states(
    fixture_paths: dict[str, Path],
) -> None:
    deltas, _ = _diff(fixture_paths["annual_report"])

    assert len(deltas) == 34
    states = [delta.state for delta in deltas]
    assert states.count("changed") == 32
    assert states.count("unchanged") == 1
    assert states.count("unresolved") == 1

    cash = next(delta for delta in deltas if delta.label == "货币资金")
    assert cash.state == "changed"
    assert cash.current == 10_512_000_000
    assert cash.prior == 12_034_000_000
    assert cash.delta == -1_522_000_000
    assert cash.delta_pct == pytest.approx(-12.65, abs=0.01)
    assert cash.cite is not None
    assert (cash.cite.statement, cash.cite.page, cash.cite.table_ordinal) == (
        "balance_sheet",
        1,
        1,
    )

    paid_in = next(delta for delta in deltas if delta.label == "实收资本")
    assert paid_in.state == "unchanged"
    assert paid_in.delta == 0
    assert paid_in.delta_pct == 0.0

    # A label outside the canonical vocabulary keeps both raw values but is
    # never turned into a delta.
    other = next(delta for delta in deltas if delta.label == "其他权益工具投资")
    assert other.state == "unresolved"
    assert other.reason == "unknown_line_key"
    assert other.line_key is None
    assert other.current == 600_000_000
    assert other.prior == 550_000_000
    assert other.delta is None
    assert other.delta_pct is None
    assert other.cite is not None and other.cite.page == 1


def test_cross_page_rows_keep_their_own_page_and_the_split_row_stays_unresolved(
    fixture_paths: dict[str, Path],
) -> None:
    deltas, _ = _diff(fixture_paths["cross_page"])

    by_label = {delta.label: delta for delta in deltas}
    assert by_label["货币资金"].cite is not None
    assert by_label["货币资金"].cite.page == 1
    assert by_label["资产总计"].cite is not None
    assert by_label["资产总计"].cite.page == 2

    split = [delta for delta in deltas if delta.label == "一年内到期的非流动资产"]
    assert len(split) == 1
    assert split[0].state == "unresolved"
    assert split[0].reason == "cross_page_break"
    assert split[0].cite is not None and split[0].cite.page == 1
    assert split[0].current is None and split[0].prior is None

    # The orphaned numbers on the next page are surfaced too, not dropped.
    orphan = [
        delta
        for delta in deltas
        if delta.reason == "cross_page_break"
        and delta.cite is not None
        and delta.cite.page == 2
    ]
    assert len(orphan) == 1
    assert orphan[0].cite is not None and orphan[0].cite.table_ordinal is None


def test_missing_prior_column_marks_every_income_line_unresolved(
    fixture_paths: dict[str, Path],
) -> None:
    deltas, _ = _diff(fixture_paths["missing_prior"])

    income = [
        delta
        for delta in deltas
        if delta.cite is not None
        and delta.cite.statement == "income"
        and delta.cite.table_ordinal is not None
    ]
    assert len(income) == 10
    for delta in income:
        assert delta.state == "unresolved"
        assert delta.reason == "missing_prior_column"
        assert delta.current is not None
        assert delta.prior is None
        assert delta.delta is None
        assert delta.delta_pct is None
        assert delta.cite is not None and delta.cite.page == 2

    # The statements that do carry both columns still align normally.
    cash = next(delta for delta in deltas if delta.label == "期末现金及现金等价物余额")
    assert cash.state == "changed"
    assert cash.cite is not None and cash.cite.page == 3


def test_scanned_pdf_is_wholly_unresolved_without_invented_values(
    fixture_paths: dict[str, Path],
) -> None:
    deltas, extraction = _diff(fixture_paths["scanned_no_text"])

    assert extraction.rows == ()
    assert deltas
    assert all(delta.state == "unresolved" for delta in deltas)
    assert any(delta.reason == "no_text_layer" for delta in deltas)
    assert all(delta.current is None and delta.prior is None for delta in deltas)
    assert all(delta.delta is None and delta.delta_pct is None for delta in deltas)
    assert all(delta.cite is None for delta in deltas)


def test_prior_zero_yields_null_percentage_not_infinity() -> None:
    deltas = build_deltas(
        [
            _row("营业收入", "current", 100),
            _row("营业收入", "prior", 0),
        ]
    )

    assert len(deltas) == 1
    assert deltas[0].state == "changed"
    assert deltas[0].delta == 100
    assert deltas[0].delta_pct is None


def test_unchanged_zero_prior_line_is_unchanged() -> None:
    deltas = build_deltas(
        [
            _row("营业收入", "current", 0),
            _row("营业收入", "prior", 0),
        ]
    )

    assert len(deltas) == 1
    assert deltas[0].state == "unchanged"
    assert deltas[0].delta == 0
    assert deltas[0].delta_pct is None


def test_duplicate_line_in_one_period_is_unresolved_instead_of_merged() -> None:
    deltas = build_deltas(
        [
            _row("营业收入", "current", 100),
            _row("营业收入", "current", 999),
            _row("营业收入", "prior", 90),
        ]
    )

    assert len(deltas) == 1
    assert deltas[0].state == "unresolved"
    assert deltas[0].reason == "duplicate_line"
    assert deltas[0].current is None
    assert deltas[0].delta is None


def test_cli_diff_json_emits_line_delta_records(
    fixture_paths: dict[str, Path],
) -> None:
    result = CliRunner().invoke(
        app, ["diff", str(fixture_paths["annual_report"]), "--json"]
    )

    assert result.exit_code == 0
    records = json.loads(result.stdout)
    assert len(records) == 34
    assert set(records[0]) == {
        "line_key",
        "label",
        "current",
        "prior",
        "delta",
        "delta_pct",
        "cite",
        "state",
        "reason",
    }

    cash = next(record for record in records if record["label"] == "货币资金")
    assert cash["state"] == "changed"
    assert cash["cite"] == {
        "statement": "balance_sheet",
        "page": 1,
        "table_ordinal": 1,
    }

    unresolved = next(
        record for record in records if record["label"] == "其他权益工具投资"
    )
    assert unresolved["state"] == "unresolved"
    assert unresolved["reason"] == "unknown_line_key"
    assert unresolved["delta"] is None


def test_cli_diff_prints_changed_lines_and_unresolved_section(
    fixture_paths: dict[str, Path],
) -> None:
    result = CliRunner().invoke(app, ["diff", str(fixture_paths["annual_report"])])

    assert result.exit_code == 0
    output = result.stdout
    assert "货币资金" in output
    assert "p.1" in output
    # Unchanged rows are summarised in the header, not listed line by line.
    assert "实收资本" not in output
    assert "unresolved（未猜测）" in output
    assert "其他权益工具投资" in output
    assert "unknown_line_key" in output


def test_cli_diff_writes_diff_json(
    fixture_paths: dict[str, Path], tmp_path: Path
) -> None:
    output = tmp_path / "diff.json"

    result = CliRunner().invoke(
        app, ["diff", str(fixture_paths["missing_prior"]), "-o", str(output)]
    )

    assert result.exit_code == 0
    records = json.loads(output.read_text(encoding="utf-8"))
    assert len(records) == 34
    assert sum(1 for record in records if record["reason"] == "missing_prior_column") == 10
