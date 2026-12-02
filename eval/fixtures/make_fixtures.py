"""Generate the synthetic text-layer PDFs used by the m1 tests and demo.

The fixtures are ruled tables drawn with reportlab; Chinese text uses the
built-in ``STSong-Light`` CID font, which needs no external font file and is
extracted normally by pdfplumber. reportlab is a dev dependency only.

Usage:
    python eval/fixtures/make_fixtures.py [--out-dir DIR]

Fixtures cover the cases the plan calls out: 万元 units, a statement spanning
two pages (including a row split across the break), a missing prior-period
column, and a row label that is not in the canonical vocabulary.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas

FONT = "STSong-Light"
PAGE_WIDTH, PAGE_HEIGHT = A4
MARGIN_X = 40
FONT_SIZE = 9
HEADER_FONT_SIZE = 9
ROW_HEIGHT = 19
UNIT_WAN = "单位：人民币万元"

COLUMN_WIDTHS = {
    4: (210, 50, 110, 110),
    3: (290, 60, 130),
}

HEADER_TWO_PERIODS = ["项目", "附注", "期末余额", "期初余额"]
HEADER_INCOME = ["项目", "附注", "本期金额", "上期金额"]
HEADER_CASH = ["项目", "附注", "本期金额", "上期金额"]
HEADER_CURRENT_ONLY = ["项目", "附注", "本期金额"]

BALANCE_ROWS = [
    ("货币资金", "五、1", "1,051,200.00", "1,203,400.00"),
    ("应收账款", "五、2", "203,100.00", "188,700.00"),
    ("存货", "五、3", "88,000.00", "81,500.00"),
    ("流动资产合计", "", "1,342,300.00", "1,473,600.00"),
    ("固定资产", "五、4", "620,000.00", "640,000.00"),
    ("其他权益工具投资", "五、5", "60,000.00", "55,000.00"),
    ("资产总计", "", "1,962,300.00", "2,113,600.00"),
    ("应付账款", "五、6", "150,000.00", "142,000.00"),
    ("流动负债合计", "", "500,000.00", "520,000.00"),
    ("实收资本", "五、7", "1,000,000.00", "1,000,000.00"),
    ("所有者权益合计", "", "1,462,300.00", "1,593,600.00"),
    ("负债和所有者权益总计", "", "1,962,300.00", "2,113,600.00"),
]

PARENT_BALANCE_ROWS = [
    ("货币资金", "十四、1", "800,000.00", "900,000.00"),
    ("资产总计", "", "1,500,000.00", "1,600,000.00"),
    ("负债合计", "", "300,000.00", "320,000.00"),
    ("所有者权益合计", "", "1,200,000.00", "1,280,000.00"),
]

INCOME_ROWS = [
    ("营业收入", "六、1", "2,500,000.00", "2,300,000.00"),
    ("营业成本", "六、2", "1,500,000.00", "1,380,000.00"),
    ("税金及附加", "", "20,000.00", "18,000.00"),
    ("销售费用", "", "120,000.00", "110,000.00"),
    ("管理费用", "", "180,000.00", "170,000.00"),
    ("营业利润", "", "700,000.00", "640,000.00"),
    ("利润总额", "", "690,000.00", "630,000.00"),
    ("所得税费用", "", "138,000.00", "126,000.00"),
    ("净利润", "", "552,000.00", "504,000.00"),
    ("归属于母公司股东的净利润", "", "540,000.00", "495,000.00"),
]

CASH_ROWS = [
    ("销售商品、提供劳务收到的现金", "", "2,600,000.00", "2,410,000.00"),
    ("经营活动现金流入小计", "", "2,650,000.00", "2,450,000.00"),
    ("经营活动现金流出小计", "", "2,100,000.00", "1,980,000.00"),
    ("经营活动产生的现金流量净额", "", "550,000.00", "470,000.00"),
    ("购建固定资产、无形资产和其他长期资产支付的现金", "", "180,000.00", "200,000.00"),
    ("投资活动现金流出小计", "", "180,000.00", "200,000.00"),
    ("投资活动产生的现金流量净额", "", "-180,000.00", "-200,000.00"),
    ("取得借款收到的现金", "", "100,000.00", "120,000.00"),
    ("筹资活动产生的现金流量净额", "", "50,000.00", "60,000.00"),
    ("现金及现金等价物净增加额", "", "420,000.00", "330,000.00"),
    ("期初现金及现金等价物余额", "", "1,203,400.00", "873,400.00"),
    ("期末现金及现金等价物余额", "", "1,623,400.00", "1,203,400.00"),
]

# Balance sheet split across two physical pages. The last row on page 1 lost
# its values to the page break; page 2 starts with the orphaned numbers.
CROSS_PAGE_ROWS_PART_1 = [
    ("货币资金", "五、1", "1,051,200.00", "1,203,400.00"),
    ("应收账款", "五、2", "203,100.00", "188,700.00"),
    ("存货", "五、3", "88,000.00", "81,500.00"),
    ("流动资产合计", "", "1,342,300.00", "1,473,600.00"),
    ("固定资产", "五、4", "620,000.00", "640,000.00"),
    ("一年内到期的非流动资产", "", "", ""),
]
CROSS_PAGE_ROWS_PART_2 = [
    ("", "", "12,300.00", "11,800.00"),
    ("资产总计", "", "1,962,300.00", "2,113,600.00"),
    ("应付账款", "", "150,000.00", "142,000.00"),
    ("流动负债合计", "", "500,000.00", "520,000.00"),
    ("实收资本", "", "1,000,000.00", "1,000,000.00"),
    ("所有者权益合计", "", "1,462,300.00", "1,593,600.00"),
]

INCOME_ROWS_CURRENT_ONLY = [
    ("营业收入", "六、1", "2,500,000.00"),
    ("营业成本", "六、2", "1,500,000.00"),
    ("税金及附加", "", "20,000.00"),
    ("销售费用", "", "120,000.00"),
    ("管理费用", "", "180,000.00"),
    ("营业利润", "", "700,000.00"),
    ("利润总额", "", "690,000.00"),
    ("所得税费用", "", "138,000.00"),
    ("净利润", "", "552,000.00"),
    ("归属于母公司股东的净利润", "", "540,000.00"),
]

FIXTURE_FILES = (
    "annual-report.pdf",
    "cross-page.pdf",
    "missing-prior.pdf",
    "scanned-no-text.pdf",
)


def _draw_table(
    pdf: canvas.Canvas,
    top: float,
    header: list[str],
    rows: list[tuple[str, ...]],
) -> float:
    widths = COLUMN_WIDTHS[len(header)]
    x_positions = [MARGIN_X]
    for width in widths:
        x_positions.append(x_positions[-1] + width)
    table_height = (len(rows) + 1) * ROW_HEIGHT

    pdf.setLineWidth(0.5)
    for index in range(len(rows) + 2):
        y = top - index * ROW_HEIGHT
        pdf.line(x_positions[0], y, x_positions[-1], y)
    for x in x_positions:
        pdf.line(x, top, x, top - table_height)

    for row_index, row in enumerate([header, *rows]):
        baseline = top - (row_index + 1) * ROW_HEIGHT + 6
        pdf.setFont(FONT, HEADER_FONT_SIZE if row_index == 0 else FONT_SIZE)
        for column_index, cell in enumerate(row):
            if not cell:
                continue
            x = x_positions[column_index] + 3
            if column_index >= 2:
                text_width = pdf.stringWidth(cell, FONT, FONT_SIZE)
                x = x_positions[column_index + 1] - 3 - text_width
            pdf.drawString(x, baseline, cell)

    return top - table_height


def _draw_statement_page(
    pdf: canvas.Canvas,
    title: str,
    header: list[str],
    rows: list[tuple[str, ...]],
    *,
    continuation: bool = False,
) -> None:
    if continuation:
        pdf.setFont(FONT, 11)
        pdf.drawString(MARGIN_X, PAGE_HEIGHT - 55, title)
        top = PAGE_HEIGHT - 85
    else:
        pdf.setFont(FONT, 11)
        pdf.drawString(MARGIN_X, PAGE_HEIGHT - 55, title)
        pdf.setFont(FONT, 8.5)
        pdf.drawString(MARGIN_X, PAGE_HEIGHT - 72, UNIT_WAN)
        top = PAGE_HEIGHT - 100
    _draw_table(pdf, top, header, rows)
    pdf.showPage()


def _new_canvas(path: Path) -> canvas.Canvas:
    pdfmetrics.registerFont(UnicodeCIDFont(FONT))
    return canvas.Canvas(str(path), pagesize=A4)


def _build_annual_report(path: Path) -> None:
    pdf = _new_canvas(path)
    _draw_statement_page(pdf, "合并资产负债表", HEADER_TWO_PERIODS, BALANCE_ROWS)
    _draw_statement_page(pdf, "母公司资产负债表", HEADER_TWO_PERIODS, PARENT_BALANCE_ROWS)
    _draw_statement_page(pdf, "合并利润表", HEADER_INCOME, INCOME_ROWS)
    _draw_statement_page(pdf, "合并现金流量表", HEADER_CASH, CASH_ROWS)
    pdf.save()


def _build_cross_page(path: Path) -> None:
    pdf = _new_canvas(path)
    _draw_statement_page(pdf, "合并资产负债表", HEADER_TWO_PERIODS, CROSS_PAGE_ROWS_PART_1)
    _draw_statement_page(
        pdf,
        "合并资产负债表（续）",
        HEADER_TWO_PERIODS,
        CROSS_PAGE_ROWS_PART_2,
        continuation=True,
    )
    _draw_statement_page(pdf, "合并利润表", HEADER_INCOME, INCOME_ROWS)
    _draw_statement_page(pdf, "合并现金流量表", HEADER_CASH, CASH_ROWS)
    pdf.save()


def _build_missing_prior(path: Path) -> None:
    pdf = _new_canvas(path)
    _draw_statement_page(pdf, "合并资产负债表", HEADER_TWO_PERIODS, BALANCE_ROWS)
    _draw_statement_page(
        pdf,
        "合并利润表",
        HEADER_CURRENT_ONLY,
        INCOME_ROWS_CURRENT_ONLY,
    )
    _draw_statement_page(pdf, "合并现金流量表", HEADER_CASH, CASH_ROWS)
    pdf.save()


def _build_scanned_no_text(path: Path) -> None:
    pdf = _new_canvas(path)
    # A filled block with no text layer; extraction must report it, not OCR it.
    pdf.setFillGray(0.85)
    pdf.rect(40, 80, PAGE_WIDTH - 80, PAGE_HEIGHT - 160, stroke=0, fill=1)
    pdf.showPage()
    pdf.save()


def build_all(out_dir: str | Path) -> dict[str, Path]:
    """Write every fixture into ``out_dir`` and return name -> path."""
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)

    paths = {
        "annual_report": target / "annual-report.pdf",
        "cross_page": target / "cross-page.pdf",
        "missing_prior": target / "missing-prior.pdf",
        "scanned_no_text": target / "scanned-no-text.pdf",
    }
    _build_annual_report(paths["annual_report"])
    _build_cross_page(paths["cross_page"])
    _build_missing_prior(paths["missing_prior"])
    _build_scanned_no_text(paths["scanned_no_text"])
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path(__file__).resolve().parent,
        help="Directory for the generated PDFs (default: this directory).",
    )
    args = parser.parse_args()
    for name, path in build_all(args.out_dir).items():
        print(f"{name}: {path}")


if __name__ == "__main__":
    main()
