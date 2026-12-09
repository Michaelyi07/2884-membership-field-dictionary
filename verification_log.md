# Verification Log — Membership Object Field Dictionary and Status Enumerations

真实命令 + 原始输出。环境与版本：

- OS: Windows（win32），bash（Git Bash）
- Python: 3.13.14（专用 venv，路径已从记录中移除）
- PostgreSQL: 16.9（本机 5433 端口验收环境，实测 `select version()` 输出见第 5 节）
- 依赖: psycopg 3.3.10 / openpyxl 3.1.5 / pytest 9.2.0
- 日期: 2026-12-09

脱敏说明（诚实披露）：evidence/ 内文件为本机真实运行后，将本机绝对路径统一替换为
`<repo-root>`（及解释器路径替换为占位符）的版本；除此之外内容未做任何编辑，
退出码与输出行均为原始值。

## 1. fixture 库初始化（真实命令）

```bash
psql -h 127.0.0.1 -p 5433 -U postgres -c 'DROP DATABASE IF EXISTS tenancy_2884_dict'
psql -h 127.0.0.1 -p 5433 -U postgres -c 'CREATE DATABASE tenancy_2884_dict'
psql -h 127.0.0.1 -p 5433 -U postgres -d tenancy_2884_dict -f sql/01_schema.sql   # exit 0
psql -h 127.0.0.1 -p 5433 -U postgres -d tenancy_2884_dict -f sql/02_seed.sql     # exit 0
```

（pytest conftest 以相同 SQL 文件自动初始化；以上为手工等效复现命令。）

## 2. pytest 全套（AC1/AC2/AC3 + 边界 + 文档一致性）

命令：`python -m pytest -v`

原始输出（节选，全文见 evidence/pytest_output.txt，15 passed，exit 0）：

```
tests/test_membership_dict.py::test_ac1_six_states_with_entry_and_next PASSED [  6%]
tests/test_membership_dict.py::test_ac1_state_names_match_order_verbatim PASSED [ 13%]
tests/test_membership_dict.py::test_ac1_allowed_transitions_present PASSED [ 20%]
tests/test_membership_dict.py::test_ac1_edge_expiring_soon_to_terminated_rejected PASSED [ 26%]
tests/test_membership_dict.py::test_ac1_edge_expired_to_active_rejected PASSED [ 33%]
tests/test_membership_dict.py::test_ac2_fee_field_l4_bigint PASSED [ 40%]
tests/test_membership_dict.py::test_ac2_manual_fee_edit_rejected_and_logged PASSED [ 46%]
tests/test_membership_dict.py::test_ac2_rule_table_path_allowed PASSED [ 53%]
tests/test_membership_dict.py::test_ac2_no_real_price_in_documents PASSED [ 60%]
tests/test_membership_dict.py::test_ac3_partial_unique_index_exists PASSED [ 66%]
tests/test_membership_dict.py::test_ac3_second_active_membership_rejected PASSED [ 73%]
tests/test_membership_dict.py::test_ac3_duplicate_active_group_query_zero_rows PASSED [ 80%]
tests/test_membership_dict.py::test_ac3_soft_deleted_active_does_not_block_new_active PASSED [ 86%]
tests/test_membership_dict.py::test_docs_md_consistent_with_data_source PASSED [ 93%]
tests/test_membership_dict.py::test_xlsx_generated_and_consistent PASSED [100%]

============================= 15 passed in 6.32s ==============================
```

## 3. per-AC 验证闸

命令：`python verify_gates.py`；原始输出见 evidence/verify_gates_output.txt：

```
[PASS] AC1 有 6 个状态枚举值，每个指定进入条件与可流转的下一状态
       5 passed in 3.01s
[PASS] AC2 会籍费字段标记为 L4，单位为分
       4 passed in 2.61s
[PASS] AC3 写明一家企业同一时间只能有一个生效中的会籍
       4 passed in 2.40s
[PASS] 文档一致性（md/xlsx 与数据源同源防漂移）
       2 passed in 0.37s
============================================================
ALL GATES: PASS
```

## 4. 验收标准核查查询（psql 真实运行）

命令：`psql -h 127.0.0.1 -p 5433 -U postgres -d tenancy_2884_dict -f sql/03_checks.sql`（exit 0）

原始输出（全文见 evidence/psql_checks_output.txt，节选）：

```
== AC1a: 状态枚举 6 个 ==
 six_states
------------
          6
(1 row)

== AC1b: 进入条件与下一状态无空值 ==
 null_rows
-----------
         0
(1 row)

== AC2a: 会籍费字段 L4 + BIGINT 恰 1 行 ==
 fee_rows
----------
        1
(1 row)

== AC3a: 一家企业同一时间只能有一个生效中会籍（违反分组应 0 行） ==
 org_id | count
--------+-------
(0 rows)
```

## 5. 环境版本实测记录

命令：`psql -h 127.0.0.1 -p 5433 -U postgres -tAc "select version()"`

真实输出：

```
PostgreSQL 16.9, compiled by Visual C++ build 1943, 64-bit
```
