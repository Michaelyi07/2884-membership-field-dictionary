# Membership Object Field Dictionary and Status Enumerations

会籍对象字段字典与状态枚举（6 状态 + 进入条件 + 可流转下一状态 + 一企业一生效会籍规则），
Markdown 与 xlsx 双格式交付，附 SQL 层机械化验证（PostgreSQL 16）。

All data fictional; no real personal or enterprise information; no client name; no real
prices in any document.

GitHub URL note: the repository account name is the publishing account identifier
required by the platform delivery standard (public repo + URL in delivery note), not a
person appearing in the delivery content; all person/company names in the content are
fictional.

## What is inside

| Path | Content |
|---|---|
| docs/membership_field_dictionary.md | 会籍字段字典（Markdown）：16 字段逐行（订单 10 字段逐字 + 统一技术约定 7 列），会籍费 L4/分/BIGINT |
| docs/membership_field_dictionary.xlsx | 同源表格数据 xlsx（tools/build_xlsx.py 生成，tests 逐格断言一致） |
| docs/membership_state_transitions.md | 状态流转表（Markdown）：6 状态逐字 + 进入条件 + 下一状态 + 允许/禁止流转对 + 一企业一生效会籍规则 |
| docs/membership_state_transitions.xlsx | 同源表格数据 xlsx（逐格断言一致） |
| src/dictionary_data.py | 单一数据源（md 手写正源与 xlsx 生成同源，tests 含防漂移断言） |
| sql/01_schema.sql | membership/state_enum/allowed_transitions/field_dict/membership_fee_audit 表 + 部分唯一索引 + 流转护栏与费用 L4 护栏触发器 |
| sql/02_seed.sql | 6 状态（中文名逐字）+ 9 条允许流转对 + 字段字典 16 行 + 虚构样例 |
| sql/03_checks.sql | 验收标准核查查询（真实运行输出见 evidence/psql_checks_output.txt） |
| tests/test_membership_dict.py | pytest 15 条（AC1/AC2/AC3 + 边界 + 文档一致性），真实运行于 PG16 |
| verify_gates.py | per-AC 验证闸（真实 pytest 子集输出） |
| evidence/ | 原始输出：pytest、verify_gates、psql checks |

## Running

Requirements: Python 3.11+, PostgreSQL 16 reachable, openpyxl + pytest + psycopg[binary].

```bash
# fixture 库由测试自动创建（schema+seed 即 sql/01、02 两个文件）
export TENANCY_TEST_ADMIN_URL="postgresql://user:password@host:5432/postgres"   # 可选覆盖
python -m pytest -v
python verify_gates.py
psql -d <db> -f sql/03_checks.sql
python tools/build_xlsx.py        # 重新生成两份 xlsx
```

## 集成点（stub 对接点）

| Dependency | Stub shape | Swap point |
|---|---|---|
| 企业表（所属企业 FK） | org_id 为 UUID 桩引用，样例数据虚构 | 企业表工单落地后加真实 FK |
| 合同表（关联合同） | contract_id 可空桩引用 | 合同工单落地后补 FK |
| 权益包编码 | 占位编码 BPKG_001 形态 | 权益包工单定稿后替换占位 |
| 会籍档位命名 | 占位 TIER_01/02/03（订单明文「名称用占位」） | 命名工单定稿后替换 |
| 规则表计算会籍费 | 会话参数 app.allow_fee_edit='rule_table' 放行计算写入 | 规则表工单落地后按该参数接入 |

## 口径说明（订单未明文处的实现选择）

- 敏感级：订单仅明文指定会籍费 L4；其余字段按非敏感（L0）处理，可由后续工单调整。
- 状态码英文 pending/active/expiring_soon/expired/renewed/terminated 与订单中文名逐字
  对照（见 docs/membership_state_transitions.md 第 1 节），CHECK 约束与 seed 双侧锁定。
- 已终止为终态：next_state 记「终态，无下一状态」，state_enum.next_state 列保持非空
  （AC1 查询「无空值」由该口径满足）。
- 未在允许清单内的状态流转一律拒绝（fail-closed），触发器异常标记 422（HTTP 层映射
  由后续 API 工单实现，本单为数据字典与数据库层护栏）。
- 会籍费人工编辑（UPDATE 路径）fail-closed：值保持不变 + 拦截事件入审计表
  （event=amount_manual_edit_rejected）；初始值在建会籍 INSERT 时写入；
  规则表计算写入经会话参数放行（上表对接点）。
- 即将到期判定：CURRENT_DATE >= end_date - 60 天 且 <= end_date（到期前 60 天窗口）。
