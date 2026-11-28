-- SPDX-License-Identifier: AGPL-3.0-only
-- Disposable v4 conservative single-wave admission across this database.
-- Not a host-wide resource manager or process-exit proof.
BEGIN IMMEDIATE;
CREATE UNIQUE INDEX one_unresolved_database_harness
    ON harness_recovery((1)) WHERE state='unresolved';
PRAGMA user_version = 4;
COMMIT;
