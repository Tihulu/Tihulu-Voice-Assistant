-- SPDX-License-Identifier: AGPL-3.0-only
-- Disposable v6: durable admission policy, not live revocation or authority.
-- Created atomically with v5 on empty v4 harness history. No v5 data import.
BEGIN IMMEDIATE;
CREATE TABLE harness_policy_epoch (
    generation INTEGER PRIMARY KEY CHECK(generation>0),
    local_only INTEGER NOT NULL CHECK(local_only IN (0,1)),
    UNIQUE(generation,local_only)
) STRICT;
INSERT INTO harness_policy_epoch VALUES(1,1);
CREATE TABLE harness_policy_claim (
    session_id BLOB NOT NULL,
    attempt BLOB NOT NULL,
    generation INTEGER NOT NULL,
    local_only INTEGER NOT NULL,
    PRIMARY KEY(session_id,attempt),
    FOREIGN KEY(session_id,attempt) REFERENCES harness_budget_claim(session_id,attempt)
        DEFERRABLE INITIALLY DEFERRED,
    FOREIGN KEY(generation,local_only) REFERENCES harness_policy_epoch(generation,local_only)
) STRICT;
CREATE TRIGGER harness_policy_epoch_insert BEFORE INSERT ON harness_policy_epoch
WHEN NEW.generation<=(SELECT max(generation) FROM harness_policy_epoch)
OR (SELECT count(*) FROM harness_policy_epoch)>=1024
OR EXISTS(SELECT 1 FROM harness_recovery WHERE state='unresolved')
OR EXISTS(SELECT 1 FROM harness_policy_claim p LEFT JOIN harness_recovery r
    ON r.session_id=p.session_id AND r.attempt=p.attempt
    WHERE r.state IS NULL OR r.state<>'drained')
BEGIN SELECT RAISE(ABORT,'policy epoch refused'); END;
CREATE TRIGGER harness_policy_epoch_update BEFORE UPDATE ON harness_policy_epoch
BEGIN SELECT RAISE(ABORT,'immutable policy epoch'); END;
CREATE TRIGGER harness_policy_epoch_delete BEFORE DELETE ON harness_policy_epoch
BEGIN SELECT RAISE(ABORT,'immutable policy epoch'); END;
CREATE TRIGGER harness_policy_claim_insert BEFORE INSERT ON harness_policy_claim
WHEN EXISTS(SELECT 1 FROM harness_policy_claim WHERE session_id=NEW.session_id AND attempt=NEW.attempt)
OR EXISTS(SELECT 1 FROM harness_budget_claim WHERE session_id=NEW.session_id AND attempt=NEW.attempt)
OR NOT EXISTS(SELECT 1 FROM harness_policy_epoch e
    WHERE e.generation=(SELECT max(generation) FROM harness_policy_epoch)
    AND e.generation=NEW.generation AND e.local_only=NEW.local_only)
BEGIN SELECT RAISE(ABORT,'policy claim refused'); END;
CREATE TRIGGER harness_policy_claim_update BEFORE UPDATE ON harness_policy_claim
BEGIN SELECT RAISE(ABORT,'immutable policy claim'); END;
CREATE TRIGGER harness_policy_claim_delete BEFORE DELETE ON harness_policy_claim
BEGIN SELECT RAISE(ABORT,'immutable policy claim'); END;
CREATE TRIGGER harness_policy_budget_insert BEFORE INSERT ON harness_budget_claim
WHEN NOT EXISTS(SELECT 1 FROM harness_policy_claim p JOIN harness_policy_epoch e
    ON p.generation=e.generation AND p.local_only=e.local_only
    WHERE p.session_id=NEW.session_id AND p.attempt=NEW.attempt
    AND e.generation=(SELECT max(generation) FROM harness_policy_epoch))
BEGIN SELECT RAISE(ABORT,'missing exact policy claim'); END;
CREATE TRIGGER harness_policy_wave_insert BEFORE INSERT ON harness_wave_replay
WHEN NOT EXISTS(SELECT 1 FROM harness_policy_claim p JOIN harness_policy_epoch e
    ON p.generation=e.generation AND p.local_only=e.local_only
    WHERE p.session_id=NEW.session_id AND p.attempt=NEW.attempt
    AND e.generation=(SELECT max(generation) FROM harness_policy_epoch))
BEGIN SELECT RAISE(ABORT,'missing current wave policy'); END;
PRAGMA user_version=6;
COMMIT;
