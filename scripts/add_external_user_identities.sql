-- 创建外部系统用户身份映射表（供 xinshi_system SSO 免登与身份对齐使用）
-- 仅新建独立表，不修改现有 users 表结构。

CREATE TABLE IF NOT EXISTS external_user_identities (
    id UUID PRIMARY KEY DEFAULT (
        lpad(to_hex(floor(random() * 4294967296)::bigint), 8, '0') || '-' ||
        lpad(to_hex(floor(random() * 65536)::int), 4, '0') || '-' ||
        '4' || substr(lpad(to_hex(floor(random() * 4096)::int), 3, '0'), 1, 3) || '-' ||
        substr('89ab', floor(random() * 4)::int + 1, 1) ||
        substr(lpad(to_hex(floor(random() * 4096)::int), 3, '0'), 1, 3) || '-' ||
        lpad(to_hex(floor(random() * 281474976710656)::bigint), 12, '0')
    )::uuid,
    provider VARCHAR(40) NOT NULL DEFAULT 'xinshi_system',
    external_user_id VARCHAR(128) NOT NULL,
    external_username VARCHAR(120) NOT NULL DEFAULT '',
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_external_user_identities_provider_ext_id UNIQUE (provider, external_user_id)
);

CREATE INDEX IF NOT EXISTS ix_external_user_identities_user_id
    ON external_user_identities (user_id);
