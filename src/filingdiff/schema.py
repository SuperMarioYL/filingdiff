"""Shared statement vocabulary, header parsing, and the row model.

This module is the single owner of the statement enum, the canonical line-key
table, unit and period-header parsing, numeric-cell parsing, and the
``StatementRow`` structure. ``locate`` consumes it; it never re-implements it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Literal

Statement = Literal["balance_sheet", "income", "cash_flow"]
Scope = Literal["consolidated", "parent"]
Period = Literal["current", "prior"]
Alignment = Literal["matched", "unresolved"]

STATEMENT_ORDER: tuple[Statement, ...] = ("balance_sheet", "income", "cash_flow")

STATEMENT_NAMES_ZH: dict[Statement, str] = {
    "balance_sheet": "资产负债表",
    "income": "利润表",
    "cash_flow": "现金流量表",
}

_WHITESPACE_RE = re.compile(r"\s+")

# (key, canonical label, aliases) per statement. Labels are matched exactly
# after whitespace and punctuation normalisation; there is no fuzzy matching.
_VOCABULARY: dict[Statement, tuple[tuple[str, str, tuple[str, ...]], ...]] = {
    "balance_sheet": (
        ("cash_and_equivalents", "货币资金", ()),
        ("notes_receivable", "应收票据", ()),
        ("accounts_receivable", "应收账款", ("应收帐款",)),
        ("prepayments", "预付款项", ("预付账款",)),
        ("other_receivables", "其他应收款", ()),
        ("inventories", "存货", ()),
        ("contract_assets", "合同资产", ()),
        ("total_current_assets", "流动资产合计", ()),
        ("fixed_assets", "固定资产", ("固定资产净额",)),
        ("construction_in_progress", "在建工程", ()),
        ("intangible_assets", "无形资产", ()),
        ("goodwill", "商誉", ()),
        ("deferred_tax_assets", "递延所得税资产", ()),
        ("total_non_current_assets", "非流动资产合计", ()),
        ("total_assets", "资产总计", ("资产合计",)),
        ("short_term_borrowings", "短期借款", ()),
        ("notes_payable", "应付票据", ()),
        ("accounts_payable", "应付账款", ("应付帐款",)),
        ("contract_liabilities", "合同负债", ()),
        ("employee_benefits_payable", "应付职工薪酬", ()),
        ("taxes_payable", "应交税费", ()),
        ("total_current_liabilities", "流动负债合计", ()),
        ("long_term_borrowings", "长期借款", ()),
        ("total_non_current_liabilities", "非流动负债合计", ()),
        ("total_liabilities", "负债合计", ()),
        ("paid_in_capital", "实收资本", ("股本",)),
        ("capital_reserve", "资本公积", ()),
        ("surplus_reserve", "盈余公积", ()),
        ("retained_earnings", "未分配利润", ()),
        (
            "equity_attributable_to_parent",
            "归属于母公司股东权益合计",
            ("归属于母公司所有者权益合计",),
        ),
        ("minority_interests", "少数股东权益", ()),
        ("total_equity", "所有者权益合计", ("股东权益合计",)),
        (
            "total_liabilities_and_equity",
            "负债和所有者权益总计",
            ("负债和股东权益总计",),
        ),
    ),
    "income": (
        ("revenue", "营业收入", ()),
        ("operating_cost", "营业成本", ()),
        ("taxes_and_surcharges", "税金及附加", ()),
        ("selling_expenses", "销售费用", ()),
        ("administrative_expenses", "管理费用", ()),
        ("research_and_development_expenses", "研发费用", ()),
        ("finance_expenses", "财务费用", ()),
        ("operating_profit", "营业利润", ()),
        ("non_operating_income", "营业外收入", ()),
        ("non_operating_expenses", "营业外支出", ()),
        ("profit_before_tax", "利润总额", ()),
        ("income_tax_expense", "所得税费用", ()),
        ("net_profit", "净利润", ()),
        (
            "net_profit_attributable_to_parent",
            "归属于母公司股东的净利润",
            ("归属于母公司所有者的净利润",),
        ),
    ),
    "cash_flow": (
        ("cash_received_from_sales", "销售商品、提供劳务收到的现金", ()),
        ("other_operating_cash_received", "收到其他与经营活动有关的现金", ()),
        ("subtotal_operating_cash_inflow", "经营活动现金流入小计", ()),
        ("cash_paid_for_goods_and_services", "购买商品、接受劳务支付的现金", ()),
        ("cash_paid_to_employees", "支付给职工以及为职工支付的现金", ()),
        ("taxes_paid", "支付的各项税费", ()),
        ("subtotal_operating_cash_outflow", "经营活动现金流出小计", ()),
        ("net_cash_from_operating", "经营活动产生的现金流量净额", ()),
        ("capex_payments", "购建固定资产、无形资产和其他长期资产支付的现金", ()),
        ("subtotal_investing_cash_outflow", "投资活动现金流出小计", ()),
        ("net_cash_from_investing", "投资活动产生的现金流量净额", ()),
        ("cash_received_from_borrowings", "取得借款收到的现金", ()),
        ("net_cash_from_financing", "筹资活动产生的现金流量净额", ()),
        ("net_increase_in_cash", "现金及现金等价物净增加额", ()),
        ("cash_at_beginning", "期初现金及现金等价物余额", ("加:期初现金及现金等价物余额",)),
        ("cash_at_end", "期末现金及现金等价物余额", ()),
    ),
}


def normalize_label(value: str | None) -> str:
    """Normalise a label or header cell for exact comparison.

    Removes all whitespace, maps full-width brackets/colons to ASCII, and trims
    a trailing colon. No substring or fuzzy matching happens later.
    """
    if value is None:
        return ""
    text = _WHITESPACE_RE.sub("", value)
    text = text.replace("（", "(").replace("）", ")").replace("：", ":")
    return text.strip(":")


_LABEL_LOOKUP: dict[Statement, dict[str, str]] = {}
for _statement, _entries in _VOCABULARY.items():
    _table: dict[str, str] = {}
    for _key, _canonical, _aliases in _entries:
        _table[normalize_label(_canonical)] = _key
        for _alias in _aliases:
            _table[normalize_label(_alias)] = _key
    _LABEL_LOOKUP[_statement] = _table


def canonical_line_key(statement: Statement, label: str | None) -> str | None:
    """Return the canonical key for a statement label, or None.

    None is deliberate: an unmapped label is reported as unresolved instead of
    being guessed.
    """
    return _LABEL_LOOKUP[statement].get(normalize_label(label))


@dataclass(frozen=True, slots=True)
class Unit:
    """A statement's table unit, e.g. ``万元`` with a 10_000 multiplier."""

    label: str
    multiplier: Decimal


