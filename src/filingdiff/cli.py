"""Command line interface.

``extract`` and ``diff`` expose the m1/m2 pipeline; ``brief`` renders the
page-cited markdown/terminal brief and ``eval`` reports the fixture and
manifest accuracy metrics (m3).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from . import __version__
from .diff import build_deltas
from .evaluate import (
    FilingReport,
    build_eval_payload,
    evaluate_fixtures,
    evaluate_manifest,
    load_manifest,
    render_eval_report,
)
from .locate import Extraction, extract_document
from .render import (
    render_brief_markdown,
    render_brief_terminal,
    render_delta_report,
)

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help=(
        "Fact-only cross-period brief for the consolidated three financial "
        "statements in an A-share filing PDF."
    ),
)


def _show_version(value: bool) -> None:
    if value:
        typer.echo(f"filingdiff {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_show_version,
            is_eager=True,
            help="Show the version and exit.",
        ),
    ] = False,
) -> None:
    """Locate, extract, and diff the three statements, then write a cited brief."""


def _page_range(pages: tuple[int, ...]) -> str:
    if not pages:
        return "未定位"
    if len(pages) == 1:
        return f"p.{pages[0]}"
    return f"p.{pages[0]}-{pages[-1]}"


def _print_report(extraction: Extraction) -> None:
    for summary in extraction.statements:
        typer.echo(f"{summary.title}  {_page_range(summary.pages)}  {summary.row_count} 行")
        for row in extraction.rows:
            if row.statement != summary.statement:
                continue
            period = "本期" if row.period == "current" else "上期"
            typer.echo(
                f"  {row.label_raw}  {period}  {row.value_yuan:,} 元"
                f"  p.{row.page} #{row.table_ordinal}  {row.align}"
            )
        typer.echo("")

    unresolved: dict[str, list[str]] = {}
    seen: set[tuple[str, str, int, str | None]] = set()
    for row in extraction.rows:
        if row.align != "unresolved":
            continue
        key = (row.statement, row.label_raw, row.page, row.reason)
        if key in seen:
            continue
        seen.add(key)
        unresolved.setdefault(row.reason or "unresolved", []).append(
            f"{row.label_raw} (p.{row.page})"
        )
    if unresolved:
        typer.echo("unresolved（未猜测）:")
        for reason in sorted(unresolved):
            labels = unresolved[reason]
            typer.echo(f"  {reason} ({len(labels)} 行): {'; '.join(labels)}")

    if extraction.issues:
        typer.echo("其他 unresolved:")
        for issue in extraction.issues:
            label = f" {issue.label_raw}" if issue.label_raw else ""
            page = f"p.{issue.page}" if issue.page is not None else "全文"
            detail = f" — {issue.detail}" if issue.detail else ""
            typer.echo(f"  {issue.reason}{label} ({page}){detail}")


@app.command()
def extract(
    path: Annotated[
        Path,
        typer.Argument(
            exists=True,
            dir_okay=False,
            readable=True,
            help="Annual report PDF with a text layer.",
        ),
    ],
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Print the StatementRow array as JSON."),
    ] = False,
    output: Annotated[
        Path | None,
        typer.Option("-o", "--output", help="Write the StatementRow array as JSON."),
    ] = None,
) -> None:
    """Locate the consolidated three statements and print rows with page numbers."""
    extraction = extract_document(path)

    if json_output or output is not None:
        payload = json.dumps(
            [row.to_dict() for row in extraction.rows],
            ensure_ascii=False,
            indent=2,
        )
        if output is not None:
            output.write_text(payload + "\n", encoding="utf-8")
        else:
            typer.echo(payload)
        return

    _print_report(extraction)


@app.command()
def diff(
    path: Annotated[
        Path,
        typer.Argument(
            exists=True,
            dir_okay=False,
            readable=True,
            help="Annual report PDF with a text layer.",
        ),
    ],
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Print the LineDelta array as JSON."),
    ] = False,
    output: Annotated[
        Path | None,
        typer.Option("-o", "--output", help="Write the LineDelta array as JSON."),
    ] = None,
) -> None:
    """Align current and prior periods and print LineDelta records."""
    extraction = extract_document(path)
    deltas = build_deltas(extraction.rows, extraction.issues)

    if json_output or output is not None:
        payload = json.dumps(
            [delta.to_dict() for delta in deltas],
            ensure_ascii=False,
            indent=2,
        )
        if output is not None:
            output.write_text(payload + "\n", encoding="utf-8")
        else:
            typer.echo(payload)
        return

    typer.echo(render_delta_report(deltas))


@app.command()
def brief(
    path: Annotated[
        Path,
        typer.Argument(
            exists=True,
            dir_okay=False,
            readable=True,
            help="Annual report PDF with a text layer.",
        ),
    ],
    markdown: Annotated[
        Path,
        typer.Option(
            "--md",
            help="Where to write the markdown brief (default: ./brief.md).",
        ),
    ] = Path("brief.md"),
    no_markdown: Annotated[
        bool,
        typer.Option("--no-md", help="Print the terminal brief only."),
    ] = False,
) -> None:
    """Render the terminal and markdown brief with pdf#page citations."""
    extraction = extract_document(path)
    deltas = build_deltas(extraction.rows, extraction.issues)

    typer.echo(render_brief_terminal(deltas, path))

    if no_markdown:
        return

    if markdown.parent != Path("."):
        markdown.parent.mkdir(parents=True, exist_ok=True)
    markdown.write_text(
        render_brief_markdown(deltas, path, link_base=markdown.parent),
        encoding="utf-8",
    )
    typer.echo("")
    typer.echo(f"markdown 简报已写入 {markdown}")


@app.command("eval")
def eval_command(
    manifest: Annotated[
        Path,
        typer.Option("--manifest", help="Filing manifest path."),
    ] = Path("eval/filings/manifest.yaml"),
    pdf_dir: Annotated[
        Path | None,
        typer.Option("--pdf-dir", help="Directory holding the real filing PDFs."),
    ] = None,
    fixtures_dir: Annotated[
        Path,
        typer.Option("--fixtures-dir", help="Directory holding the synthetic fixtures."),
    ] = Path("eval/fixtures"),
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Print the raw evaluation payload as JSON."),
    ] = False,
    output: Annotated[
        Path | None,
        typer.Option("-o", "--output", help="Write the raw evaluation payload as JSON."),
    ] = None,
) -> None:
    """Report row error rate, unresolved ratio, and per-filing timing."""
    fixture_reports = evaluate_fixtures(fixtures_dir)

    manifest_reports: list[FilingReport] = []
    missing: list[str] = []
    manifest_count = 0
    if manifest.is_file():
        entries, _ = load_manifest(manifest)
        manifest_count = len(entries)
        manifest_reports, missing = evaluate_manifest(manifest, pdf_dir)
    else:
        missing = [f"manifest not found: {manifest}"]

    if json_output or output is not None:
        payload = json.dumps(
            build_eval_payload(
                fixture_reports,
                manifest_reports,
                missing,
                manifest,
                fixtures_dir,
                manifest_count,
            ),
            ensure_ascii=False,
            indent=2,
        )
        if output is not None:
            output.write_text(payload + "\n", encoding="utf-8")
        else:
            typer.echo(payload)
        return

    typer.echo(
        render_eval_report(
            fixture_reports,
            manifest_reports,
            missing,
            manifest,
            manifest_count,
            fixtures_dir,
        )
    )


if __name__ == "__main__":
    app()
