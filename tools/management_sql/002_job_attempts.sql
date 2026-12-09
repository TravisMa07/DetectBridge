ALTER TABLE management_jobs
    ADD COLUMN attempts bigint NOT NULL DEFAULT 0 CHECK (attempts >= 0);
CREATE INDEX management_unfinished ON management_jobs (sequence)
    WHERE state IN ('queued', 'running');
UPDATE management_schema SET version = 2 WHERE singleton;

CREATE TABLE management_candidate_store (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    store_id uuid NOT NULL
);
