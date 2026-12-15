from __future__ import annotations

import hashlib
import logging
import secrets
import threading
import time
from typing import Any

from fastapi import HTTPException, status
from jose import JWTError, jwt
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth import (
    ADMIN_ROLE,
    INTERNAL_TRANSLATOR_TYPE,
    USER_ROLE,
    build_auth_response,
    get_user_by_username,
    hash_password,
    normalize_user_nickname,
    require_users_table,
)
from app.config import get_settings
from app.models import ExternalUserIdentity, User

try:
    from redis import Redis
    from redis.exceptions import RedisError
except ModuleNotFoundError:  # pragma: no cover
    Redis = None

    class RedisError(RuntimeError):
        pass


logger = logging.getLogger(__name__)

XINSHI_SSO_PROVIDER = "xinshi_system"
XINSHI_SSO_ISSUER = "xinshi-system"
XINSHI_SSO_AUDIENCE = "ai-translation-sso"
MAX_USERNAME_LENGTH = 50
MAX_NICKNAME_LENGTH = 50

_replay_lock = threading.Lock()
_memory_consumed_jtis: dict[str, float] = {}
_redis_client: Any | None = None
_redis_init_attempted = False


def _get_redis_client():
    global _redis_client, _redis_init_attempted
    if _redis_init_attempted:
        return _redis_client
    _redis_init_attempted = True
    settings = get_settings()
    redis_url = (getattr(settings, "redis_url", None) or "").strip()
    if not redis_url or Redis is None:
        return None
    try:
        client = Redis.from_url(
            redis_url,
            decode_responses=True,
            socket_connect_timeout=0.3,
            socket_timeout=0.5,
            retry_on_timeout=False,
        )
        client.ping()
        _redis_client = client
    except RedisError as exc:
        logger.warning("SSO replay protection Redis unavailable, falling back to memory: %s", exc)
        _redis_client = None
    return _redis_client


def reset_sso_replay_cache() -> None:
    """仅供测试重置内存防重放缓存。"""
    with _replay_lock:
        _memory_consumed_jtis.clear()


def _consume_jti(jti: str, ttl_seconds: int) -> bool:
    """原子消费一次 jti；返回 True 表示首次消费成功，False 表示已被使用（重放）。"""
    safe_ttl = max(int(ttl_seconds), 10)
    redis_client = _get_redis_client()
    if redis_client is not None:
        try:
            created = redis_client.set(f"sso:jti:{XINSHI_SSO_PROVIDER}:{jti}", "1", nx=True, ex=safe_ttl)
            return bool(created)
        except RedisError as exc:
            logger.warning("SSO Redis replay check failed, falling back to memory: %s", exc)

    now = time.monotonic()
    with _replay_lock:
        expired_keys = [key for key, deadline in _memory_consumed_jtis.items() if deadline <= now]
        for key in expired_keys:
            _memory_consumed_jtis.pop(key, None)
        if jti in _memory_consumed_jtis:
            return False
        _memory_consumed_jtis[jti] = now + safe_ttl
        return True


def _require_external_identity_table(db: Session) -> None:
    try:
        bind = db.get_bind()
        if not inspect(bind).has_table(ExternalUserIdentity.__tablename__):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="external_user_identities 表不存在，请先执行 scripts/add_external_user_identities.sql。",
            )
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"无法检查 external_user_identities 表状态：{exc}",
        ) from exc


def _build_unique_username(db: Session, raw_username: str, external_user_id: str) -> str:
    cleaned = raw_username.strip() or f"user_{external_user_id[:8]}"
    if len(cleaned) <= MAX_USERNAME_LENGTH and get_user_by_username(db, cleaned) is None:
        return cleaned

    digest = hashlib.sha256(f"{XINSHI_SSO_PROVIDER}:{external_user_id}".encode("utf-8")).hexdigest()
    for suffix_len in (8, 12, 16):
        suffix = f"_{digest[:suffix_len]}"
        prefix = cleaned[: MAX_USERNAME_LENGTH - len(suffix)]
        candidate = f"{prefix}{suffix}"
        if get_user_by_username(db, candidate) is None:
            return candidate
    return f"xs_{digest[:20]}"


def _trim_nickname(full_name: str | None, fallback_username: str) -> str:
    normalized = normalize_user_nickname(full_name, fallback_username)
    return normalized[:MAX_NICKNAME_LENGTH]


