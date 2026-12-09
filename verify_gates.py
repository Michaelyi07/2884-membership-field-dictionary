# -*- coding: utf-8 -*-
"""verify_gates.py — per-AC verification gates (pytest-subset mode).

每条 AC 跑一个聚焦 pytest 子集，报告真实 pytest summary 行；exit 0 仅当全过。
GATES 表按本单验收标准填（AC 描述 -> 测试节点名列表）。
"""
from __future__ import annotations

import subprocess
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

PY = sys.executable
TEST_FILE = "tests/test_membership_dict.py"
GATES = [
    ("AC1 有 6 个状态枚举值，每个指定进入条件与可流转的下一状态",
     ["test_ac1_six_states_with_entry_and_next",
      "test_ac1_state_names_match_order_verbatim",
      "test_ac1_allowed_transitions_present",
      "test_ac1_edge_expiring_soon_to_terminated_rejected",
      "test_ac1_edge_expired_to_active_rejected"]),
    ("AC2 会籍费字段标记为 L4，单位为分",
     ["test_ac2_fee_field_l4_bigint",
      "test_ac2_manual_fee_edit_rejected_and_logged",
      "test_ac2_rule_table_path_allowed",
      "test_ac2_no_real_price_in_documents"]),
    ("AC3 写明一家企业同一时间只能有一个生效中的会籍",
     ["test_ac3_partial_unique_index_exists",
      "test_ac3_second_active_membership_rejected",
      "test_ac3_duplicate_active_group_query_zero_rows",
      "test_ac3_soft_deleted_active_does_not_block_new_active"]),
    ("文档一致性（md/xlsx 与数据源同源防漂移）",
     ["test_docs_md_consistent_with_data_source",
      "test_xlsx_generated_and_consistent"]),
]


def main() -> None:
    ok_all = True
    for name, tests in GATES:
        nodeids = [f"{TEST_FILE}::{t}" for t in tests]
        r = subprocess.run([PY, "-m", "pytest", "-q", "--tb=short", *nodeids],
                           capture_output=True, text=True)
        lines = (r.stdout or "").strip().splitlines()
        summary = lines[-1] if lines else "(no output)"
        ok = r.returncode == 0
        ok_all = ok_all and ok
        print(f"[{'PASS' if ok else 'FAIL'}] {name}\n       {summary}")
    print("=" * 60)
    print("ALL GATES:", "PASS" if ok_all else "FAIL")
    sys.exit(0 if ok_all else 1)


if __name__ == "__main__":
    main()
