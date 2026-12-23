"""Run against a disposable schema with RUN_NAME_DB_TESTS=1 and a local PostgreSQL."""
import asyncio
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.database import engine
from app.services import entity_verification as ev, official_name_library as library

pytestmark = pytest.mark.skipif(os.getenv("RUN_NAME_DB_TESTS") != "1", reason="requires local PostgreSQL")


@pytest.fixture
def projects(monkeypatch):
    assert engine.url.host in ("localhost", "127.0.0.1", "::1")
    schema = "test_names_" + uuid4().hex
    a, b = uuid4(), uuid4()
    with engine.begin() as db:
        db.exec_driver_sql(f"CREATE SCHEMA {schema}")
    isolated = create_engine(engine.url, connect_args={"options": "-c search_path=" + schema})
    try:
        sql = (Path(__file__).parents[1] / "scripts/migrations/0032_official_name_library.sql").read_text()
        sql += (Path(__file__).parents[1] / "scripts/migrations/0033_project_name_candidates.sql").read_text()
        with isolated.begin() as db:
            db.exec_driver_sql("CREATE TABLE projects (id uuid PRIMARY KEY)")
            db.execute(text("INSERT INTO projects VALUES (:a), (:b)"), dict(a=a, b=b))
            for _ in range(2):
                db.exec_driver_sql(sql)
        monkeypatch.setattr(library, "SessionLocal", sessionmaker(isolated))
        yield a, b
    finally:
        isolated.dispose()
        with engine.begin() as db:
            db.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")


def resolve(project, name="Example Agency", domain="gov.hk", target="zh-CN", allow=True):
    return ev._resolve(name, domain, "en-US", target, uuid4(), SimpleNamespace(),
                       "tavily", "deepseek", None, project, allow)


def proof():
    return dict(source_text="Example Agency", target_text="示例机构", source_url="https://gov.hk/",
                evidence="Example Agency 示例机构", verified_at="2026-01-01T00:00:00+00:00")


def test_concurrent_files_and_cross_project_reuse(projects, monkeypatch):
    a, b = projects
    async def slow(*args):
        await asyncio.sleep(.25)
        return proof()
    lookup = AsyncMock(side_effect=slow)
    monkeypatch.setattr(ev, "_lookup", lookup)
    async def run():
        return await asyncio.gather(*(resolve(a) for _ in range(8)))
    results = asyncio.run(run())
    assert [i["origin"] for i in results].count("live") == 1
    assert all(i["status"] == "verified" for i in results)
    ev._cache.clear()
    with library.SessionLocal.begin() as db:
        db.execute(text("DELETE FROM projects WHERE id=:a"), dict(a=a))
    hit = asyncio.run(resolve(b, "EXAMPLE  Agency", allow=False))
    assert hit["origin"] == "library" and hit["source_text"] == "EXAMPLE  Agency"
    assert hit["evidence"] == proof()["evidence"] and lookup.await_count == 1
    asyncio.run(resolve(b, domain="gov.mo"))
    asyncio.run(resolve(b, target="zh-HK"))
    assert lookup.await_count == 3


def test_miss_stays_local_and_new_proof_wins(projects, monkeypatch):
    a, b = projects
    lookup = AsyncMock(side_effect=[None, proof()])
    monkeypatch.setattr(ev, "_lookup", lookup)
    async def run():
        return await asyncio.gather(*(resolve(a) for _ in range(6)))
    assert all(i["status"] == "unverified" for i in asyncio.run(run()))
    assert asyncio.run(resolve(a))["origin"] == "project" and lookup.await_count == 1
    assert asyncio.run(resolve(b))["status"] == "verified"
    assert asyncio.run(resolve(a))["origin"] == "library" and lookup.await_count == 2


def test_retry_and_stale_lease(projects, monkeypatch):
    a, _ = projects
    lookup = AsyncMock(side_effect=[ev.TavilyRateLimited(), proof()])
    monkeypatch.setattr(ev, "_lookup", lookup)
    assert asyncio.run(resolve(a))["status"] == "rate_limited"
    assert asyncio.run(resolve(a))["origin"] == "project"
    with library.SessionLocal.begin() as db:
        db.execute(text("UPDATE project_name_misses SET retry_after=now()-interval '1 second'"))
        db.execute(text("""INSERT INTO official_name_library
            SELECT lookup_key, 'en-US', 'zh-CN', 'gov.hk', NULL, :token, now()-interval '1 second'
            FROM project_name_misses"""), dict(token=uuid4()))
    assert asyncio.run(resolve(a))["status"] == "verified"
    assert lookup.await_count == 2


def test_project_candidate_links_do_not_leak_across_projects(projects, monkeypatch):
    a, b = projects
    candidates = [{"url": "https://gov.hk/test", "title": "Reference"}]
    lookup = AsyncMock(side_effect=[{"status": "unverified", "candidates": candidates}, {"status": "unverified"}])
    monkeypatch.setattr(ev, "_search", lookup)
    asyncio.run(resolve(a))
    assert asyncio.run(resolve(a))["candidates"] == candidates
    assert not asyncio.run(resolve(b)).get("candidates")
    assert lookup.await_count == 2
