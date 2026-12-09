CREATE TABLE management_schema (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    version integer NOT NULL CHECK (version > 0)
);
INSERT INTO management_schema (version) VALUES (1);

CREATE TABLE management_jobs (
    sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    id uuid PRIMARY KEY,
    idempotency_key uuid NOT NULL UNIQUE,
    operation text NOT NULL,
    arguments jsonb NOT NULL,
    state text NOT NULL DEFAULT 'queued'
        CHECK (state IN ('queued', 'running', 'succeeded', 'failed')),
    result jsonb,
    error text,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE management_audit (
    sequence bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_id uuid NOT NULL REFERENCES management_jobs (id),
    operation text NOT NULL,
    principal text NOT NULL CHECK (principal IN ('admin', 'worker')),
    state text NOT NULL CHECK (state IN ('queued', 'running', 'succeeded', 'failed')),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
