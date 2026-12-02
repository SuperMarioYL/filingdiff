[English](./README.en.md) | **简体中文**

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

**把一份 A 股年报 PDF 变成可核对的三表差异简报：每个变化行都给出本期、上期、差额与百分比，并带 `report.pdf#page=N` 回链，点开就是原文那一页。**

只呈现数字与页码，不给评级、目标价、仓位或买卖建议；不调用模型，不猜测对不齐的行。

## <img src="https://api.iconify.design/tabler:target-arrow.svg?color=%231f6feb&height=20" height="20" alt=""> 为什么做这个

读年报时真正花时间的是核对：哪张表、哪一行、相对上期变了多少，这句话是公司披露的事实还是叙述。多数产品把事实和观点混在一起，回答“所以呢”，却很少让一个数字点回原文页码。

FilingDiff 只做 Agentic Finance Research 流程里常被跳过的那一步——在下判断之前，先把事实对齐。它是单份报告内的本期/上期逐行差异工具：定位合并资产负债表、合并利润表、合并现金流量表，按规范行键或完全一致的行名对齐，输出 `LineDelta`。对不齐的行不会模糊匹配，而是进入 `unresolved` 并写明原因（缺上期列、跨页断行、口径不符、表头单位缺失）。

它也不是“中文版 TradingAgents”：没有多智能体研究流水线，没有观点生成，没有模型调用。差异来自交付粒度（行 + 页码）和编辑立场（只给事实），不是新算法。

## <img src="https://api.iconify.design/tabler:rocket.svg?color=%231f6feb&height=20" height="20" alt=""> 快速开始

