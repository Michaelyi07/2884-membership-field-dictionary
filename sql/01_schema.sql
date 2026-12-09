-- 01_schema.sql — 会籍对象表结构（PostgreSQL 16，统一技术约定）
-- 全部口径为虚构定义；金额以「分」存整数；软删除列 deleted_at。
-- psql -h <host> -p <port> -U <user> -d <db> -f sql/01_schema.sql

BEGIN;

-- 会籍主表：统一技术约定列 id/org_id/site_id/created_at/created_by/updated_at/deleted_at 全量继承
CREATE TABLE IF NOT EXISTS membership (
  id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id               UUID        NOT NULL,
  site_id              UUID        NULL,
  tier_code            VARCHAR(32) NOT NULL CHECK (tier_code IN ('TIER_01','TIER_02','TIER_03')),
  start_date           DATE        NOT NULL CHECK (start_date < end_date),
  end_date             DATE        NOT NULL CHECK (end_date > start_date),
  auto_renew           BOOLEAN     NOT NULL DEFAULT false,
  membership_fee_cents BIGINT      NOT NULL,          -- 单位：分，敏感级 L4
  payment_method       VARCHAR(32) NOT NULL CHECK (payment_method IN ('PM_ONLINE','PM_INVOICE','PM_ADMIN')),
  contract_id          UUID        NULL,               -- 合同工单未落地前为桩引用
  benefit_package_code VARCHAR(64) NOT NULL,           -- 权益包工单未落地前为占位编码
  status               VARCHAR(16) NOT NULL CHECK (status IN ('pending','active','expiring_soon','expired','renewed','terminated')),
  created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
  created_by           UUID        NOT NULL,
  updated_at           TIMESTAMPTZ NULL,
  deleted_at           TIMESTAMPTZ NULL
);

-- 订单规则：一家企业同一时间只能有一个生效中的会籍（软删除行不占用名额）
CREATE UNIQUE INDEX IF NOT EXISTS ux_membership_active
  ON membership (org_id) WHERE status = 'active' AND deleted_at IS NULL;

-- 状态枚举表（6 行 seed 见 02_seed.sql；entry_condition / next_state 均非空）
CREATE TABLE IF NOT EXISTS state_enum (
  status          VARCHAR(16) PRIMARY KEY
                  CHECK (status IN ('pending','active','expiring_soon','expired','renewed','terminated')),
  status_name_cn  VARCHAR(32) NOT NULL,
  entry_condition TEXT        NOT NULL,
  next_state      TEXT        NOT NULL
);

-- 允许的流转对（逐对列出；状态流转表「允许的流转」节的机械化）
CREATE TABLE IF NOT EXISTS allowed_transitions (
  from_status VARCHAR(16) NOT NULL REFERENCES state_enum(status),
  to_status   VARCHAR(16) NOT NULL REFERENCES state_enum(status),
  note        TEXT        NOT NULL,
  PRIMARY KEY (from_status, to_status)
);

-- 字段字典机器可读表（字段字典 16 行 seed 见 02_seed.sql；AC2 核查对象）
CREATE TABLE IF NOT EXISTS field_dict (
  field_name      VARCHAR(64) PRIMARY KEY,
  column_name_cn  VARCHAR(64) NOT NULL,
  data_type       VARCHAR(32) NOT NULL,
  required        VARCHAR(4)  NOT NULL,
  sensitivity     VARCHAR(8)  NOT NULL,
  constraint_note TEXT        NOT NULL,
  description     TEXT        NOT NULL
);

-- 会籍费拦截审计表：人工编辑被拦截的事件记录（event = amount_manual_edit_rejected）
CREATE TABLE IF NOT EXISTS membership_fee_audit (
  id           BIGSERIAL PRIMARY KEY,
  membership_id UUID       NOT NULL,
  org_id       UUID        NOT NULL,
  old_cents    BIGINT      NOT NULL,
  new_cents    BIGINT      NOT NULL,
  event        VARCHAR(64) NOT NULL,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 状态流转护栏：新建只能从待生效开始；状态变更必须落在允许流转对内，否则拒绝（异常标记 422）。
-- 例外通路：数据装载/迁移（seed、存量导入）设会话参数 app.allow_status_seed = '1' 放行——
-- 该通路仅用于初始化装载，不改变任何运行时流转约束。
CREATE OR REPLACE FUNCTION membership_transition_guard() RETURNS trigger AS $$
BEGIN
  IF coalesce(current_setting('app.allow_status_seed', true), '') = '1' THEN
    RETURN NEW;
  END IF;
  IF TG_OP = 'INSERT' THEN
    IF NEW.status <> 'pending' THEN
      RAISE EXCEPTION '422: new membership must start in pending (got %)', NEW.status;
    END IF;
    RETURN NEW;
  END IF;
  -- UPDATE OF status
  IF NOT EXISTS (
    SELECT 1 FROM allowed_transitions t
    WHERE t.from_status = OLD.status AND t.to_status = NEW.status
  ) THEN
    RAISE EXCEPTION '422: transition % -> % is not allowed (fail-closed)', OLD.status, NEW.status;
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_membership_transition ON membership;
CREATE TRIGGER trg_membership_transition
  BEFORE INSERT OR UPDATE OF status ON membership
  FOR EACH ROW EXECUTE FUNCTION membership_transition_guard();

-- 会籍费 L4 护栏：人工修改被拦截（值保持不变）并记录拦截事件；
-- 规则表计算写入走专用会话参数 app.allow_fee_edit = 'rule_table'（规则表工单对接点）
CREATE OR REPLACE FUNCTION membership_fee_guard() RETURNS trigger AS $$
BEGIN
  IF NEW.membership_fee_cents IS DISTINCT FROM OLD.membership_fee_cents
     AND coalesce(current_setting('app.allow_fee_edit', true), '') <> 'rule_table' THEN
    INSERT INTO membership_fee_audit (membership_id, org_id, old_cents, new_cents, event)
    VALUES (OLD.id, OLD.org_id, OLD.membership_fee_cents, NEW.membership_fee_cents,
            'amount_manual_edit_rejected');
    NEW.membership_fee_cents := OLD.membership_fee_cents;  -- fail-closed：值保持不变
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_membership_fee ON membership;
CREATE TRIGGER trg_membership_fee
  BEFORE UPDATE OF membership_fee_cents ON membership
  FOR EACH ROW EXECUTE FUNCTION membership_fee_guard();

COMMIT;
