"""Share verified public names and coordinate Tavily requests across workers."""
import asyncio
import hashlib
import json
import time
from uuid import uuid4

from sqlalchemy import text

from app.database import SessionLocal


def _claim(params, allow_search):
    # All transactions are short. No pooled connection is held while waiting
    # for another worker, Tavily, the LLM or an official website.
    with SessionLocal.begin() as db:
        row = db.execute(text("""
            SELECT proof, lease_until > now() AS busy
            FROM official_name_library WHERE lookup_key = :key
        """), params).first()
        if row and row.proof:
            return dict(row.proof, origin="library")
        miss = _miss(db, params)
        if miss:
            return miss
        if row and row.busy:
            return None
        if not allow_search:
            return {"status": "rate_limited"}
        claimed = db.execute(text("""
            INSERT INTO official_name_library
                (lookup_key, source_language, target_language, domain, lease_token, lease_until)
            VALUES (:key, :source, :target, :domain, :token, now() + interval '75 seconds')
            ON CONFLICT (lookup_key) DO UPDATE
            SET lease_token = EXCLUDED.lease_token, lease_until = EXCLUDED.lease_until
            WHERE official_name_library.lease_until <= now()
            RETURNING lease_token
        """), params).scalar()
        if not claimed:
            return None
        # Check after obtaining the lease so a concurrently committed miss
        # cannot be overlooked between the initial read and the insert.
        miss = _miss(db, params)
        if miss:
            _release(db, params)
            return miss
        return {"status": "owner"}


def _miss(db, params):
    row = db.execute(text("""
        SELECT status, candidates FROM project_name_misses
        WHERE project_id = :project AND lookup_key = :key
          AND (retry_after IS NULL OR retry_after > now())
    """), params).first()
    return {"status": row.status, "origin": "project", "candidates": row.candidates or []} if row else None


def _release(db, params):
    return db.execute(text("""
        DELETE FROM official_name_library WHERE lookup_key = :key AND lease_token = :token
    """), params).rowcount


def _finish(params, result):
    with SessionLocal.begin() as db:
        if result["status"] == "verified":
            db.execute(text("""
                UPDATE official_name_library
                SET proof = CAST(:proof AS jsonb), lease_token = NULL, lease_until = NULL
                WHERE lookup_key = :key AND lease_token = :token
            """), dict(params, proof=json.dumps(result)))
        elif _release(db, params) and result["status"] != "canceled":
            db.execute(text("""
                INSERT INTO project_name_misses (project_id, lookup_key, status, candidates, retry_after)
                VALUES (:project, :key, :status, CAST(:candidates AS jsonb),
                        CASE WHEN :status <> 'unverified' THEN now() + interval '2 minutes' END)
                ON CONFLICT (project_id, lookup_key) DO UPDATE
                SET status = EXCLUDED.status, candidates = EXCLUDED.candidates, retry_after = EXCLUDED.retry_after
            """), dict(params, status=result["status"], candidates=json.dumps(result.get("candidates", []))))


async def resolve(project_id, source, target, domain, normalized_name, lookup, allow_search=True):
    identity = [source.lower(), target.lower(), domain, normalized_name]
    params = dict(project=project_id, source=source, target=target, domain=domain,
                  key=hashlib.sha256(json.dumps(identity).encode()).hexdigest(), token=uuid4())
    deadline = time.monotonic() + 80
    delay = 0.2
    while True:
        claim = await asyncio.to_thread(_claim, params, allow_search)
        if claim:
            break
        if time.monotonic() >= deadline:
            return {"status": "failed"}
        await asyncio.sleep(delay)
        delay = min(delay * 1.5, 1.5)
    if claim["status"] != "owner":
        return claim
    try:
        result = await lookup()
    except asyncio.CancelledError:
        await asyncio.to_thread(_finish, params, {"status": "canceled"})
        raise
    await asyncio.to_thread(_finish, params, result)
    return dict(result, origin="live")
