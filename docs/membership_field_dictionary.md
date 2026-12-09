# 会籍对象字段字典（Markdown 版）

订单要求：编写「会籍」对象的字段字典与状态枚举。本文件为字段字典；状态流转表见
`membership_state_transitions.md`。xlsx 与 Markdown 两种格式的表格数据出自同一数据源
（tests 含逐格防漂移断言）；Markdown 版另含口径声明节。

口径声明：

- 敏感级：订单明文指定会籍费为 L4；其余字段订单未指定敏感级，本字典按非敏感（L0）处理，
  后续工单可按平台分级体系调整。L4 含义：资金相关字段，禁止人工直接编辑（见下）。
- 会籍档位名称（基础 / 标准 / 高级）按订单要求使用占位编码 TIER_01 / TIER_02 / TIER_03，
  最终命名由后续命名工单确定。
- 权益包编码依赖其他工单（依赖条款允许桩先行），本字典使用占位编码 BPKG_001 形态。
- 全部示例数据为虚构，不含任何真实个人或企业信息；本文档不出现任何真实价格，
  示例金额列一律写占位标记（见各字段说明）。
- 金额一律以「分」存整数（订单统一技术约定）；会籍费禁止人工直接编辑，
  由规则表计算写入（SQL 层 fail-closed 校验见 sql/01_schema.sql 触发器）。

## 字段清单

| # | 列名 | 中文名 | 数据类型 | 必填 | 敏感级 | 约束与默认值 | 说明 |
|---|---|---|---|---|---|---|---|
| 1 | id | 主键 | UUID | 是 | L0 | PRIMARY KEY，默认 gen_random_uuid() | 统一技术约定主键 |
| 2 | org_id | 所属企业 | UUID | 是 | L0 | NOT NULL，FOREIGN KEY 关联企业表(id) | 统一技术约定；「一家企业同一时间只能有一个生效中的会籍」由部分唯一索引保证（见状态流转表第 4 节） |
| 3 | site_id | 所属会所 | UUID | 否 | L0 | 可空 | 统一技术约定继承列；会籍为企业级对象，会所维度可空 |
| 4 | tier_code | 会籍档位 | VARCHAR(32) | 是 | L0 | NOT NULL，占位枚举 TIER_01/TIER_02/TIER_03（基础/标准/高级，名称用占位） | 档位名称为占位，由命名工单定稿 |
| 5 | start_date | 起始日期 | DATE | 是 | L0 | NOT NULL，CHECK (start_date < end_date) | 会籍生效起始日 |
| 6 | end_date | 到期日期 | DATE | 是 | L0 | NOT NULL，CHECK (end_date > start_date) | 会籍到期日；「即将到期」判定基准（到期前 60 天） |
| 7 | auto_renew | 自动续约标记 | BOOLEAN | 是 | L0 | NOT NULL，DEFAULT false | TRUE 时到期前按规则表自动发起续约 |
| 8 | membership_fee_cents | 会籍费 | BIGINT | 是 | L4 | NOT NULL，单位：分；由规则表按档位计算写入，禁止人工编辑 | 敏感级 L4（订单指定）。SQL 层 fail-closed：人工 UPDATE 该列被拒绝并记录 amount_manual_edit_rejected（见触发器与验证日志）。示例值一律使用虚构占位，文档不出现真实价格 |
| 9 | payment_method | 付款方式 | VARCHAR(32) | 是 | L0 | NOT NULL，占位枚举 PM_ONLINE / PM_INVOICE / PM_ADMIN（线上支付/对公转账/后台调整，名称用占位） | 首笔支付对应状态「生效中」进入条件 |
| 10 | contract_id | 关联合同 | UUID | 否 | L0 | 可空，FOREIGN KEY 关联合同表(id)（合同工单未落地前为桩引用） | 依赖条款：接口桩先行，对接点在 README |
| 11 | benefit_package_code | 权益包编码 | VARCHAR(64) | 是 | L0 | NOT NULL，占位编码 BPKG_001 形态，权益包工单未落地前为占位 | 依赖条款：接口桩先行，对接点在 README |
| 12 | status | 状态 | VARCHAR(16) | 是 | L0 | NOT NULL，CHECK (status IN ('pending','active','expiring_soon','expired','renewed','terminated')) | 六状态枚举，进入条件与流转见状态流转表 |
| 13 | created_at | 创建时间 | TIMESTAMPTZ | 是 | L0 | NOT NULL，DEFAULT now() | 统一技术约定 |
| 14 | created_by | 创建人 | UUID | 是 | L0 | NOT NULL | 统一技术约定 |
| 15 | updated_at | 更新时间 | TIMESTAMPTZ | 否 | L0 | 可空 | 统一技术约定 |
| 16 | deleted_at | 软删除时间 | TIMESTAMPTZ | 否 | L0 | 可空；非空即软删除 | 统一技术约定软删除列 |

## 状态枚举值与中文名对照

| 状态码 | 中文名（订单逐字） |
|---|---|
| pending | 待生效 |
| active | 生效中 |
| expiring_soon | 即将到期 |
| expired | 已到期 |
| renewed | 已续约 |
| terminated | 已终止 |

## 一家企业同一时间只能有一个生效中的会籍

规则原文（订单）：写明一家企业同一时间只能有一个生效中的会籍。

数据库层保证（部分唯一索引，软删除行不占用名额）：

```sql
CREATE UNIQUE INDEX ux_membership_active ON membership (org_id)
WHERE status = 'active' AND deleted_at IS NULL;
```

违反该索引的插入或更新会被数据库直接拒绝；补充断言查询
（任意时刻分组计数应返回 0 行）：

```sql
SELECT org_id, COUNT(*) FROM membership
WHERE status = 'active' AND deleted_at IS NULL
GROUP BY org_id HAVING COUNT(*) > 1;
```

SQL 层完整验证（含违规插入被拒演示）见 sql/03_checks.sql 与 pytest
（tests/test_membership_dict.py），在 PostgreSQL 16.9 验收环境真实运行的
输出记录见 verification_log.md。
