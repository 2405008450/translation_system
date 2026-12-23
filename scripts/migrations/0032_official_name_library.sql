-- One global verified record or short-lived lookup lease per language pair,
-- official domain and normalized public name. Never store document content.
CREATE TABLE IF NOT EXISTS official_name_library (
    lookup_key text PRIMARY KEY,
    source_language text NOT NULL,
    target_language text NOT NULL,
    domain text NOT NULL,
    proof jsonb,
    lease_token uuid,
    lease_until timestamptz,
    CHECK ((proof IS NULL AND lease_token IS NOT NULL AND lease_until IS NOT NULL)
        OR (proof IS NOT NULL AND proof->>'status' = 'verified'
            AND lease_token IS NULL AND lease_until IS NULL))
);

-- Keep inconclusive results local to the project. A global proof takes precedence.
CREATE TABLE IF NOT EXISTS project_name_misses (
    project_id uuid NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    lookup_key text NOT NULL,
    status text NOT NULL CHECK (status IN ('unverified', 'failed', 'rate_limited')),
    retry_after timestamptz,
    PRIMARY KEY (project_id, lookup_key)
);
