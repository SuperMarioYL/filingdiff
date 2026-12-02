"""Manifest-driven evaluation (m3_render_eval).

The evaluator runs the extract → align → compare pipeline over the shipped
synthetic fixtures and, when present, over the real filings listed in
``eval/filings/manifest.yaml``. It reports a line error rate, the unresolved
ratio, and wall-clock time per filing. A fixture or real filing whose PDF or
gold file is missing is reported as missing, never silently skipped.
"""

from __future__ import annotations

import json
import statistics
import time
from dataclasses import dataclass
from pathlib import Path

from .diff import LineDelta, build_deltas
from .locate import extract_document

MANIFEST_FIELDS = ("ticker", "report_period", "pdf_sha256", "gold")


@dataclass(frozen=True, slots=True)
class GoldRow:
    """One expected aligned line, written by hand or from the fixture source."""

    statement: str
    label: str
    current: int | None
    prior: int | None
    state: str


@dataclass(frozen=True, slots=True)
class FilingReport:
    name: str
    path: str
    rows: int
    deltas: int
    changed: int
    unchanged: int
    unresolved: int
    expected: int
    errors: int
    error_rate: float | None
    duration_sec: float
    notes: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "path": self.path,
            "rows": self.rows,
            "deltas": self.deltas,
            "changed": self.changed,
            "unchanged": self.unchanged,
            "unresolved": self.unresolved,
            "expected": self.expected,
            "errors": self.errors,
            "error_rate": self.error_rate,
            "duration_sec": round(self.duration_sec, 4),
            "notes": list(self.notes),
        }


@dataclass(frozen=True, slots=True)
class ManifestEntry:
    ticker: str
    report_period: str
    pdf_sha256: str
    gold: str
    pdf: str | None = None


def load_manifest(path: Path) -> tuple[list[ManifestEntry], Path | None]:
    """Parse the small YAML subset used by ``eval/filings/manifest.yaml``.

    The project deliberately has no YAML dependency. The manifest is a flat
    mapping plus a ``filings`` list of flat mappings; anything else is a
    parse error so a malformed manifest cannot silently drop filings.
    """
    version: object = None
    pdf_dir: Path | None = None
    entries: list[ManifestEntry] = []
    current: dict[str, object] | None = None
    section: str | None = None

    for line_number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip())
        if indent == 0:
            section = None
            key, sep, value = stripped.partition(":")
            if not sep:
                raise ValueError(f"{path}:{line_number}: expected 'key: value'")
            key = key.strip()
            if key in ("filings", "required_fields"):
                section = key
                continue
            if key == "version":
                version = _scalar(value)
            elif key == "pdf_dir":
                pdf_dir = Path(str(_scalar(value)))
            continue

        if section == "required_fields":
            continue
        if section != "filings":
            raise ValueError(f"{path}:{line_number}: unexpected indented line")

        if stripped.startswith("- "):
            if current is not None:
                entries.append(_entry(current, path, line_number))
            current = {}
            item = stripped[2:].strip()
            if not item:
                continue
            key, sep, value = item.partition(":")
            if not sep:
                raise ValueError(f"{path}:{line_number}: expected 'key: value'")
            current[key.strip()] = _scalar(value)
        else:
            if current is None:
                raise ValueError(f"{path}:{line_number}: filing field before '-' item")
            key, sep, value = stripped.partition(":")
            if not sep:
                raise ValueError(f"{path}:{line_number}: expected 'key: value'")
            current[key.strip()] = _scalar(value)

    if current is not None:
        entries.append(_entry(current, path, line_number))

    if version is None:
        raise ValueError(f"{path}: missing 'version'")
    return entries, pdf_dir


def _scalar(value: str) -> object:
    text = value.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        return text[1:-1]
    if text in ("", "null", "~"):
        return None
    if text.lstrip("-").isdigit():
        return int(text)
    return text


def _entry(raw: dict[str, object], path: Path, line_number: int) -> ManifestEntry:
    missing = [field for field in MANIFEST_FIELDS if not raw.get(field)]
    if missing:
        raise ValueError(
            f"{path}:{line_number}: filing is missing {', '.join(missing)}"
        )
    pdf = raw.get("pdf")
    return ManifestEntry(
        ticker=str(raw["ticker"]),
        report_period=str(raw["report_period"]),
        pdf_sha256=str(raw["pdf_sha256"]),
        gold=str(raw["gold"]),
        pdf=str(pdf) if pdf is not None else None,
    )


