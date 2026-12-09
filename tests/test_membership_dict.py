# -*- coding: utf-8 -*-
"""pytest — 订单验收标准逐条映射（全部真实运行在 PostgreSQL 16 验收环境）。

AC1: 有 6 个状态枚举值，每个指定进入条件与可流转的下一状态
AC2: 会籍费字段标记为 L4，单位为分
AC3: 写明一家企业同一时间只能有一个生效中的会籍
"""
from __future__ import annotations

import re
import sys
import uuid
from pathlib import Path

import psycopg
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.dictionary_data import (  # noqa: E402
    FIELDS, PRICE_TOKEN_PATTERNS, STATES, TRANSITIONS_ALLOWED, TRANSITIONS_FORBIDDEN,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
DOCS = REPO_ROOT / "docs"

ORDER_STATE_CN = ["待生效", "生效中", "即将到期", "已到期", "已续约", "已终止"]


# ---------- AC1 ----------

def test_ac1_six_states_with_entry_and_next(conn):
    """AC1: 6 个状态枚举，进入条件与下一状态均非空。"""
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(DISTINCT status) FROM state_enum")
        assert cur.fetchone()[0] == 6
        cur.execute("SELECT COUNT(*) FROM state_enum WHERE entry_condition IS NULL OR next_state IS NULL")
        assert cur.fetchone()[0] == 0


def test_ac1_state_names_match_order_verbatim(conn):
    """AC1: 六状态中文名与订单逐字一致（待生效/生效中/即将到期/已到期/已续约/已终止）。"""
    with conn.cursor() as cur:
        cur.execute("SELECT status_name_cn FROM state_enum ORDER BY status")
        names = [r[0] for r in cur.fetchall()]
    assert sorted(names) == sorted(ORDER_STATE_CN)
    assert len(names) == 6
    assert [s[1] for s in STATES] == ORDER_STATE_CN


def test_ac1_allowed_transitions_present(conn):
    """AC1: 允许流转对 9 条全部入库（每个状态的下一状态可机械执行）。"""
    with conn.cursor() as cur:
        cur.execute("SELECT from_status, to_status FROM allowed_transitions ORDER BY 1, 2")
        pairs = set(cur.fetchall())
    assert pairs == {(a, b) for a, b, _ in TRANSITIONS_ALLOWED}
    assert len(pairs) == 9


def test_ac1_edge_expiring_soon_to_terminated_rejected(conn, db_url):
    """AC1 边界：即将到期不能直接跳到已终止（无管理员动作），触发器拒绝并标 422。"""
    org = str(uuid.uuid4())
    with psycopg.connect(db_url) as c:
        with c.cursor() as cur:
            cur.execute(
                "INSERT INTO membership (org_id, tier_code, start_date, end_date,"
                " auto_renew, membership_fee_cents, payment_method,"
                " benefit_package_code, status, created_by)"
                " VALUES (%s,'TIER_01',DATE '2026-01-10',CURRENT_DATE + INTERVAL '30 days',false,0,"
                " 'PM_ONLINE','BPKG_001','pending',gen_random_uuid()) RETURNING id",
                (org,))
            mid = cur.fetchone()[0]
            # pending -> active -> expiring_soon（到期前 60 天窗口内：未来 30 天到期）
            cur.execute("UPDATE membership SET status = 'active' WHERE id = %s", (mid,))
            cur.execute(
                "UPDATE membership SET status = 'expiring_soon' WHERE id = %s", (mid,))
            with pytest.raises(psycopg.errors.RaiseException, match="422"):
                cur.execute(
                    "UPDATE membership SET status = 'terminated' WHERE id = %s", (mid,))
                c.commit()
            c.rollback()


def test_ac1_edge_expired_to_active_rejected(conn, db_url):
    """AC1 边界：已到期不能直接回到生效中（必须经已续约），触发器拒绝并标 422。"""
    with psycopg.connect(db_url) as c:
        with c.cursor() as cur:
            cur.execute("SELECT id FROM membership WHERE status = 'expired' LIMIT 1")
            mid = cur.fetchone()[0]
            with pytest.raises(psycopg.errors.RaiseException, match="422"):
                cur.execute("UPDATE membership SET status = 'active' WHERE id = %s", (mid,))
                c.commit()
            c.rollback()


# ---------- AC2 ----------

def test_ac2_fee_field_l4_bigint(conn):
    """AC2: 会籍费字段标记 L4、单位分（BIGINT 存整数）。"""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT COUNT(*) FROM field_dict WHERE field_name = 'membership_fee_cents'"
            " AND sensitivity = 'L4' AND data_type = 'BIGINT'")
        assert cur.fetchone()[0] == 1