def _decode_and_validate_ticket(ticket: str) -> dict[str, Any]:
    settings = get_settings()
    secret = (settings.xinshi_sso_secret or "").strip()
    if not settings.xinshi_sso_enabled or not secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI 翻译平台尚未启用管理系统单点登录（SSO）。",
        )

    try:
        payload = jwt.decode(
            ticket,
            secret,
            algorithms=["HS256"],
            audience=XINSHI_SSO_AUDIENCE,
            issuer=XINSHI_SSO_ISSUER,
            options={"require_exp": True, "require_iat": True, "require_sub": True},
        )
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="登录凭据无效或已过期，请重新从管理系统进入。",
        ) from exc

    jti = str(payload.get("jti") or "").strip()
    sub = str(payload.get("sub") or "").strip()
    username = str(payload.get("username") or "").strip()
    iat = payload.get("iat")
    exp = payload.get("exp")
    if not jti or not sub or not username or not isinstance(iat, (int, float)) or not isinstance(exp, (int, float)):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="登录凭据缺少必要身份字段。",
        )

    ttl = int(exp - iat)
    if ttl <= 0 or ttl > settings.xinshi_sso_max_ttl_seconds:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="登录凭据有效期超出安全限制。",
        )

    remaining_ttl = max(int(exp - time.time()), 10)
    if not _consume_jti(jti, remaining_ttl):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="登录凭据已被使用或已失效，请重新从管理系统进入。",
        )

    return payload


def _resolve_or_provision_user(db: Session, payload: dict[str, Any]) -> User:
    external_user_id = str(payload["sub"]).strip()
    external_username = str(payload["username"]).strip()
    full_name = str(payload.get("full_name") or "").strip() or None
    is_admin = bool(payload.get("is_admin", False))

    identity = (
        db.query(ExternalUserIdentity)
        .filter(
            ExternalUserIdentity.provider == XINSHI_SSO_PROVIDER,
            ExternalUserIdentity.external_user_id == external_user_id,
        )
        .first()
    )
    if identity is not None and identity.user is not None:
        user = identity.user
        changed = False
        if identity.external_username != external_username[:120]:
            identity.external_username = external_username[:120]
            changed = True
        if full_name and (user.nickname or "").strip() in {"", user.username}:
            user.nickname = _trim_nickname(full_name, user.username)
            changed = True
        if changed:
            db.commit()
            db.refresh(user)
        return user

    # 未绑定时优先尝试按存量同名 username 自动关联（保留原角色不覆盖）
    if len(external_username) <= MAX_USERNAME_LENGTH:
        existing_user = get_user_by_username(db, external_username)
        if existing_user is not None:
            bound_other = (
                db.query(ExternalUserIdentity)
                .filter(
                    ExternalUserIdentity.provider == XINSHI_SSO_PROVIDER,
                    ExternalUserIdentity.user_id == existing_user.id,
                )
                .first()
            )
            if bound_other is None:
                db.add(
                    ExternalUserIdentity(
                        provider=XINSHI_SSO_PROVIDER,
                        external_user_id=external_user_id,
                        external_username=external_username[:120],
                        user_id=existing_user.id,
                    )
                )
                if full_name and (existing_user.nickname or "").strip() in {"", existing_user.username}:
                    existing_user.nickname = _trim_nickname(full_name, existing_user.username)
                try:
                    db.commit()
                    db.refresh(existing_user)
                    return existing_user
                except IntegrityError:
                    db.rollback()
                    retry = (
                        db.query(ExternalUserIdentity)
                        .filter(
                            ExternalUserIdentity.provider == XINSHI_SSO_PROVIDER,
                            ExternalUserIdentity.external_user_id == external_user_id,
                        )
                        .first()
                    )
                    if retry is not None and retry.user is not None:
                        return retry.user

    # 平台无该账号（或同名账号已被其他外部身份占用）→ 自动创建内部账号并绑定
    new_username = _build_unique_username(db, external_username, external_user_id)
    target_role = ADMIN_ROLE if is_admin else USER_ROLE
    new_user = User(
        username=new_username,
        nickname=_trim_nickname(full_name, new_username),
        hashed_password=hash_password(secrets.token_urlsafe(32)),
        role=target_role,
        translator_type=INTERNAL_TRANSLATOR_TYPE,
        is_active=True,
    )
    try:
        db.add(new_user)
        db.flush()
        db.add(
            ExternalUserIdentity(
                provider=XINSHI_SSO_PROVIDER,
                external_user_id=external_user_id,
                external_username=external_username[:120],
                user_id=new_user.id,
            )
        )
        db.commit()
        db.refresh(new_user)
        return new_user
    except IntegrityError:
        db.rollback()
        for _ in range(3):
            retry = (
                db.query(ExternalUserIdentity)
                .filter(
                    ExternalUserIdentity.provider == XINSHI_SSO_PROVIDER,
                    ExternalUserIdentity.external_user_id == external_user_id,
                )
                .first()
            )
            if retry is not None and retry.user is not None:
                return retry.user
            time.sleep(0.05)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="单点登录账号同步冲突，请重试。",
        )


def exchange_xinshi_sso_ticket(db: Session, ticket: str) -> dict[str, Any]:
    require_users_table()
    _require_external_identity_table(db)
    payload = _decode_and_validate_ticket(ticket)
    user = _resolve_or_provision_user(db, payload)
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="当前账号在 AI 翻译平台已被停用，请联系管理员。",
        )
    return build_auth_response(user)
