from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from filingdiff.cli import app
from filingdiff.diff import build_deltas
from filingdiff.locate import extract_document
from filingdiff.render import render_brief_markdown, render_brief_terminal


def _deltas(path: Path):
    extraction = extract_document(path)
    return build_deltas(extraction.rows, extraction.issues)


def test_markdown_brief_links_each_changed_line_to_its_page(
    fixture_paths: dict[str, Path], tmp_path: Path
) -> None:
    source = fixture_paths["annual_report"]
    markdown = render_brief_markdown(
        _deltas(source),
        source,
        link_base=tmp_path,
        generated_on="2026-12-03",
    )

    cash_line = next(line for line in markdown.splitlines() if line.startswith("| 货币资金 "))
    assert "[p.1]" in cash_line
    assert "annual-report.pdf#page=1" in cash_line
    assert "105.12 亿" in cash_line
    assert "120.34 亿" in cash_line

    # Every changed line carries a page link, not just the first one.
    changed_rows = [
        line
        for line in markdown.splitlines()
        if line.startswith("| ") and not line.startswith("| `") and "#page=" in line
    ]
    assert len(changed_rows) == 32

    assert "不构成任何投资建议" in markdown
    assert "## unresolved（未猜测）" in markdown
    assert "其他权益工具投资" in markdown
    assert "unknown_line_key" in markdown


def test_terminal_brief_names_the_source_page_fragment(
    fixture_paths: dict[str, Path]
) -> None:
    output = render_brief_terminal(
        _deltas(fixture_paths["annual_report"]),
        fixture_paths["annual_report"],
    )

    assert "FilingDiff 简报 — annual-report.pdf" in output
    assert "货币资金" in output
    assert "annual-report.pdf#page=1" in output


def test_brief_cli_writes_markdown_and_prints_the_terminal_brief(
    fixture_paths: dict[str, Path], tmp_path: Path
) -> None:
    output = tmp_path / "brief.md"

    result = CliRunner().invoke(
        app,
        ["brief", str(fixture_paths["annual_report"]), "--md", str(output)],
    )

    assert result.exit_code == 0
    assert "货币资金" in result.stdout
    assert "annual-report.pdf#page=1" in result.stdout
    markdown = output.read_text(encoding="utf-8")
    assert "annual-report.pdf#page=1" in markdown
    # Unchanged lines are summarised in the overview, not listed row by row.
    assert "| 实收资本 " not in markdown


def test_brief_cli_can_skip_the_markdown_file(
    fixture_paths: dict[str, Path], tmp_path: Path
) -> None:
    output = tmp_path / "not-written.md"

    result = CliRunner().invoke(
        app,
        [
            "brief",
            str(fixture_paths["annual_report"]),
            "--md",
            str(output),
            "--no-md",
        ],
    )

    assert result.exit_code == 0
    assert "markdown 简报已写入" not in result.stdout
    assert not output.exists()
