**English** | [简体中文](./README.md)

<h1 align="center">FilingDiff</h1>

<p align="center">
  <img src="https://readme-typing-svg.demolab.com?font=JetBrains+Mono&weight=600&size=21&pause=1400&color=1F6FEB&center=true&vCenter=true&width=820&height=42&lines=three+statements%2C+line+by+line;every+number+links+back+to+pdf%23page;facts+first%2C+no+verdict" alt="FilingDiff: three statements line by line, every number links back to pdf#page">
</p>

<p align="center">
  <a href="./LICENSE"><img src="https://img.shields.io/badge/license-MIT-1f6feb?style=flat-square" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/python-3.12-1f6feb?style=flat-square&logo=python&logoColor=white" alt="Python 3.12">
  <img src="https://img.shields.io/badge/version-0.1.0-1f6feb?style=flat-square" alt="Version 0.1.0">
  <img src="https://img.shields.io/badge/model_calls-0-1f6feb?style=flat-square" alt="Zero model calls">
  <img src="https://img.shields.io/badge/scope-fact_only-1f6feb?style=flat-square" alt="Fact-only output">
  <a href="https://github.com/SuperMarioYL/filingdiff/actions/workflows/ci.yml"><img src="https://github.com/SuperMarioYL/filingdiff/actions/workflows/ci.yml/badge.svg" alt="CI status"></a>
</p>

**Turn one A-share annual report PDF into a checkable three-statement diff: every changed line shows current, prior, delta, and percent, and links back as `report.pdf#page=N`.**

It prints numbers and page numbers only — no ratings, target prices, position sizing, or buy/sell advice, and no model calls. Rows that cannot be aligned are marked `unresolved` with a reason, never guessed.

## <img src="https://api.iconify.design/tabler:target-arrow.svg?color=%231f6feb&height=20" height="20" alt=""> Why this exists

Reading a filing is mostly cross-checking: which statement, which line, how much did it change against the prior period, and whether a sentence is a disclosed fact or the company's own framing. Most products blend fact with opinion and answer "so what", but rarely let one number jump back to its page in the source PDF.

FilingDiff is the fact-only finance research tool that covers the step agentic research workflows often skip: align the facts before forming a verdict. It works inside one report, aligns the consolidated balance sheet, income statement, and cash flow statement against the prior period, and emits `LineDelta` records. Unmatched rows are not fuzzy-merged; they go to `unresolved` with a reason (missing prior column, cross-page break, layout mismatch, missing table unit).

This is not a Chinese re-implementation of TradingAgents. There is no multi-agent research pipeline, no opinion generation, and no model call. The difference is delivery granularity (line plus page) and editorial stance (facts only), not a new algorithm.

## <img src="https://api.iconify.design/tabler:rocket.svg?color=%231f6feb&height=20" height="20" alt=""> Quickstart

You need Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/SuperMarioYL/filingdiff.git
cd filingdiff
uv sync
uv run filingdiff brief eval/fixtures/annual-report.pdf
```

The command prints the terminal brief and writes `brief.md` in the current directory. The repository ships synthetic fixtures, so the first run needs no PDF of your own.

```text
合并资产负债表  p.1  12 行，变化 10，未变 1，unresolved 1
  货币资金  10,512,000,000 → 12,034,000,000  -1,522,000,000 (-12.65%)  p.1 annual-report.pdf#page=1
  ...
unresolved（未猜测）:
  [unknown_line_key] 合并资产负债表 · 其他权益工具投资  p.1  本期 600,000,000 / 上期 550,000,000
