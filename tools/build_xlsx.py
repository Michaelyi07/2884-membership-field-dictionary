# -*- coding: utf-8 -*-
"""build_xlsx.py — 从 src/dictionary_data.py 生成 docs/ 下两份 xlsx。

与 Markdown 版内容同源（tests 含一致性断言）。运行：
  python tools/build_xlsx.py            # 在仓库根目录执行
"""
from __future__ import annotations

import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.dictionary_data import FIELDS, STATES, TRANSITIONS_ALLOWED, TRANSITIONS_FORBIDDEN  # noqa: E402

HEAD_FILL = PatternFill("solid", fgColor="D9E2F3")
HEAD_FONT = Font(bold=True)
WRAP = Alignment(wrap_text=True, vertical="top")


def _write_sheet(ws, headers, rows, widths):
    for c, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=c, value=h)
        cell.fill, cell.font = HEAD_FILL, HEAD_FONT
        cell.alignment = WRAP
    for r, row in enumerate(rows, 2):
        for c, v in enumerate(row, 1):
            cell = ws.cell(row=r, column=c, value=v)
            cell.alignment = WRAP
    for c, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(c)].width = w
    ws.freeze_panes = "A2"


def build_field_dictionary(path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "会籍字段字典"
    _write_sheet(
        ws,
        ["#", "列名", "中文名", "数据类型", "必填", "敏感级", "约束与默认值", "说明"],
        [list(f) for f in FIELDS],
        [5, 22, 12, 14, 7, 9, 46, 52],
    )
    ws2 = wb.create_sheet("状态码中文名对照")
    _write_sheet(ws2, ["状态码", "中文名（订单逐字）"], [[s[0], s[1]] for s in STATES], [18, 20])
    wb.save(path)


def build_state_transitions(path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "状态总表"
    _write_sheet(
        ws,
        ["#", "状态码", "中文名（订单逐字）", "进入条件", "可流转的下一状态"],
        [[i + 1, *s] for i, s in enumerate(STATES)],
        [5, 16, 16, 44, 34],
    )
    ws2 = wb.create_sheet("允许的流转")
    _write_sheet(
        ws2, ["流转", "是否允许", "说明"],
        [[f"{a} -> {b}", "允许", n] for a, b, n in TRANSITIONS_ALLOWED],
        [30, 10, 52],
    )
    ws3 = wb.create_sheet("禁止的流转")
    _write_sheet(
        ws3, ["流转", "是否允许", "说明"],
        [[f"{a} -> {b}", "禁止（fail-closed，异常标记 422）", n] for a, b, n in TRANSITIONS_FORBIDDEN],
        [30, 30, 58],
    )
    wb.save(path)


def main() -> None:
    docs = ROOT / "docs"
    docs.mkdir(exist_ok=True)
    build_field_dictionary(docs / "membership_field_dictionary.xlsx")
    build_state_transitions(docs / "membership_state_transitions.xlsx")
    print("written:", docs / "membership_field_dictionary.xlsx")
    print("written:", docs / "membership_state_transitions.xlsx")


if __name__ == "__main__":
    main()
