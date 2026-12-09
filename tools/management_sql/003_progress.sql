ALTER TABLE management_jobs
    ADD COLUMN progress jsonb,
    ADD COLUMN replay_checkpoint jsonb,
    ADD COLUMN dispatch_order bigint,
    ADD COLUMN available_at timestamptz;
ALTER TABLE management_audit ADD COLUMN progress jsonb;

CREATE SEQUENCE management_dispatch_order OWNED BY management_jobs.dispatch_order;
UPDATE management_jobs SET dispatch_order = sequence;
SELECT setval('management_dispatch_order', COALESCE(MAX(sequence), 1), COUNT(*) > 0)
    FROM management_jobs;
ALTER TABLE management_jobs
    ALTER COLUMN dispatch_order SET DEFAULT nextval('management_dispatch_order'),
    ALTER COLUMN dispatch_order SET NOT NULL;
DROP INDEX management_unfinished;
CREATE INDEX management_unfinished ON management_jobs(dispatch_order)
    WHERE state IN ('queued', 'running');

CREATE TABLE management_worker_config (
    operation_group text PRIMARY KEY CHECK (operation_group IN ('activation', 'replay')),
    digest text NOT NULL CHECK (digest ~ '^[0-9a-f]{64}$')
);
UPDATE management_schema SET version = 3 WHERE singleton;