_UNIT_MULTIPLIERS: dict[str, str] = {
    "元": "1",
    "千元": "1000",
    "万元": "10000",
    "百万元": "1000000",
    "亿元": "100000000",
}

# 亿元/百万元 must precede 万元/元 so the longest suffix wins.
_UNIT_RE = re.compile(r"单位\s*[:：]\s*(?:人民币)?\s*(亿元|百万元|千元|万元|元)")


def parse_unit(text: str | None) -> Unit | None:
    """Extract ``单位：...`` from page or table text; None when absent."""
    match = _UNIT_RE.search(text or "")
    if match is None:
        return None
    label = match.group(1)
    return Unit(label=label, multiplier=Decimal(_UNIT_MULTIPLIERS[label]))


_CURRENT_PERIOD_HEADERS = frozenset(
    {
        "期末余额",
        "年末余额",
        "本期金额",
        "本期发生额",
        "本年金额",
        "本年累计金额",
        "本期数",
    }
)
_PRIOR_PERIOD_HEADERS = frozenset(
    {
        "期初余额",
        "年初余额",
        "上期金额",
        "上期发生额",
        "上年金额",
        "上年同期金额",
        "上年年末余额",
        "上期数",
    }
)


def classify_period_header(cell: str | None) -> Period | None:
    """Map a header cell such as ``期末余额`` to a period, or None."""
    text = normalize_label(cell)
    if text in _CURRENT_PERIOD_HEADERS:
        return "current"
    if text in _PRIOR_PERIOD_HEADERS:
        return "prior"
    return None


def map_period_columns(header: tuple[str | None, ...] | list[str | None]) -> dict[Period, int]:
    """Map each recognised period header to its column index."""
    mapping: dict[Period, int] = {}
    for index, cell in enumerate(header):
        period = classify_period_header(cell)
        if period is not None and period not in mapping:
            mapping[period] = index
    return mapping


_DASHES = frozenset({"", "—", "–", "―", "-", "--", "－", "不适用"})
_THOUSANDS_RE = re.compile(r"[,\uFF0C]")


def parse_amount(cell: str | None) -> Decimal | None:
    """Parse a numeric cell.

    Handles thousands separators, full-width brackets as a negative sign, and
    the dash markers used for an empty cell. Anything else returns None so the
    row is reported as unresolved rather than silently coerced to zero.
    """
    if cell is None:
        return None
    text = _WHITESPACE_RE.sub("", cell)
    if text in _DASHES:
        return None

    negative = False
    if len(text) >= 2 and (text[0], text[-1]) in {("(", ")"), ("（", "）")}:
        negative = True
        text = text[1:-1]

    text = _THOUSANDS_RE.sub("", text)
    if not text or "%" in text:
        return None
    try:
        value = Decimal(text)
    except InvalidOperation:
        return None
    if not value.is_finite():
        return None
    return -value if negative else value


def to_yuan(amount: Decimal, unit: Unit) -> int:
    """Convert a table amount into whole yuan with half-up rounding."""
    return int((amount * unit.multiplier).to_integral_value(rounding=ROUND_HALF_UP))


@dataclass(frozen=True, slots=True)
class StatementRow:
    """One numeric cell of one statement line, tied to its physical page."""

    statement: Statement
    scope: Scope
    label_raw: str
    line_key: str | None
    period: Period
    value_yuan: int
    page: int
    table_ordinal: int
    align: Alignment
    reason: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "statement": self.statement,
            "scope": self.scope,
            "label_raw": self.label_raw,
            "line_key": self.line_key,
            "period": self.period,
            "value_yuan": self.value_yuan,
            "page": self.page,
            "table_ordinal": self.table_ordinal,
            "align": self.align,
            "reason": self.reason,
        }
