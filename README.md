# FilingDiff

把一份 A 股年报 PDF 变成可核对的三表事实简报：每个数字都标出报表、行名与页码。

> 当前仓库处于 m1 阶段：只实现了 `filingdiff extract`（定位合并三表并抽取带页码的表行）。

## 快速开始

```bash
uv sync
uv run filingdiff extract eval/fixtures/annual-report.pdf
```

## 状态

- `extract`：可用（合并资产负债表 / 合并利润表 / 合并现金流量表，行级页码引用）
- `diff` / `brief` / `eval`：尚未实现

## 许可

MIT
