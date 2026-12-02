# FilingDiff

Turn an A-share annual report PDF into a verifiable three-statement fact brief: every number carries its statement, line label, and page.

> This repository is at milestone m2: `filingdiff extract` (locate the consolidated statements and extract table rows with page numbers) and `filingdiff diff` (align current/prior columns into LineDelta records with explicit unresolved reasons) are implemented.

## Quickstart

```bash
uv sync
uv run filingdiff extract eval/fixtures/annual-report.pdf
uv run filingdiff diff eval/fixtures/annual-report.pdf
```

## Status

- `extract`: available (consolidated balance sheet / income statement / cash flow statement, row-level page citations)
- `diff`: available (aligns current/prior columns into `changed` / `unchanged` / `unresolved`; unresolved entries always carry a reason)
- `brief` / `eval`: not implemented yet

## License

MIT