def test_ac2_manual_fee_edit_rejected_and_logged(conn, db_url):
    """AC2 边界：人工编辑会籍费 fail-closed——值保持不变，拦截事件入审计表。"""
    with psycopg.connect(db_url) as c:
        with c.cursor() as cur:
            cur.execute("SELECT id, org_id, membership_fee_cents FROM membership LIMIT 1")
            mid, org_id, fee = cur.fetchone()
            cur.execute(
                "UPDATE membership SET membership_fee_cents = membership_fee_cents + 1"
                " WHERE id = %s", (mid,))
            cur.execute("SELECT membership_fee_cents FROM membership WHERE id = %s", (mid,))
            assert cur.fetchone()[0] == fee  # 值保持不变（fail-closed）
            cur.execute(
                "SELECT COUNT(*) FROM membership_fee_audit WHERE membership_id = %s"
                " AND event = 'amount_manual_edit_rejected'", (mid,))
            assert cur.fetchone()[0] == 1  # 拦截事件已记录
            c.rollback()


def test_ac2_rule_table_path_allowed(conn, db_url):
    """AC2 补充：规则表专用会话参数下计算写入放行（规则表工单对接点），无拦截记录。"""
    with psycopg.connect(db_url) as c:
        with c.cursor() as cur:
            cur.execute("SELECT id, membership_fee_cents FROM membership LIMIT 1")
            mid, fee = cur.fetchone()
            cur.execute("SET app.allow_fee_edit = 'rule_table'")
            cur.execute(
                "UPDATE membership SET membership_fee_cents = %s WHERE id = %s",
                (fee + 500, mid))
            cur.execute("SELECT membership_fee_cents FROM membership WHERE id = %s", (mid,))
            assert cur.fetchone()[0] == fee + 500
            cur.execute(
                "SELECT COUNT(*) FROM membership_fee_audit WHERE membership_id = %s"
                " AND event = 'amount_manual_edit_rejected'", (mid,))
            assert cur.fetchone()[0] == 0
            c.rollback()


def test_ac2_no_real_price_in_documents():
    """AC2/保密：文档（md 与 xlsx）不出现任何真实价格 token（价格词扫描 0 命中）。"""
    hits = []
    for md in DOCS.glob("*.md"):
        text = md.read_text(encoding="utf-8")
        for pat in PRICE_TOKEN_PATTERNS:
            for m in re.finditer(pat, text):
                hits.append(f"{md.name}: {m.group(0)!r}")
    for xlsx in DOCS.glob("*.xlsx"):
        from openpyxl import load_workbook
        wb = load_workbook(xlsx, read_only=True)
        for ws in wb.worksheets:
            for row in ws.iter_rows(values_only=True):
                for v in row:
                    if isinstance(v, str):
                        for pat in PRICE_TOKEN_PATTERNS:
                            for m in re.finditer(pat, v):
                                hits.append(f"{xlsx.name}: {m.group(0)!r}")
        wb.close()
    assert hits == [], f"price tokens found: {hits}"


# ---------- AC3 ----------

def test_ac3_partial_unique_index_exists(conn):
    """AC3: 部分唯一索引存在（软删除行不占用名额）。"""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT indexdef FROM pg_indexes WHERE indexname = 'ux_membership_active'")
        row = cur.fetchone()
        assert row is not None
        assert "org_id" in row[0] and "deleted_at IS NULL" in row[0]


def test_ac3_second_active_membership_rejected(conn, db_url):
    """AC3 边界：同一企业第二张生效中会籍插入被唯一索引拒绝。"""
    with psycopg.connect(db_url) as c:
        with c.cursor() as cur:
            cur.execute(
                "SELECT org_id FROM membership WHERE status = 'active'"
                " AND deleted_at IS NULL LIMIT 1")
            org_id = cur.fetchone()[0]
            with pytest.raises(psycopg.errors.UniqueViolation):
                cur.execute(
                    "INSERT INTO membership (org_id, tier_code, start_date, end_date,"
                    " auto_renew, membership_fee_cents, payment_method,"
                    " benefit_package_code, status, created_by)"
                    " VALUES (%s,'TIER_02',DATE '2026-03-01',DATE '2027-02-28',false,0,"
                    " 'PM_ONLINE','BPKG_001','pending',gen_random_uuid())",
                    (org_id,))
                cur.execute(
                    "UPDATE membership SET status = 'active' WHERE org_id = %s"
                    " AND status = 'pending'", (org_id,))
                c.commit()
            c.rollback()


