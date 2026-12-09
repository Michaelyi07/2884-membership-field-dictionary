-- 02_seed.sql — 状态枚举（6 状态，中文名逐字）+ 允许流转对 + 字段字典 16 行 + 虚构样例
-- 全部为虚构数据；样例金额为虚构分值，不代表任何真实价格。

BEGIN;

-- 数据装载通路：seed/存量导入专用（见 01_schema.sql 护栏说明）
SET LOCAL app.allow_status_seed = '1';

INSERT INTO state_enum (status, status_name_cn, entry_condition, next_state) VALUES
  ('pending',        '待生效',   '会籍申请已提交，等待审核', '生效中（active）、已终止（terminated）'),
  ('active',         '生效中',   '审核通过且首笔支付完成',   '即将到期（expiring_soon）、已终止（terminated）'),
  ('expiring_soon',  '即将到期', '距到期日期（end_date）不足 60 天（到期前 60 天窗口）', '已续约（renewed）、已到期（expired）'),
  ('expired',        '已到期',   '已过到期日期（end_date）', '已续约（renewed）、已终止（terminated）'),
  ('renewed',        '已续约',   '续约支付到账（支付确认完成）', '生效中（active）'),
  ('terminated',     '已终止',   '退出流程完成（终态）',     '终态，无下一状态');

INSERT INTO allowed_transitions (from_status, to_status, note) VALUES
  ('pending',       'active',        '审核通过且首笔支付完成'),
  ('pending',       'terminated',    '申请撤回或审核不通过退出'),
  ('active',        'expiring_soon', '进入到期前 60 天窗口（按 end_date 判定）'),
  ('active',        'terminated',    '生效中退出流程完成'),
  ('expiring_soon', 'renewed',       '续约支付到账'),
  ('expiring_soon', 'expired',       '自然到期'),
  ('expired',       'renewed',       '到期后补续约，续约支付到账'),
  ('expired',       'terminated',    '到期后退出流程完成'),
  ('renewed',       'active',        '新周期生效');

INSERT INTO field_dict (field_name, column_name_cn, data_type, required, sensitivity, constraint_note, description) VALUES
  ('id',                   '主键',       'UUID',        '是', 'L0', 'PRIMARY KEY，默认 gen_random_uuid()', '统一技术约定主键'),
  ('org_id',               '所属企业',   'UUID',        '是', 'L0', 'NOT NULL，FOREIGN KEY 关联企业表(id)', '统一技术约定；一家企业同一时间只能有一个生效中的会籍，由部分唯一索引保证'),
  ('site_id',              '所属会所',   'UUID',        '否', 'L0', '可空', '统一技术约定继承列；会籍为企业级对象，会所维度可空'),
  ('tier_code',            '会籍档位',   'VARCHAR(32)', '是', 'L0', 'NOT NULL，占位枚举 TIER_01/TIER_02/TIER_03（基础/标准/高级，名称用占位）', '档位名称为占位，由命名工单定稿'),
  ('start_date',           '起始日期',   'DATE',        '是', 'L0', 'NOT NULL，CHECK (start_date < end_date)', '会籍生效起始日'),
  ('end_date',             '到期日期',   'DATE',        '是', 'L0', 'NOT NULL，CHECK (end_date > start_date)', '会籍到期日；即将到期判定基准（到期前 60 天）'),
  ('auto_renew',           '自动续约标记', 'BOOLEAN',   '是', 'L0', 'NOT NULL，DEFAULT false', 'TRUE 时到期前按规则表自动发起续约'),
  ('membership_fee_cents', '会籍费',     'BIGINT',      '是', 'L4', 'NOT NULL，单位：分；由规则表按档位计算写入，禁止人工编辑', '敏感级 L4（订单指定）。SQL 层 fail-closed：人工修改该列的 UPDATE 被触发器拦截，值保持不变，拦截事件写入审计表 membership_fee_audit（event=amount_manual_edit_rejected）'),
  ('payment_method',       '付款方式',   'VARCHAR(32)', '是', 'L0', 'NOT NULL，占位枚举 PM_ONLINE/PM_INVOICE/PM_ADMIN（线上支付/对公转账/后台调整，名称用占位）', '首笔支付对应状态生效中的进入条件'),
  ('contract_id',          '关联合同',   'UUID',        '否', 'L0', '可空，FOREIGN KEY 关联合同表(id)（合同工单未落地前为桩引用）', '依赖条款：接口桩先行，对接点在 README'),
  ('benefit_package_code', '权益包编码', 'VARCHAR(64)', '是', 'L0', 'NOT NULL，占位编码 BPKG_001 形态，权益包工单未落地前为占位', '依赖条款：接口桩先行，对接点在 README'),
  ('status',               '状态',       'VARCHAR(16)', '是', 'L0', 'NOT NULL，CHECK (status IN (''pending'',''active'',''expiring_soon'',''expired'',''renewed'',''terminated''))', '六状态枚举，进入条件与流转见状态流转表'),
  ('created_at',           '创建时间',   'TIMESTAMPTZ', '是', 'L0', 'NOT NULL，DEFAULT now()', '统一技术约定'),
  ('created_by',           '创建人',     'UUID',        '是', 'L0', 'NOT NULL', '统一技术约定'),
  ('updated_at',           '更新时间',   'TIMESTAMPTZ', '否', 'L0', '可空', '统一技术约定'),
  ('deleted_at',           '软删除时间', 'TIMESTAMPTZ', '否', 'L0', '可空；非空即软删除', '统一技术约定软删除列');

-- 虚构样例（金额为虚构分值，仅用于验证流程；实际价格由规则表按档位计算）
INSERT INTO membership
  (org_id, tier_code, start_date, end_date, auto_renew, membership_fee_cents,
   payment_method, benefit_package_code, status, created_by)
VALUES
  ('11111111-1111-4111-8111-111111111111', 'TIER_01', DATE '2026-01-10', DATE '2026-12-31', false,
   12800000, 'PM_ONLINE', 'BPKG_001', 'active',   gen_random_uuid()),
  ('22222222-2222-4222-8222-222222222222', 'TIER_02', DATE '2026-06-01', DATE '2027-05-31', true,
   25800000, 'PM_INVOICE', 'BPKG_001', 'pending', gen_random_uuid()),
  ('33333333-3333-4333-8333-333333333333', 'TIER_03', DATE '2025-01-01', DATE '2025-12-31', false,
   39800000, 'PM_ADMIN', 'BPKG_002', 'expired', gen_random_uuid());

COMMIT;