def load_gold(path: Path) -> list[GoldRow]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("rows"), list):
        raise ValueError(f"{path}: gold file must be an object with a 'rows' list")
    rows: list[GoldRow] = []
    for index, row in enumerate(payload["rows"]):
        if not isinstance(row, dict):
            raise ValueError(f"{path}: rows[{index}] must be an object")
        rows.append(
            GoldRow(
                statement=str(row["statement"]),
                label=str(row["label"]),
                current=_optional_int(row.get("current")),
                prior=_optional_int(row.get("prior")),
                state=str(row.get("state", "changed")),
            )
        )
    return rows


def _optional_int(value: object) -> int | None:
    return None if value is None else int(value)


def score_deltas(deltas: list[LineDelta], gold: list[GoldRow]) -> int:
    """Count wrong or invented lines against the gold rows.

    Label-less entries (an orphaned number after a page break, a scanned
    filing) are reported as unresolved issues but have no line to compare, so
    they do not count as invented statement lines. A labelled split row keeps
    its gold entry even though it has no table ordinal.
    """
    output: dict[tuple[str, str], LineDelta] = {}
    for delta in deltas:
        if delta.cite is None or not delta.label or delta.label.startswith("（无行名"):
            continue
        key = (delta.cite.statement, delta.label)
        # A real table row owns the key; an issue-level entry never shadows it.
        if key in output and delta.cite.table_ordinal is None:
            continue
        output[key] = delta

    errors = 0
    expected_keys: set[tuple[str, str]] = set()
    for row in gold:
        key = (row.statement, row.label)
        expected_keys.add(key)
        actual = output.get(key)
        if actual is None:
            errors += 1
            continue
        if (
            actual.current != row.current
            or actual.prior != row.prior
            or actual.state != row.state
        ):
            errors += 1
    errors += sum(1 for key in output if key not in expected_keys)
    return errors


def evaluate_filing(pdf_path: Path, gold_path: Path | None) -> FilingReport:
    start = time.perf_counter()
    extraction = extract_document(pdf_path)
    deltas = build_deltas(extraction.rows, extraction.issues)
    duration = time.perf_counter() - start

    notes: list[str] = []
    gold: list[GoldRow] = []
    if gold_path is None or not gold_path.is_file():
        notes.append("gold file missing; row error rate not scored")
    else:
        gold = load_gold(gold_path)

    errors = score_deltas(deltas, gold) if gold else 0
    error_rate = (errors / len(gold) * 100.0) if gold else None
    return FilingReport(
        name=pdf_path.name,
        path=str(pdf_path),
        rows=len(extraction.rows),
        deltas=len(deltas),
        changed=sum(1 for delta in deltas if delta.state == "changed"),
        unchanged=sum(1 for delta in deltas if delta.state == "unchanged"),
        unresolved=sum(1 for delta in deltas if delta.state == "unresolved"),
        expected=len(gold),
        errors=errors,
        error_rate=error_rate,
        duration_sec=duration,
        notes=tuple(notes),
    )


def evaluate_fixtures(fixtures_dir: Path, gold_dir: Path | None = None) -> list[FilingReport]:
    """Score every fixture that has a gold file, plus PDFs without gold."""
    gold_root = gold_dir if gold_dir is not None else fixtures_dir / "gold"
    reports: list[FilingReport] = []
    pdfs = sorted(fixtures_dir.glob("*.pdf"))
    if not pdfs:
        return reports
    for pdf in pdfs:
        gold_path = gold_root / f"{pdf.stem}.json"
        reports.append(evaluate_filing(pdf, gold_path))
    return reports


def evaluate_manifest(
    manifest_path: Path,
    pdf_dir: Path | None = None,
) -> tuple[list[FilingReport], list[str]]:
    """Score real filings whose PDFs are present; name the ones that are not."""
    entries, manifest_pdf_dir = load_manifest(manifest_path)
    root = pdf_dir if pdf_dir is not None else manifest_pdf_dir
    if root is None:
        root = manifest_path.parent / "pdf"

    reports: list[FilingReport] = []
    missing: list[str] = []
    for entry in entries:
        filename = entry.pdf if entry.pdf is not None else f"{entry.ticker}-{entry.report_period}.pdf"
        pdf_path = root / filename
        if not pdf_path.is_file():
            missing.append(f"{entry.ticker} {entry.report_period}: {pdf_path}")
            continue
        gold_path = Path(entry.gold)
        if not gold_path.is_absolute():
            gold_path = manifest_path.parent / gold_path
        reports.append(evaluate_filing(pdf_path, gold_path))
    return reports, missing