def test_ac3_duplicate_active_group_query_zero_rows(conn):
    """AC3: 补充断言查询返回 0 行。"""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT org_id, COUNT(*) FROM membership"
            " WHERE status = 'active' AND deleted_at IS NULL"
            " GROUP BY org_id HAVING COUNT(*) > 1")
        assert cur.fetchall() == []


def test_ac3_soft_deleted_active_does_not_block_new_active(conn, db_url):
    """AC3 边界：软删除的 active 行不占用唯一名额（新会籍可生效）。"""
    org = str(uuid.uuid4())
    with psycopg.connect(db_url, autocommit=True) as c:
        with c.cursor() as cur:
            cur.execute(
                "INSERT INTO membership (org_id, tier_code, start_date, end_date,"
                " auto_renew, membership_fee_cents, payment_method,"
                " benefit_package_code, status, created_by)"
                " VALUES (%s,'TIER_01',DATE '2026-01-01',DATE '2026-12-31',false,0,"
                " 'PM_ONLINE','BPKG_001','pending',gen_random_uuid()) RETURNING id",
                (org,))
            mid1 = cur.fetchone()[0]
            cur.execute("UPDATE membership SET status = 'active' WHERE id = %s", (mid1,))
            cur.execute(
                "UPDATE membership SET deleted_at = now() WHERE id = %s", (mid1,))
            cur.execute(
                "INSERT INTO membership (org_id, tier_code, start_date, end_date,"
                " auto_renew, membership_fee_cents, payment_method,"
                " benefit_package_code, status, created_by)"
                " VALUES (%s,'TIER_01',DATE '2027-01-01',DATE '2027-12-31',false,0,"
                " 'PM_ONLINE','BPKG_001','pending',gen_random_uuid()) RETURNING id",
                (org,))
            mid2 = cur.fetchone()[0]
            cur.execute("UPDATE membership SET status = 'active' WHERE id = %s", (mid2,))
            cur.execute(
                "SELECT COUNT(*) FROM membership WHERE org_id = %s"
                " AND status = 'active' AND deleted_at IS NULL", (org,))
            assert cur.fetchone()[0] == 1


# ---------- 文档一致性（防漂移） ----------

def test_docs_md_consistent_with_data_source():
    """docs/*.md 表格行与 src/dictionary_data.py 同源一致（防漂移断言）。"""
    dict_md = (DOCS / "membership_field_dictionary.md").read_text(encoding="utf-8")
    trans_md = (DOCS / "membership_state_transitions.md").read_text(encoding="utf-8")
    for f in FIELDS:
        assert f[1] in dict_md, f"field {f[1]} missing in dictionary md"
    for s in STATES:
        assert s[0] in trans_md and s[1] in trans_md, f"state {s[0]} missing in transitions md"
    for a, b, _ in TRANSITIONS_ALLOWED:
        assert f"{a} -> {b}" in trans_md, f"allowed transition {a}->{b} missing"
    for a, b, _ in TRANSITIONS_FORBIDDEN:
        assert f"{a} -> {b}" in trans_md, f"forbidden transition {a}->{b} missing"


def test_xlsx_generated_and_consistent():
    """docs/*.xlsx 存在且与数据源逐格一致（字段 16 行全列、状态 6 行全列）。"""
    from openpyxl import load_workbook
    wb = load_workbook(DOCS / "membership_field_dictionary.xlsx", read_only=True)
    ws = wb["会籍字段字典"]
    rows = [tuple(r) for r in ws.iter_rows(min_row=2, values_only=True)]
    wb.close()
    assert len(rows) == len(FIELDS) == 16
    for got, want in zip(rows, FIELDS):
        assert tuple(got) == tuple(want), (got, want)
    wb = load_workbook(DOCS / "membership_state_transitions.xlsx", read_only=True)
    ws = wb["状态总表"]
    rows = [tuple(r) for r in ws.iter_rows(min_row=2, values_only=True)]
    wb.close()
    assert len(rows) == len(STATES) == 6
    for i, (got, want) in enumerate(zip(rows, STATES)):
        assert tuple(got) == (i + 1, *want), (got, want)
