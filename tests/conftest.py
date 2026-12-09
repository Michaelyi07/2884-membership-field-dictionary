# -*- coding: utf-8 -*-
"""conftest — 在验收环境（PostgreSQL 16）上搭 fixture 库。

fixture 库 tenancy_2884_dict 由仓库 sql/01_schema.sql + sql/02_seed.sql 真实初始化，
管理连接串可用环境变量 TENANCY_TEST_ADMIN_URL 覆盖（连接串只从环境变量读取），
缺省值见 admin_url()。
"""
from __future__ import annotations

import os
from pathlib import Path

import psycopg
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SQL_SCHEMA = REPO_ROOT / "sql" / "01_schema.sql"
SQL_SEED = REPO_ROOT / "sql" / "02_seed.sql"
FIXTURE_DB = "tenancy_2884_dict"


def admin_url() -> str:
    return os.environ.get(
        "TENANCY_TEST_ADMIN_URL", "postgresql://postgres@127.0.0.1:5433/postgres"
    )


def fixture_url() -> str:
    """fixture 库连接串从管理连接串派生（同一主机，库名替换），支持环境变量覆盖。"""
    base = admin_url().rsplit("/", 1)[0]
    return f"{base}/{FIXTURE_DB}"


@pytest.fixture(scope="session")
def db_url() -> str:
    with psycopg.connect(admin_url(), autocommit=True) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{FIXTURE_DB}"')
        conn.execute(f'CREATE DATABASE "{FIXTURE_DB}"')
    url = fixture_url()
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(SQL_SCHEMA.read_text(encoding="utf-8"))
        conn.execute(SQL_SEED.read_text(encoding="utf-8"))
    return url


@pytest.fixture()
def conn(db_url):
    with psycopg.connect(db_url) as c:
        yield c
