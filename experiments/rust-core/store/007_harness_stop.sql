-- SPDX-License-Identifier: AGPL-3.0-only
-- Disposable v7: one-way owner stop. Cleanup is still permitted.
BEGIN IMMEDIATE;
CREATE TABLE harness_owner_stop (
    singleton INTEGER PRIMARY KEY CHECK(singleton=1)
) STRICT;
CREATE TRIGGER harness_owner_stop_update BEFORE UPDATE ON harness_owner_stop
BEGIN SELECT RAISE(ABORT,'immutable stop'); END;
CREATE TRIGGER harness_owner_stop_delete BEFORE DELETE ON harness_owner_stop
BEGIN SELECT RAISE(ABORT,'immutable stop'); END;
CREATE TRIGGER harness_owner_stop_insert BEFORE INSERT ON harness_owner_stop
WHEN EXISTS(SELECT 1 FROM harness_owner_stop)
BEGIN SELECT RAISE(ABORT,'immutable stop'); END;
CREATE TRIGGER harness_stopped_policy_claim BEFORE INSERT ON harness_policy_claim
WHEN EXISTS(SELECT 1 FROM harness_owner_stop)
BEGIN SELECT RAISE(ABORT,'owner stopped'); END;
CREATE TRIGGER harness_stopped_budget_claim BEFORE INSERT ON harness_budget_claim
WHEN EXISTS(SELECT 1 FROM harness_owner_stop)
BEGIN SELECT RAISE(ABORT,'owner stopped'); END;
CREATE TRIGGER harness_stopped_wave BEFORE INSERT ON harness_wave_replay
WHEN EXISTS(SELECT 1 FROM harness_owner_stop)
BEGIN SELECT RAISE(ABORT,'owner stopped'); END;
CREATE TRIGGER harness_stopped_epoch BEFORE INSERT ON harness_policy_epoch
WHEN EXISTS(SELECT 1 FROM harness_owner_stop)
BEGIN SELECT RAISE(ABORT,'owner stopped'); END;
PRAGMA user_version=7;
COMMIT;
