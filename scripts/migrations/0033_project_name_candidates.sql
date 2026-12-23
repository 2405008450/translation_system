-- Reference links only. Never promote unverified candidates to the shared library.
ALTER TABLE project_name_misses ADD COLUMN IF NOT EXISTS candidates jsonb;
