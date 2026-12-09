-- 03_checks.sql — 验收标准核查查询（真实环境运行，输出记录见 verification_log.md）
-- psql -h <host> -p <port> -U <user> -d <db> -f sql/03_checks.sql

\echo '== AC1a: 状态枚举 6 个 =='
SELECT COUNT(DISTINCT status) AS six_states FROM state_enum;

\echo '== AC1b: 进入条件与下一状态无空值 =='
SELECT COUNT(*) AS null_rows FROM state_enum
WHERE entry_condition IS NULL OR next_state IS NULL;

\echo '== AC1c: 六状态中文名（订单逐字） =='
SELECT status, status_name_cn FROM state_enum ORDER BY status;

\echo '== AC2a: 会籍费字段 L4 + BIGINT 恰 1 行 =='
SELECT COUNT(*) AS fee_rows FROM field_dict
WHERE field_name = 'membership_fee_cents'
  AND sensitivity = 'L4' AND data_type = 'BIGINT';

\echo '== AC3a: 一家企业同一时间只能有一个生效中会籍（违反分组应 0 行） =='
SELECT org_id, COUNT(*) FROM membership
WHERE status = 'active' AND deleted_at IS NULL
GROUP BY org_id HAVING COUNT(*) > 1;

\echo '== 补充: 部分唯一索引存在性 =='
SELECT indexname FROM pg_indexes
WHERE tablename = 'membership' AND indexname = 'ux_membership_active';

\echo '== 补充: 允许流转对 9 条 =='
SELECT COUNT(*) AS allowed_pairs FROM allowed_transitions;

\echo '== 说明: 违规场景为交互式拒绝（触发器 422 / 唯一索引冲突），演示见 pytest tests/test_membership_dict.py 与 verification_log.md =='
