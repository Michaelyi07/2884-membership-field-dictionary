# 会籍状态流转表（Markdown 版）

订单要求：状态枚举——待生效、生效中、即将到期（到期前 60 天）、已到期、已续约、已终止，
写明每种状态的进入条件与可流转的下一状态。本文件为状态流转表；字段字典见
`membership_field_dictionary.md`。xlsx 与 Markdown 两种格式的表格数据出自同一数据源
（tests 含逐格防漂移断言）；Markdown 版另含判定口径与规则详述节（第 3 至 5 节）。

## 1. 状态总表（6 个状态，每个带进入条件与可流转的下一状态）

| # | 状态码 | 中文名（订单逐字） | 进入条件 | 可流转的下一状态 |
|---|---|---|---|---|
| 1 | pending | 待生效 | 会籍申请已提交，等待审核 | 生效中（active）、已终止（terminated） |
| 2 | active | 生效中 | 审核通过且首笔支付完成 | 即将到期（expiring_soon）、已终止（terminated） |
| 3 | expiring_soon | 即将到期 | 距到期日期（end_date）不足 60 天（到期前 60 天窗口） | 已续约（renewed）、已到期（expired） |
| 4 | expired | 已到期 | 已过到期日期（end_date） | 已续约（renewed）、已终止（terminated） |
| 5 | renewed | 已续约 | 续约支付到账（支付确认完成） | 生效中（active） |
| 6 | terminated | 已终止 | 退出流程完成（终态） | 终态，无下一状态 |

## 2. 允许的状态流转对（逐对列出）

| 流转 | 是否允许 | 说明 |
|---|---|---|
| pending -> active | 允许 | 审核通过且首笔支付完成 |
| pending -> terminated | 允许 | 申请撤回或审核不通过退出 |
| active -> expiring_soon | 允许 | 进入到期前 60 天窗口（按 end_date 判定） |
| active -> terminated | 允许 | 生效中退出流程完成 |
| expiring_soon -> renewed | 允许 | 续约支付到账 |
| expiring_soon -> expired | 允许 | 自然到期 |
| expired -> renewed | 允许 | 到期后补续约，续约支付到账 |
| expired -> terminated | 允许 | 到期后退出流程完成 |
| renewed -> active | 允许 | 新周期生效 |

明确禁止的流转（fail-closed，SQL 层触发器拒绝，异常标记 422）：

| 流转 | 是否允许 | 说明 |
|---|---|---|
| expiring_soon -> terminated | 禁止 | 即将到期不能直接跳到已终止；需先自然到期（expired）再走退出流程，管理员干预另行走管理通道 |
| expired -> active | 禁止 | 已到期不能直接回到生效中；必须先经已续约（renewed，续约支付到账）再进生效中 |
| renewed -> expiring_soon | 禁止 | 已续约只能进入生效中 |
| renewed -> expired | 禁止 | 已续约只能进入生效中 |
| renewed -> terminated | 禁止 | 已续约只能进入生效中 |
| active -> renewed | 禁止 | 生效中不能直接标记为已续约 |
| active -> pending | 禁止 | 生效中不能回退待生效 |
| terminated -> pending | 禁止 | 已终止为终态，不可复用（新会籍走新建记录） |
| terminated -> active | 禁止 | 已终止为终态，不可复用 |
| terminated -> expiring_soon | 禁止 | 已终止为终态，不可复用 |
| terminated -> expired | 禁止 | 已终止为终态，不可复用 |
| terminated -> renewed | 禁止 | 已终止为终态，不可复用 |
| 其余未列出的流转对 | 禁止 | 未在允许清单内的转换一律拒绝（fail-closed） |

## 3. 即将到期判定口径

「即将到期（到期前 60 天）」：状态机按 end_date 判定——当 active 会籍满足
CURRENT_DATE >= end_date - INTERVAL '60 days' 且 CURRENT_DATE <= end_date 时，
进入 expiring_soon。

## 4. 一家企业同一时间只能有一个生效中的会籍

规则：一家企业（org_id）同一时间只能有一个生效中（active）的会籍。

数据库层保证（部分唯一索引，软删除行不占用名额）：

```sql
CREATE UNIQUE INDEX ux_membership_active ON membership (org_id)
WHERE status = 'active' AND deleted_at IS NULL;
```

补充断言（任意时刻应返回 0 行）：

```sql
SELECT org_id, COUNT(*) FROM membership
WHERE status = 'active' AND deleted_at IS NULL
GROUP BY org_id HAVING COUNT(*) > 1;
```

边缘口径：企业当前会籍仍处于 active 时发起续约会被拒绝（异常标记 422），须等原会籍
流转到 expired（或 renewed 完成新周期）后才能建立新的 active 会籍。违反部分唯一索引
的插入或更新会被数据库直接拒绝。

## 5. 会籍费（L4，以分存整数）编辑纪律

- membership_fee_cents 敏感级 L4（订单指定），单位：分，BIGINT。
- 由规则表按会籍档位计算写入，禁止人工编辑。
- SQL 层 fail-closed：人工修改该列被触发器拒绝，并写入审计表
  membership_fee_audit（event = amount_manual_edit_rejected）。
- 本文档与字段字典不出现任何真实价格；示例值全部为虚构。
