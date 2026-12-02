from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from filingdiff.cli import app
from filingdiff.diff import build_deltas
from filingdiff.evaluate import (
    GoldRow,
    build_eval_payload,
    evaluate_filing,
    evaluate_fixtures,
    evaluate_manifest,
    load_manifest,
    score_deltas,
)
from filingdiff.locate import extract_document

ROOT = Path(__file__).resolve().parents[1]
GOLD_DIR = ROOT / "eval" / "fixtures" / "gold"


def test_fixture_eval_scores_every_fixture_without_row_errors(
    fixture_paths: dict[str, Path],
) -> None:
    fixtures_dir = fixture_paths["annual_report"].parent
    reports = evaluate_fixtures(fixtures_dir, GOLD_DIR)
    by_name = {report.name: report for report in reports}

    assert set(by_name) == {
        "annual-report.pdf",
        "cross-page.pdf",
        "missing-prior.pdf",
        "scanned-no-text.pdf",
    }
    assert sum(report.expected for report in reports) == 101
    assert all(report.errors == 0 for report in reports)
    assert by_name["annual-report.pdf"].error_rate == 0.0
    assert by_name["annual-report.pdf"].changed == 32
    assert by_name["annual-report.pdf"].unresolved == 1
    assert by_name["missing-prior.pdf"].unresolved == 11
    assert by_name["scanned-no-text.pdf"].expected == 0
    assert by_name["scanned-no-text.pdf"].error_rate is None
    assert all(report.duration_sec >= 0 for report in reports)


def test_score_deltas_counts_missing_and_invented_lines(
    fixture_paths: dict[str, Path],
) -> None:
    document = extract_document(fixture_paths["annual_report"])
    deltas = build_deltas(document.rows, document.issues)
    expected = [
        GoldRow(delta.cite.statement, delta.label, delta.current, delta.prior, delta.state)
        for delta in deltas
        if delta.cite is not None
        and delta.label
        and not delta.label.startswith("（无行名")
    ]

    assert score_deltas(deltas, expected) == 0
    assert score_deltas(deltas, expected[1:]) == 1
    assert (
        score_deltas(
            deltas,
            [GoldRow("balance_sheet", "不存在的行", 1, 2, "changed"), *expected],
        )
        == 1
    )


def test_manifest_without_pdfs_reports_missing_instead_of_passing(
    tmp_path: Path,
) -> None:
    manifest = tmp_path / "manifest.yaml"
    manifest.write_text(
        "\n".join(
            [
                "version: 1",
                "pdf_dir: pdf",
                "required_fields:",
                "  - ticker",
                "  - report_period",
                "  - pdf_sha256",
                "  - gold",
                "filings:",
                "  - ticker: '600519'",
                "    report_period: '2025-12-31'",
                "    pdf_sha256: abc123",
                "    gold: gold/600519.json",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    entries, pdf_dir = load_manifest(manifest)
    assert len(entries) == 1
    assert entries[0].ticker == "600519"
    assert pdf_dir == Path("pdf")

    reports, missing = evaluate_manifest(manifest)
    assert reports == []
    assert len(missing) == 1
    assert "600519" in missing[0]


def test_eval_cli_reports_fixture_accuracy_and_missing_manifest_filings(
    fixture_paths: dict[str, Path],
) -> None:
    result = CliRunner().invoke(
        app, ["eval", "--fixtures-dir", str(fixture_paths["annual_report"].parent)]
    )

    # The temp fixture directory has no gold files, so rows are not scored;
    # the CLI still has to run, name the fixtures, and not invent a pass rate.
    assert result.exit_code == 0
    assert "annual-report.pdf" in result.stdout
    assert "gold file missing" in result.stdout
    assert "manifest 未登记真实公告" in result.stdout


def test_eval_cli_scores_the_shipped_fixtures(tmp_path: Path) -> None:
    output = tmp_path / "eval.json"

    result = CliRunner().invoke(app, ["eval", "--json", "-o", str(output)])

    assert result.exit_code == 0
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["fixtures"]
    assert payload["fixture_totals"]["errors"] == 0
    assert payload["fixture_totals"]["expected"] == 101
    assert payload["fixture_totals"]["row_error_rate"] == 0.0
    assert payload["manifest_filings"] == 0
    assert payload["missing"] == []


def test_eval_filing_without_gold_is_not_scored(
    fixture_paths: dict[str, Path], tmp_path: Path
) -> None:
    report = evaluate_filing(
        fixture_paths["annual_report"], tmp_path / "missing-gold.json"
    )

    assert report.expected == 0
    assert report.error_rate is None
    assert any("gold file missing" in note for note in report.notes)


def test_eval_payload_is_json_serialisable(fixture_paths: dict[str, Path]) -> None:
    reports = evaluate_fixtures(fixture_paths["annual_report"].parent, GOLD_DIR)
    payload = build_eval_payload(
        reports, [], [], Path("manifest.yaml"), Path("eval/fixtures"), 0
    )

    assert payload["fixture_totals"]["errors"] == 0
    assert isinstance(payload["fixtures"], list)