需要 Python 3.12 与 [uv](https://docs.astral.sh/uv/)。

```bash
git clone https://github.com/SuperMarioYL/filingdiff.git
cd filingdiff
uv sync
uv run filingdiff brief eval/fixtures/annual-report.pdf
```

命令会打印终端简报，并在当前目录写出 `brief.md`。仓库自带合成 fixture，第一次运行不需要自己准备 PDF。

```text
合并资产负债表  p.1  12 行，变化 10，未变 1，unresolved 1
  货币资金  10,512,000,000 → 12,034,000,000  -1,522,000,000 (-12.65%)  p.1 annual-report.pdf#page=1
  ...
unresolved（未猜测）:
  [unknown_line_key] 合并资产负债表 · 其他权益工具投资  p.1  本期 600,000,000 / 上期 550,000,000
```

`brief.md` 里同一行是：

```markdown
| 货币资金 | 105.12 亿 | 120.34 亿 | -15.22 亿 | -12.65% | [p.1](eval/fixtures/annual-report.pdf#page=1) |
```

PyPI 包尚未发布；当前从仓库安装。发布后会补 `uvx filingdiff`。

## <img src="https://api.iconify.design/tabler:terminal-2.svg?color=%231f6feb&height=20" height="20" alt=""> 演示

<p align="center">
  <img src="./assets/demo.gif" alt="终端运行 filingdiff brief，逐行显示三表变化与 pdf#page 页码，随后打开 brief.md 展示 #page 链接，最后运行 filingdiff eval 输出 0.00% 行错误率" width="100%">
</p>

GIF 由 `assets/demo.tape`（vhs）录制仓库内的合成 fixture，不是真实公告。可重新生成：

```bash
vhs assets/demo.tape   # writes assets/demo.gif
```

完整可复现记录见 [docs/demo-results.json](./docs/demo-results.json)。

## <img src="https://api.iconify.design/tabler:sitemap.svg?color=%231f6feb&height=20" height="20" alt=""> 工作方式

```text
cli.py        brief | extract | diff | eval
  pdf.py      pdfplumber 抽页文本、表格与物理页码（唯一接触 PDF 的模块）
  locate.py   按标题与表头签名定位三表，区分合并/母公司
  schema.py   行键规范表、表头单位/期间解析、statement 枚举（唯一口径所有者）
  diff.py     本期/上期对齐 → LineDelta + unresolved 原因
  render.py   终端与 markdown，生成 file#page=N 引用
  evaluate.py manifest 与 fixture 评测：行错误率、unresolved 比例、单份耗时
```

对齐只有两级：先按约 40 个通用工商企业三表行名的规范键，再退到归一化后完全相等的行名。其余一律 `unresolved`。表头 `单位：` 缺失时整张表拒收；扫描件没有文本层时整份标记 `no_text_layer`，不做 OCR。

## <img src="https://api.iconify.design/tabler:adjustments.svg?color=%231f6feb&height=20" height="20" alt=""> 命令

```bash
# 定位合并三表，打印每行及其物理页码；--json 输出 StatementRow[]
uv run filingdiff extract annual-report.pdf --json

# 本期/上期对齐，输出 LineDelta[]；-o 写 diff.json
uv run filingdiff diff annual-report.pdf -o diff.json

# 终端简报 + markdown；--md 指定输出路径，--no-md 只打印终端
uv run filingdiff brief annual-report.pdf --md brief.md

# 在 fixture 与 eval/filings/manifest.yaml 上评估；--pdf-dir 指向真实 PDF
uv run filingdiff eval
uv run filingdiff eval --json -o eval-report.json
```

`LineDelta` 是普通 JSON，可用 `jq` 直接读：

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

## <img src="https://api.iconify.design/tabler:checklist.svg?color=%231f6feb&height=20" height="20" alt=""> 评测

`uv run filingdiff eval` 在仓库自带的四份合成 fixture 上跑完整链路。本机实测（2026-12-03）：

| fixture | 提取行 | 对齐行 | 变化 | unresolved | 行错误 | 耗时 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| annual-report.pdf | 68 | 34 | 32 | 1 | 0.00% | 0.06s |
| cross-page.pdf | 64 | 34 | 31 | 2 | 0.00% | 0.04s |
| missing-prior.pdf | 58 | 34 | 22 | 11 | 0.00% | 0.03s |
| scanned-no-text.pdf | 0 | 4 | 0 | 4 | n/a | 0.00s |

四份 fixture 合计 **0 行错误 / 101 预期行（0.00%）**，单份中位耗时约 0.03 秒。这些是合成数据，不是真实公告的准确率承诺；计划里的 20 份真实公告门禁尚未跑完，`eval/filings/manifest.yaml` 当前为空，`eval` 会明确列出缺件而不是伪造通过。真实 PDF 的行错误率与 unresolved 比例应按同样方式公开。

## <img src="https://api.iconify.design/tabler:alert-triangle.svg?color=%231f6feb&height=20" height="20" alt=""> 范围与限制

- 只做单份报告内的合并三表本期/上期列，不做年报 vs 季报或两个年度文件对比。
- 只覆盖通用工商企业三表；附注、明细表、分部报告和银行/保险/券商专用口径不在范围内。
- 扫描件、图片型 PDF 不 OCR：识别不到文本层即整份 `unresolved`。
- 表头单位缺失、跨页断行、缺上期列、行名无法映射时，显式标 `unresolved`，不猜。
- 不提供评级、目标价、仓位、买卖建议；这是永久边界，不是待办。
- 不抓取巨潮/交易所，不批量下载，不做 Web UI、账号或 hosted 服务（v0.1 仅 CLI）。

## <img src="https://api.iconify.design/tabler:receipt-yuan.svg?color=%231f6feb&height=20" height="20" alt=""> 付费

CLI 以 MIT 发布。当前先卖的不是散户订阅，而是给财经自媒体/投教账号的批量代跑——他们需要可引用的、带页码的事实，单账号一年处理几十到上百份公告。

- **试点 ¥5,000**：10 份公告 + 1 个月优先响应，交付带 `#page` 的差异简报。
- **年框 ¥12,000/年**：200 份公告，concierge 交付，引用卡片图（v0.2）。
- **散户 hosted ¥199/年**（自选股晚间简报）是 v0.2 计划，v0.1 不提供计费与托管。

v0.1 只做对公转账与手工开票；PDF 由客户提供，不转售数据，不抓巨潮。合作与试点：在 issue 里说明用途和份数即可。

## <img src="https://api.iconify.design/tabler:map-2.svg?color=%231f6feb&height=20" height="20" alt=""> 路线图

- **v0.1（当前）**：三表定位与带页码抽取、本期/上期对齐、终端与 markdown 简报、fixture 评测。
- **v0.2（计划）**：引用卡片导出（带页码锚点）、hosted 自选股简报、可选的模型辅助抽取——只补抽取，不写观点。
- **永久不做**：买卖建议、评级、目标价、仓位与打分；叙事归因与 LLM 解读。

## <img src="https://api.iconify.design/tabler:license.svg?color=%231f6feb&height=20" height="20" alt=""> 许可

MIT。见 [LICENSE](./LICENSE)。

<p align="center"><sub><a href="./LICENSE">MIT</a> © 2026 SuperMarioYL</sub></p>
