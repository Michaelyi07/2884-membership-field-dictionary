# -*- coding: utf-8 -*-
"""dictionary_data.py — 字段字典与状态流转表的单一数据源。

docs/*.md（手写正源）与 docs/*.xlsx（本数据生成）以及 sql/02_seed.sql 的内容
均与本文件一致；tests/test_membership_dict.py 含一致性断言防漂移。
全部内容为虚构口径定义，不含真实个人/企业信息，不含真实价格。
"""

# 字段清单：no, column(列名), cn(中文名), dtype, required, sensitivity, constraint(约束与默认值), note(说明)
FIELDS = [
    (1, "id", "主键", "UUID", "是", "L0", "PRIMARY KEY，默认 gen_random_uuid()", "统一技术约定主键"),
    (2, "org_id", "所属企业", "UUID", "是", "L0", "NOT NULL，FOREIGN KEY 关联企业表(id)", "统一技术约定；一家企业同一时间只能有一个生效中的会籍，由部分唯一索引保证"),
    (3, "site_id", "所属会所", "UUID", "否", "L0", "可空", "统一技术约定继承列；会籍为企业级对象，会所维度可空"),
    (4, "tier_code", "会籍档位", "VARCHAR(32)", "是", "L0", "NOT NULL，占位枚举 TIER_01/TIER_02/TIER_03（基础/标准/高级，名称用占位）", "档位名称为占位，由命名工单定稿"),
    (5, "start_date", "起始日期", "DATE", "是", "L0", "NOT NULL，CHECK (start_date < end_date)", "会籍生效起始日"),
    (6, "end_date", "到期日期", "DATE", "是", "L0", "NOT NULL，CHECK (end_date > start_date)", "会籍到期日；即将到期判定基准（到期前 60 天）"),
    (7, "auto_renew", "自动续约标记", "BOOLEAN", "是", "L0", "NOT NULL，DEFAULT false", "TRUE 时到期前按规则表自动发起续约"),
    (8, "membership_fee_cents", "会籍费", "BIGINT", "是", "L4", "NOT NULL，单位：分；由规则表按档位计算写入，禁止人工编辑", "敏感级 L4（订单指定）。SQL 层 fail-closed：人工修改该列的 UPDATE 被触发器拦截，值保持不变，拦截事件写入审计表 membership_fee_audit（event=amount_manual_edit_rejected）；示例值一律虚构，文档不出现真实价格"),
    (9, "payment_method", "付款方式", "VARCHAR(32)", "是", "L0", "NOT NULL，占位枚举 PM_ONLINE/PM_INVOICE/PM_ADMIN（线上支付/对公转账/后台调整，名称用占位）", "首笔支付对应状态生效中的进入条件"),
    (10, "contract_id", "关联合同", "UUID", "否", "L0", "可空，FOREIGN KEY 关联合同表(id)（合同工单未落地前为桩引用）", "依赖条款：接口桩先行，对接点在 README"),
    (11, "benefit_package_code", "权益包编码", "VARCHAR(64)", "是", "L0", "NOT NULL，占位编码 BPKG_001 形态，权益包工单未落地前为占位", "依赖条款：接口桩先行，对接点在 README"),
    (12, "status", "状态", "VARCHAR(16)", "是", "L0", "NOT NULL，CHECK (status IN ('pending','active','expiring_soon','expired','renewed','terminated'))", "六状态枚举，进入条件与流转见状态流转表"),
    (13, "created_at", "创建时间", "TIMESTAMPTZ", "是", "L0", "NOT NULL，DEFAULT now()", "统一技术约定"),
    (14, "created_by", "创建人", "UUID", "是", "L0", "NOT NULL", "统一技术约定"),
    (15, "updated_at", "更新时间", "TIMESTAMPTZ", "否", "L0", "可空", "统一技术约定"),
    (16, "deleted_at", "软删除时间", "TIMESTAMPTZ", "否", "L0", "可空；非空即软删除", "统一技术约定软删除列"),
]

# 状态总表：code, cn(订单逐字), entry_condition(进入条件), next_state(可流转的下一状态，中文)
STATES = [
    ("pending", "待生效", "会籍申请已提交，等待审核", "生效中（active）、已终止（terminated）"),
    ("active", "生效中", "审核通过且首笔支付完成", "即将到期（expiring_soon）、已终止（terminated）"),
    ("expiring_soon", "即将到期", "距到期日期（end_date）不足 60 天（到期前 60 天窗口）", "已续约（renewed）、已到期（expired）"),
    ("expired", "已到期", "已过到期日期（end_date）", "已续约（renewed）、已终止（terminated）"),
    ("renewed", "已续约", "续约支付到账（支付确认完成）", "生效中（active）"),
    ("terminated", "已终止", "退出流程完成（终态）", "终态，无下一状态"),
]

# 允许的状态流转对：from, to, note
TRANSITIONS_ALLOWED = [
    ("pending", "active", "审核通过且首笔支付完成"),
    ("pending", "terminated", "申请撤回或审核不通过退出"),
    ("active", "expiring_soon", "进入到期前 60 天窗口（按 end_date 判定）"),
    ("active", "terminated", "生效中退出流程完成"),
    ("expiring_soon", "renewed", "续约支付到账"),
    ("expiring_soon", "expired", "自然到期"),
    ("expired", "renewed", "到期后补续约，续约支付到账"),
    ("expired", "terminated", "到期后退出流程完成"),
    ("renewed", "active", "新周期生效"),
]

# 明确禁止的流转（fail-closed）：from, to, note（未列出的流转对也一律禁止）
TRANSITIONS_FORBIDDEN = [
    ("expiring_soon", "terminated", "即将到期不能直接跳到已终止；需先自然到期（expired）再走退出流程，管理员干预另行走管理通道"),
    ("expired", "active", "已到期不能直接回到生效中；必须先经已续约（renewed，续约支付到账）再进生效中"),
    ("renewed", "expiring_soon", "已续约只能进入生效中"),
    ("renewed", "expired", "已续约只能进入生效中"),
    ("renewed", "terminated", "已续约只能进入生效中"),
    ("active", "renewed", "生效中不能直接标记为已续约"),
    ("active", "pending", "生效中不能回退待生效"),
    ("terminated", "pending", "已终止为终态，不可复用"),
    ("terminated", "active", "已终止为终态，不可复用"),
    ("terminated", "expiring_soon", "已终止为终态，不可复用"),
    ("terminated", "expired", "已终止为终态，不可复用"),
    ("terminated", "renewed", "已终止为终态，不可复用"),
]

# 六状态码（seed 与 CHECK 约束共用，顺序与订单枚举一致）
STATUS_CODES = [s[0] for s in STATES]

# 会籍费字段（AC2 核查对象）
FEE_FIELD = {
    "field_name": "membership_fee_cents",
    "sensitivity": "L4",
    "data_type": "BIGINT",
}

# 文档价格 token 扫描模式（文档不出现真实价格；命中即失败）
PRICE_TOKEN_PATTERNS = [
    r"(¥|\$|￥)\s*[0-9]",
    r"[0-9]\s*(元|USD|CNY|RMB)",
    r"(USD|CNY|RMB)\s*[0-9]",
    r"[0-9]+(\.[0-9]+)?\s*分",
    r"[0-9]+(\.[0-9]+)?\s*(美元|人民币)",
]
