# Changelog

All notable changes to this project are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-03

Initial CLI release: one A-share annual report PDF in, a fact-only,
page-cited three-statement brief out. Zero model calls.

### m1 — locate and extract

- Locate the consolidated balance sheet, income statement, and cash flow
  statement by title and header signature; skip parent-company tables.
- Emit `StatementRow` records with physical page and table ordinal; convert
  `万元`-style units to yuan and reject a table whose unit header is missing.
- Mark scanned PDFs as `no_text_layer` instead of OCRing them.

### m2 — align and diff

- Align current and prior periods by canonical line key, then by exact
  normalised label; never fuzzy-merge.
- Emit `LineDelta` with `changed` / `unchanged` / `unresolved` states; every
  unresolved row carries a reason.
- Keep cross-page split rows and orphaned numbers visible as unresolved.

### m3 — brief and eval

- Add `filingdiff brief`: terminal brief plus a markdown brief where every
  changed line carries a `file#page=N` link back to the source page.
- Add `filingdiff eval`: fixture and manifest evaluation reporting row error
  rate, unresolved ratio, and per-filing wall-clock time.
- Ship synthetic fixtures and gold rows covering a normal report, a cross-page
  break, a missing prior column, and a scanned file.
