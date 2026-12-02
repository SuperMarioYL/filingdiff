from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from filingdiff.cli import app
from filingdiff.locate import extract_document
from filingdiff.schema import STATEMENT_ORDER


def test_locates_three_consolidated_statements(fixture_paths: dict[str, Path]) -> None:
    extraction = extract_document(fixture_paths["annual_report"])

    summaries = {summary.statement: summary for summary in extraction.statements}
    assert tuple(summaries) == STATEMENT_ORDER
    assert summaries["balance_sheet"].pages == (1,)
    assert summaries["income"].pages == (3,)
    assert summaries["cash_flow"].pages == (4,)
    assert all(summary.scope == "consolidated" for summary in summaries.values())


def test_parent_company_statement_is_not_extracted(fixture_paths: dict[str, Path]) -> None:
    extraction = extract_document(fixture_paths["annual_report"])

    parents = [row for row in extraction.rows if row.scope != "consolidated"]
    assert parents == []
    # The parent balance sheet sits on page 2 and must contribute no rows.
    assert {row.page for row in extraction.rows} == {1, 3, 4}


def test_every_emitted_row_has_a_page_and_table_ordinal(
    fixture_paths: dict[str, Path],
) -> None:
    for name in ("annual_report", "cross_page", "missing_prior"):
        extraction = extract_document(fixture_paths[name])
        summary_pages = {
            summary.statement: set(summary.pages) for summary in extraction.statements
        }

        assert extraction.rows, name
        for row in extraction.rows:
            assert isinstance(row.page, int) and row.page >= 1
            assert row.page in summary_pages[row.statement]
            assert isinstance(row.table_ordinal, int) and row.table_ordinal >= 1
            assert isinstance(row.value_yuan, int)
            assert row.scope == "consolidated"


def test_wan_unit_is_converted_to_yuan(fixture_paths: dict[str, Path]) -> None:
    extraction = extract_document(fixture_paths["annual_report"])

    current = next(
        row
        for row in extraction.rows
        if row.line_key == "cash_and_equivalents" and row.period == "current"
    )
    prior = next(
        row
        for row in extraction.rows
        if row.line_key == "cash_and_equivalents" and row.period == "prior"
    )
    # 1,051,200.00 万元 and 1,203,400.00 万元.
    assert current.value_yuan == 10_512_000_000
    assert prior.value_yuan == 12_034_000_000
    assert current.page == prior.page == 1


def test_unknown_label_is_explicitly_unresolved(fixture_paths: dict[str, Path]) -> None:
    extraction = extract_document(fixture_paths["annual_report"])

    rows = [row for row in extraction.rows if row.label_raw == "其他权益工具投资"]
    assert len(rows) == 2
    for row in rows:
        assert row.line_key is None
        assert row.align == "unresolved"
        assert row.reason == "unknown_line_key"
        assert row.page == 1


def test_cross_page_statement_keeps_each_rows_own_page(
    fixture_paths: dict[str, Path],
) -> None:
    extraction = extract_document(fixture_paths["cross_page"])

    summary = next(
        s for s in extraction.statements if s.statement == "balance_sheet"
    )
    assert summary.pages == (1, 2)

    cash = next(
        row
        for row in extraction.rows
        if row.line_key == "cash_and_equivalents" and row.period == "current"
    )
    total_assets = next(
        row
        for row in extraction.rows
        if row.line_key == "total_assets" and row.period == "current"
    )
    assert cash.page == 1
    assert total_assets.page == 2

    # The row split by the page break must not be guessed or emitted.
    labels = {row.label_raw for row in extraction.rows}
    assert "一年内到期的非流动资产" not in labels
    reasons = {issue.reason for issue in extraction.issues}
    assert "cross_page_break" in reasons


def test_missing_prior_column_is_marked_not_guessed(
    fixture_paths: dict[str, Path],
) -> None:
    extraction = extract_document(fixture_paths["missing_prior"])

    income_rows = [row for row in extraction.rows if row.statement == "income"]
    assert len(income_rows) == 10
    assert {row.period for row in income_rows} == {"current"}
    for row in income_rows:
        assert row.align == "unresolved"
        assert row.reason == "missing_prior_column"
        assert row.page == 2


def test_no_text_layer_is_reported_without_rows(fixture_paths: dict[str, Path]) -> None:
    extraction = extract_document(fixture_paths["scanned_no_text"])

    assert extraction.rows == ()
    assert all(summary.row_count == 0 for summary in extraction.statements)
    assert "no_text_layer" in {issue.reason for issue in extraction.issues}


def test_cli_json_emits_statement_rows_with_pages(
    fixture_paths: dict[str, Path],
) -> None:
    result = CliRunner().invoke(
        app, ["extract", str(fixture_paths["annual_report"]), "--json"]
    )

    assert result.exit_code == 0
    rows = json.loads(result.stdout)
    assert isinstance(rows, list)
    assert len(rows) == 68
    assert all(row["page"] >= 1 for row in rows)
    assert all(row["table_ordinal"] >= 1 for row in rows)
    assert all(row["scope"] == "consolidated" for row in rows)


def test_cli_help_lists_the_extract_command() -> None:
    result = CliRunner().invoke(app, ["--help"])

    assert result.exit_code == 0
    assert "extract" in result.stdout
