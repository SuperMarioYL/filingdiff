# FilingDiff

Turn an A-share annual report PDF into a verifiable three-statement fact brief: every number carries its statement, line label, and page.

> This repository is at milestone m1: only `filingdiff extract` (locate the consolidated statements and extract table rows with page numbers) is implemented.

## Quickstart

```bash
uv sync
uv run filingdiff extract eval/fixtures/annual-report.pdf
```

## Status

- `extract`: available (consolidated balance sheet / income statement / cash flow statement, row-level page citations)
- `diff` / `brief` / `eval`: not implemented yet

## License

MIT
