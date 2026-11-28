-- SPDX-License-Identifier: AGPL-3.0-only
-- Disposable v5: fixed database-wide wave budget, full token ceilings
-- irrevocably charged on admission. Not a production migration.
BEGIN IMMEDIATE;
DROP INDEX one_unresolved_database_harness;
CREATE TABLE harness_budget_config (
    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
    ram INTEGER NOT NULL CHECK(ram BETWEEN 1 AND 1048576),
    vram INTEGER NOT NULL CHECK(vram BETWEEN 0 AND 1048576),
    generated INTEGER NOT NULL CHECK(generated BETWEEN 1 AND 1048576),
    prompt INTEGER NOT NULL CHECK(prompt BETWEEN 1 AND 1048576),
    workers INTEGER NOT NULL CHECK(workers BETWEEN 1 AND 10)
) STRICT;
CREATE TABLE harness_budget_claim (
    session_id BLOB NOT NULL,
    attempt BLOB NOT NULL,
    ram INTEGER NOT NULL CHECK(ram BETWEEN 1 AND 1048576),
    vram INTEGER NOT NULL CHECK(vram BETWEEN 0 AND 1048576),
    generated INTEGER NOT NULL CHECK(generated BETWEEN 1 AND 1048576),
    prompt INTEGER NOT NULL CHECK(prompt BETWEEN 1 AND 1048576),
    workers INTEGER NOT NULL CHECK(workers BETWEEN 1 AND 10),
    PRIMARY KEY(session_id,attempt),
    FOREIGN KEY(session_id,attempt) REFERENCES harness_wave_replay(session_id,attempt)
        DEFERRABLE INITIALLY DEFERRED
) STRICT;
CREATE VIEW harness_budget_totals AS
SELECT
    COALESCE(sum(CASE WHEN r.state='drained' THEN 0 ELSE b.ram END),0) AS ram,
    COALESCE(sum(CASE WHEN r.state='drained' THEN 0 ELSE b.vram END),0) AS vram,
    COALESCE(sum(b.generated),0) AS generated,
    COALESCE(sum(b.prompt),0) AS prompt,
    COALESCE(sum(CASE WHEN r.state='drained' THEN 0 ELSE b.workers END),0) AS workers
FROM harness_budget_claim b LEFT JOIN harness_recovery r
ON r.session_id=b.session_id AND r.attempt=b.attempt;
CREATE TRIGGER harness_budget_config_insert BEFORE INSERT ON harness_budget_config
WHEN EXISTS(SELECT 1 FROM harness_budget_config)
BEGIN SELECT RAISE(ABORT,'immutable budget config'); END;
CREATE TRIGGER harness_budget_config_update BEFORE UPDATE ON harness_budget_config
BEGIN SELECT RAISE(ABORT,'immutable budget config'); END;
CREATE TRIGGER harness_budget_config_delete BEFORE DELETE ON harness_budget_config
BEGIN SELECT RAISE(ABORT,'immutable budget config'); END;
CREATE TRIGGER harness_budget_claim_insert BEFORE INSERT ON harness_budget_claim
WHEN EXISTS(SELECT 1 FROM harness_budget_claim
    WHERE session_id=NEW.session_id AND attempt=NEW.attempt)
OR EXISTS(SELECT 1 FROM harness_wave_replay
    WHERE session_id=NEW.session_id AND attempt=NEW.attempt)
OR (SELECT count(*) FROM harness_budget_claim)>=1024
OR NOT EXISTS(
    SELECT 1 FROM harness_budget_config c CROSS JOIN harness_budget_totals t
    WHERE t.ram+NEW.ram<=c.ram AND t.vram+NEW.vram<=c.vram
    AND t.generated+NEW.generated<=c.generated AND t.prompt+NEW.prompt<=c.prompt
    AND t.workers+NEW.workers<=c.workers
)
BEGIN SELECT RAISE(ABORT,'budget exhausted or replay'); END;
CREATE TRIGGER harness_budget_claim_update BEFORE UPDATE ON harness_budget_claim
BEGIN SELECT RAISE(ABORT,'immutable budget claim'); END;
CREATE TRIGGER harness_budget_claim_delete BEFORE DELETE ON harness_budget_claim
BEGIN SELECT RAISE(ABORT,'immutable budget claim'); END;
CREATE TRIGGER harness_budget_wave_insert BEFORE INSERT ON harness_wave_replay
WHEN NOT EXISTS(
    SELECT 1 FROM harness_budget_claim b WHERE b.session_id=NEW.session_id
    AND b.attempt=NEW.attempt AND b.workers=NEW.peer_count
)
BEGIN SELECT RAISE(ABORT,'missing exact budget claim'); END;
PRAGMA user_version = 5;
COMMIT;
