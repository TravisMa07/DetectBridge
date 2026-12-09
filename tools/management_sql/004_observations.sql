CREATE TABLE management_archive_observations (
    slot bigint PRIMARY KEY,
    observed_at bigint NOT NULL,
    sample jsonb
);
UPDATE management_schema SET version = 4 WHERE singleton;