```

The same line in `brief.md`:

```markdown
| 货币资金 | 105.12 亿 | 120.34 亿 | -15.22 亿 | -12.65% | [p.1](eval/fixtures/annual-report.pdf#page=1) |
```

The package is not on PyPI yet; install from the repository for now. `uvx filingdiff` will follow once it is published.

## <img src="https://api.iconify.design/tabler:terminal-2.svg?color=%231f6feb&height=20" height="20" alt=""> Demo

<p align="center">
  <img src="./assets/demo.gif" alt="Terminal running filingdiff brief, listing three-statement changes with pdf#page citations, then opening brief.md to show #page links, then running filingdiff eval with a 0.00% row error rate" width="100%">
</p>

The GIF is recorded by `assets/demo.tape` (vhs) against the repository's synthetic fixture, not a real filing. Regenerate it with:

```bash
vhs assets/demo.tape   # writes assets/demo.gif
```

The full reproducible record is in [docs/demo-results.json](./docs/demo-results.json).

## <img src="https://api.iconify.design/tabler:sitemap.svg?color=%231f6feb&height=20" height="20" alt=""> How it works

```text
cli.py        brief | extract | diff | eval
  pdf.py      pdfplumber page text, tables, and physical page numbers (the only PDF touchpoint)
  locate.py   find the three statements by title and header signature; skip parent-company tables
  schema.py   canonical line keys, unit/period header parsing, statement enum (single vocabulary owner)
  diff.py     align current/prior cells into LineDelta plus unresolved reasons
  render.py   terminal and markdown output with file#page=N citations
  evaluate.py manifest and fixture evaluation: row error rate, unresolved ratio, per-filing time
```

Alignment has exactly two levels: the canonical key for roughly 40 common general-industry statement lines, then an exact match on the normalised label. Everything else stays `unresolved`. A missing `单位：` header rejects the whole table; a scanned PDF without a text layer is marked `no_text_layer` and never OCRed.

## <img src="https://api.iconify.design/tabler:adjustments.svg?color=%231f6feb&height=20" height="20" alt=""> Commands

```bash
# Locate the consolidated statements and print every row with its physical page.
uv run filingdiff extract annual-report.pdf --json

# Align current and prior periods; write LineDelta[] to diff.json.
uv run filingdiff diff annual-report.pdf -o diff.json

# Terminal brief plus markdown; --md sets the path, --no-md keeps terminal only.
uv run filingdiff brief annual-report.pdf --md brief.md

# Evaluate the fixtures and eval/filings/manifest.yaml; --pdf-dir points at real PDFs.
uv run filingdiff eval
uv run filingdiff eval --json -o eval-report.json
```

`LineDelta` is plain JSON and works with `jq`:

```json
{
  "line_key": "cash_and_equivalents",
  "label": "货币资金",
  "current": 10512000000,
  "prior": 12034000000,
  "delta": -1522000000,
  "delta_pct": -12.65,
  "cite": {"statement": "balance_sheet", "page": 1, "table_ordinal": 1},
  "state": "changed",
  "reason": null
}
```

## <img src="https://api.iconify.design/tabler:checklist.svg?color=%231f6feb&height=20" height="20" alt=""> Evaluation

`uv run filingdiff eval` runs the full pipeline over the four shipped synthetic fixtures. Measured on one development machine (2026-12-03):

| fixture | rows | aligned lines | changed | unresolved | row error | time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| annual-report.pdf | 68 | 34 | 32 | 1 | 0.00% | 0.06s |
| cross-page.pdf | 64 | 34 | 31 | 2 | 0.00% | 0.04s |
| missing-prior.pdf | 58 | 34 | 22 | 11 | 0.00% | 0.03s |
| scanned-no-text.pdf | 0 | 4 | 0 | 4 | n/a | 0.00s |

Across the four fixtures: **0 wrong rows out of 101 expected lines (0.00%)**, median time about 0.03 seconds per file. These are synthetic inputs, not an accuracy promise for real filings. The plan's 20-filing real-world gate has not been run: `eval/filings/manifest.yaml` is currently empty, and `eval` names missing files instead of inventing a pass. Real-PDF row error and unresolved ratios should be published the same way.

## <img src="https://api.iconify.design/tabler:alert-triangle.svg?color=%231f6feb&height=20" height="20" alt=""> Scope and limits

- One report only: the consolidated three statements with current/prior columns. No annual-vs-quarterly or two-file comparison.
- General-industry statements only; notes, schedules, segment reporting, and bank/insurance/broker formats are out of scope.
- Scanned or image-only PDFs are not OCRed: no text layer means the whole filing is `unresolved`.
- A missing unit header, a cross-page break, a missing prior column, or an unmapped line label is reported as `unresolved`, not guessed.
- No ratings, target prices, position sizing, or buy/sell advice. This is a permanent boundary, not a backlog item.
- No crawling of exchange or disclosure sites, no batch download, and no web UI, accounts, or hosted service in v0.1.

## <img src="https://api.iconify.design/tabler:receipt-yuan.svg?color=%231f6feb&height=20" height="20" alt=""> Pricing

The CLI is MIT-licensed. The first paid offer is not a retail subscription but batch delivery for finance media and investor-education accounts, which need citable, page-anchored facts and process dozens to hundreds of filings a year.

- **Pilot ¥5,000**: 10 filings plus one month of priority response, delivered as page-cited diff briefs.
- **Annual ¥12,000/year**: 200 filings, concierge delivery, with citation-card images (v0.2).
- **Retail hosted ¥199/year** (a nightly watchlist brief) is a v0.2 plan; v0.1 has no billing or hosting.

v0.1 invoices by bank transfer with a manual receipt; customers supply their own PDFs, and no disclosure-site data is resold. To discuss a pilot, open an issue with the intended use and volume.

## <img src="https://api.iconify.design/tabler:map-2.svg?color=%231f6feb&height=20" height="20" alt=""> Roadmap

- **v0.1 (current)**: three-statement location and page-cited extraction, current/prior alignment, terminal and markdown briefs, fixture evaluation.
- **v0.2 (planned)**: citation-card export with page anchors, a hosted watchlist brief, and optional model-assisted extraction — extraction only, never opinions.
- **Never**: buy/sell advice, ratings, target prices, position sizing, scoring, or narrative attribution via an LLM.

## <img src="https://api.iconify.design/tabler:license.svg?color=%231f6feb&height=20" height="20" alt=""> License

MIT. See [LICENSE](./LICENSE).

<p align="center"><sub><a href="./LICENSE">MIT</a> © 2026 SuperMarioYL</sub></p>