def _aggregate(reports: list[FilingReport]) -> tuple[int, int, float | None, float | None]:
    expected = sum(report.expected for report in reports)
    errors = sum(report.errors for report in reports)
    rate = (errors / expected * 100.0) if expected else None
    durations = [report.duration_sec for report in reports]
    median = statistics.median(durations) if durations else None
    return errors, expected, rate, median


def render_eval_report(
    fixture_reports: list[FilingReport],
    manifest_reports: list[FilingReport],
    missing: list[str],
    manifest_path: Path,
    manifest_count: int,
    fixtures_dir: Path,
) -> str:
    lines: list[str] = [f"FilingDiff eval — fixtures ({fixtures_dir})", ""]
    if fixture_reports:
        lines.append(
            f"{'fixture':<26}{'行':>6}{'对齐行':>8}{'变化':>6}{'unresolved':>12}"
            f"{'行错误':>9}{'耗时':>9}"
        )
        for report in fixture_reports:
            rate = "   n/a" if report.error_rate is None else f"{report.error_rate:5.2f}%"
            lines.append(
                f"{report.name:<26}{report.rows:>6}{report.deltas:>8}{report.changed:>6}"
                f"{report.unresolved:>12}{rate:>9}{report.duration_sec:>8.2f}s"
            )
            for note in report.notes:
                lines.append(f"  note: {note}")
        errors, expected, rate, median = _aggregate(fixture_reports)
        rate_text = "n/a" if rate is None else f"{rate:.2f}%"
        lines.append("")
        lines.append(f"fixture 行错误率: {rate_text} ({errors}/{expected} 预期行)")
        if median is not None:
            lines.append(f"fixture 单份中位耗时: {median:.3f}s")
    else:
        lines.append("未找到 fixture PDF（--fixtures-dir）。")

    lines.extend(["", f"FilingDiff eval — manifest ({manifest_path})", ""])
    if manifest_count == 0:
        lines.append(
            "manifest 未登记真实公告。把下载的 PDF 放进 --pdf-dir，补上 sha256 与 "
            "gold 文件后重跑；缺件会在这里逐条列出，不伪造通过。"
        )
    elif manifest_reports:
        lines.append(
            f"{'filing':<26}{'行':>6}{'对齐行':>8}{'变化':>6}{'unresolved':>12}"
            f"{'行错误':>9}{'耗时':>9}"
        )
        for report in manifest_reports:
            rate = "   n/a" if report.error_rate is None else f"{report.error_rate:5.2f}%"
            lines.append(
                f"{report.name:<26}{report.rows:>6}{report.deltas:>8}{report.changed:>6}"
                f"{report.unresolved:>12}{rate:>9}{report.duration_sec:>8.2f}s"
            )
    if missing:
        lines.append("缺件（未计分）:")
        lines.extend(f"  {item}" for item in missing)
    return "\n".join(lines)


def build_eval_payload(
    fixture_reports: list[FilingReport],
    manifest_reports: list[FilingReport],
    missing: list[str],
    manifest_path: Path,
    fixtures_dir: Path,
    manifest_count: int,
) -> dict[str, object]:
    fixture_errors, fixture_expected, fixture_rate, fixture_median = _aggregate(
        fixture_reports
    )
    manifest_errors, manifest_expected, manifest_rate, manifest_median = _aggregate(
        manifest_reports
    )
    return {
        "version": 1,
        "fixtures_dir": str(fixtures_dir),
        "manifest": str(manifest_path),
        "manifest_filings": manifest_count,
        "fixtures": [report.to_dict() for report in fixture_reports],
        "fixture_totals": {
            "errors": fixture_errors,
            "expected": fixture_expected,
            "row_error_rate": fixture_rate,
            "median_duration_sec": fixture_median,
        },
        "manifest_results": [report.to_dict() for report in manifest_reports],
        "manifest_totals": {
            "errors": manifest_errors,
            "expected": manifest_expected,
            "row_error_rate": manifest_rate,
            "median_duration_sec": manifest_median,
        },
        "missing": missing,
    }
