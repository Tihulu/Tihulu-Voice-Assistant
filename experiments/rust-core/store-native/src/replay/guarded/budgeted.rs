// SPDX-License-Identifier: AGPL-3.0-only
//! Disposable v7 budget, policy and stop contract. All admitted token ceilings are burned,
//! even after drain. No measured refund, actual process proof or activation.
use super::{check_guard, peers_for, GuardedReplayStore, Peer, Unresolved};
use crate::replay::{
    check_integrity, check_replay, insert_wave, validate_wave, Digest, ReplayStore,
};
use crate::{configure, schema_rows, version, Error, Id, Store};
use jarvis_core::budget::Amount;
use jarvis_core::harness_wave::PolicyStamp;
use rusqlite::{params, Connection, TransactionBehavior};

const MIGRATION: &str = include_str!("../../../../store/005_harness_budget.sql");
const POLICY_MIGRATION: &str = include_str!("../../../../store/006_harness_policy.sql");
const STOP_MIGRATION: &str = include_str!("../../../../store/007_harness_stop.sql");
const VERSION: i64 = 7;
const MAX_DIM: u64 = 1_048_576;
const DEFAULT_POLICY: PolicyStamp = PolicyStamp {
    generation: 1,
    local_only: true,
};

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Budget {
    pub amount: Amount,
    pub workers: u64,
}

impl Budget {
    pub(crate) fn valid(self) -> bool {
        self.amount.ram > 0
            && self.amount.generated > 0
            && self.amount.prompt > 0
            && [
                self.amount.ram,
                self.amount.vram,
                self.amount.generated,
                self.amount.prompt,
            ]
            .into_iter()
            .all(|n| n <= MAX_DIM)
            && (1..=10).contains(&self.workers)
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Usage {
    pub capacity: Budget,
    /// Memory/workers are unresolved; tokens are lifetime admitted ceilings.
    pub held_and_charged: Budget,
}

/// Owner-only discovery of unresolved reservations, never exit evidence.
#[derive(Debug, Eq, PartialEq)]
pub struct Pending {
    pub project: Id,
    pub session: Id,
    pub unresolved: Unresolved,
    pub demand: Budget,
    pub policy: PolicyStamp,
}

/// Owner inspection only; even an empty pending list is not authorization.
#[derive(Debug, Eq, PartialEq)]
pub struct RecoveryView {
    pub usage: Usage,
    pub policy: PolicyStamp,
    pub durable_stopped: bool,
    pub pending: Vec<Pending>,
}

/// A recorded admission is not evidence of an accepted task artifact.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum AttemptState {
    Unresolved,
    Drained,
}

#[derive(Debug, Eq, PartialEq)]
pub struct CoordinationAttempt {
    pub revision: Digest,
    pub task: u16,
    pub attempt: Digest,
    pub peers: Vec<Peer>,
    pub demand: Budget,
    pub policy: PolicyStamp,
    pub state: AttemptState,
}

pub struct BudgetStore {
    guarded: GuardedReplayStore,
}

fn sql_int(value: u64) -> Result<i64, Error> {
    i64::try_from(value).map_err(|_| Error::Invalid)
}

fn read_budget(db: &Connection, query: &str) -> Result<Budget, Error> {
    Ok(db.query_row(query, [], |r| {
        Ok(Budget {
            amount: Amount {
                ram: u64::from(r.get::<_, u32>(0)?),
                vram: u64::from(r.get::<_, u32>(1)?),
                generated: u64::from(r.get::<_, u32>(2)?),
                prompt: u64::from(r.get::<_, u32>(3)?),
            },
            workers: u64::from(r.get::<_, u32>(4)?),
        })
    })?)
}

fn usage(db: &Connection) -> Result<Usage, Error> {
    let capacity = read_budget(
        db,
        "SELECT ram,vram,generated,prompt,workers FROM harness_budget_config",
    )?;
    let held_and_charged = read_budget(
        db,
        "SELECT ram,vram,generated,prompt,workers FROM harness_budget_totals",
    )?;
    let a = held_and_charged.amount;
    let b = capacity.amount;
    if !capacity.valid()
        || a.ram > b.ram
        || a.vram > b.vram
        || a.generated > b.generated
        || a.prompt > b.prompt
        || held_and_charged.workers > capacity.workers
    {
        return Err(Error::Schema);
    }
    Ok(Usage {
        capacity,
        held_and_charged,
    })
}

fn read_policy(db: &Connection) -> Result<PolicyStamp, Error> {
    let (generation, local_only): (i64, bool) = db.query_row(
        "SELECT generation,local_only FROM harness_policy_epoch ORDER BY generation DESC LIMIT 1",
        [],
        |r| Ok((r.get(0)?, r.get(1)?)),
    )?;
    let generation = u64::try_from(generation).map_err(|_| Error::Schema)?;
    if generation == 0 {
        return Err(Error::Schema);
    }
    Ok(PolicyStamp {
        generation,
        local_only,
    })
}

fn read_stop(db: &Connection) -> Result<bool, Error> {
    Ok(
        db.query_row("SELECT EXISTS(SELECT 1 FROM harness_owner_stop)", [], |r| {
            r.get(0)
        })?,
    )
}

fn reference_v4() -> Result<GuardedReplayStore, Error> {
    let v1 = Store::initialize(Connection::open_in_memory()?)?;
    let v2 = ReplayStore::upgrade_fixture(v1.db)?;
    let v3 = GuardedReplayStore::upgrade_fixture(v2.db)?;
    GuardedReplayStore::upgrade_serial_fixture(v3.store.db)
}

fn read_pending(db: &Connection) -> Result<Vec<Pending>, Error> {
    let mut result = Vec::new();
    {
        let mut stmt = db.prepare(
            "SELECT w.project_id,b.session_id,b.attempt,
                    b.ram,b.vram,b.generated,b.prompt,b.workers,p.generation,p.local_only
             FROM harness_budget_claim b JOIN harness_policy_claim p
             ON b.session_id=p.session_id AND b.attempt=p.attempt
             JOIN harness_wave_replay w
             ON w.session_id=b.session_id AND w.attempt=b.attempt
             JOIN harness_recovery r
             ON r.session_id=b.session_id AND r.attempt=b.attempt
             WHERE r.state='unresolved' ORDER BY b.session_id,b.attempt LIMIT 11",
        )?;
        let mut rows = stmt.query([])?;
        while let Some(row) = rows.next()? {
            let project: Id = row.get(0)?;
            let session: Id = row.get(1)?;
            let attempt: Digest = row.get(2)?;
            let demand = Budget {
                amount: Amount {
                    ram: u64::from(row.get::<_, u32>(3)?),
                    vram: u64::from(row.get::<_, u32>(4)?),
                    generated: u64::from(row.get::<_, u32>(5)?),
                    prompt: u64::from(row.get::<_, u32>(6)?),
                },
                workers: u64::from(row.get::<_, u32>(7)?),
            };
            let peers = peers_for(db, session, attempt)?;
            if !demand.valid() || peers.len() as u64 != demand.workers {
                return Err(Error::Schema);
            }
            result.push(Pending {
                project,
                session,
                unresolved: Unresolved { attempt, peers },
                demand,
                policy: PolicyStamp {
                    generation: u64::try_from(row.get::<_, i64>(8)?).map_err(|_| Error::Schema)?,
                    local_only: row.get(9)?,
                },
            });
        }
    }
    if result.len() > 10 {
        return Err(Error::Schema);
    }
    Ok(result)
}

impl BudgetStore {
    /// No previous harness history: old fixtures did not record token
    /// ceilings. Never silently reset those unknown charges.
    pub fn upgrade_fixture(mut db: Connection, capacity: Budget) -> Result<Self, Error> {
        if !capacity.valid() {
            return Err(Error::Invalid);
        }
        configure(&db)?;
        let expected = reference_v4()?;
        let tx = db.transaction_with_behavior(TransactionBehavior::Immediate)?;
        if version(&tx)? != 4 || schema_rows(&tx)? != schema_rows(&expected.store.db)? {
            return Err(Error::Schema);
        }
        check_integrity(&tx)?;
        check_replay(&tx)?;
        check_guard(&tx)?;
        let busy: bool = tx.query_row(
            "SELECT EXISTS(SELECT 1 FROM harness_wave_replay
             UNION ALL SELECT 1 FROM turns WHERE state IN ('pending','cancelled'))",
            [],
            |r| r.get(0),
        )?;
        if busy {
            return Err(Error::Busy);
        }
        let body = MIGRATION
            .split_once("BEGIN IMMEDIATE;\n")
            .and_then(|(_, body)| body.strip_suffix("COMMIT;\n"))
            .ok_or(Error::Schema)?;
        tx.execute_batch(body)?;
        let a = capacity.amount;
        tx.execute(
            "INSERT INTO harness_budget_config VALUES (1,?1,?2,?3,?4,?5)",
            params![
                sql_int(a.ram)?,
                sql_int(a.vram)?,
                sql_int(a.generated)?,
                sql_int(a.prompt)?,
                sql_int(capacity.workers)?
            ],
        )?;
        let body = POLICY_MIGRATION
            .split_once("BEGIN IMMEDIATE;\n")
            .and_then(|(_, body)| body.strip_suffix("COMMIT;\n"))
            .ok_or(Error::Schema)?;
        tx.execute_batch(body)?;
        let body = STOP_MIGRATION
            .split_once("BEGIN IMMEDIATE;\n")
            .and_then(|(_, body)| body.strip_suffix("COMMIT;\n"))
            .ok_or(Error::Schema)?;
        tx.execute_batch(body)?;
        if version(&tx)? != VERSION || read_policy(&tx)? != DEFAULT_POLICY {
            return Err(Error::Schema);
        }
        usage(&tx)?;
        tx.commit()?;
        Ok(Self {
            guarded: GuardedReplayStore {
                store: ReplayStore {
                    db,
                    schema_version: VERSION,
                },
            },
        })
    }

    pub fn reopen(mut db: Connection) -> Result<Self, Error> {
        configure(&db)?;
        let v4 = reference_v4()?;
        let expected = Self::upgrade_fixture(
            v4.store.db,
            Budget {
                amount: Amount {
                    ram: 1,
                    vram: 0,
                    generated: 1,
                    prompt: 1,
                },
                workers: 1,
            },
        )?;
        let tx = db.transaction_with_behavior(TransactionBehavior::Deferred)?;
        if version(&tx)? != VERSION || schema_rows(&tx)? != schema_rows(&expected.guarded.store.db)?
        {
            return Err(Error::Schema);
        }
        check_integrity(&tx)?;
        check_replay(&tx)?;
        check_guard(&tx)?;
        let invalid: bool = tx.query_row(
            "SELECT EXISTS(
                SELECT 1 FROM harness_wave_replay w LEFT JOIN harness_budget_claim b
                ON w.session_id=b.session_id AND w.attempt=b.attempt
                WHERE b.workers IS NULL OR b.workers<>w.peer_count
                UNION ALL SELECT count(*) FROM harness_budget_claim HAVING count(*)>1024
                UNION ALL SELECT count(*) FROM harness_policy_epoch HAVING count(*)>1024
                UNION ALL SELECT 1 FROM harness_budget_claim b LEFT JOIN harness_policy_claim p
                ON b.session_id=p.session_id AND b.attempt=p.attempt WHERE p.generation IS NULL
                UNION ALL SELECT 1 FROM harness_policy_claim p JOIN harness_recovery r
                ON p.session_id=r.session_id AND p.attempt=r.attempt
                WHERE r.state='unresolved'
                AND p.generation<>(SELECT max(generation) FROM harness_policy_epoch)
             )",
            [],
            |r| r.get(0),
        )?;
        if invalid {
            return Err(Error::Schema);
        }
        read_policy(&tx)?;
        usage(&tx)?;
        tx.commit()?;
        Ok(Self {
            guarded: GuardedReplayStore {
                store: ReplayStore {
                    db,
                    schema_version: VERSION,
                },
            },
        })
    }

    pub fn usage(&self) -> Result<Usage, Error> {
        let tx = self.guarded.store.db.unchecked_transaction()?;
        if version(&tx)? != VERSION {
            return Err(Error::Schema);
        }
        let result = usage(&tx)?;
        tx.commit()?;
        Ok(result)
    }

    pub fn stopped(&self) -> Result<bool, Error> {
        let tx = self.guarded.store.db.unchecked_transaction()?;
        if version(&tx)? != VERSION {
            return Err(Error::Schema);
        }
        let stopped = read_stop(&tx)?;
        tx.commit()?;
        Ok(stopped)
    }

    pub(crate) fn stop_all(&mut self) -> Result<(), Error> {
        let tx = self
            .guarded
            .store
            .db
            .transaction_with_behavior(TransactionBehavior::Immediate)?;
        if version(&tx)? != VERSION {
            return Err(Error::Schema);
        }
        if !read_stop(&tx)? {
            tx.execute("INSERT INTO harness_owner_stop VALUES(1)", [])?;
        }
        tx.commit()?;
        Ok(())
    }

    pub fn policy(&self) -> Result<PolicyStamp, Error> {
        let tx = self.guarded.store.db.unchecked_transaction()?;
        if version(&tx)? != VERSION {
            return Err(Error::Schema);
        }
        let stamp = read_policy(&tx)?;
        tx.commit()?;
        Ok(stamp)
    }

    /// Admission-only epoch changes, not a live revocation mechanism.
    /// The cooperating owner additionally refuses while any wrapper lives.
    pub(crate) fn advance_policy(&mut self, stamp: PolicyStamp) -> Result<(), Error> {
        let generation = sql_int(stamp.generation)?;
        let tx = self
            .guarded
            .store
            .db
            .transaction_with_behavior(TransactionBehavior::Immediate)?;
        if version(&tx)? != VERSION {
            return Err(Error::Schema);
        }
        if read_stop(&tx)? {
            return Err(Error::Conflict);
        }
        if stamp.generation <= read_policy(&tx)?.generation {
            return Err(Error::Conflict);
        }
        let busy: bool = tx.query_row(
            "SELECT EXISTS(SELECT 1 FROM harness_recovery WHERE state='unresolved')",
            [],
            |r| r.get(0),
        )?;
        if busy {
            return Err(Error::Busy);
        }
        tx.execute(
            "INSERT INTO harness_policy_epoch VALUES(?1,?2)",
            params![generation, stamp.local_only],
        )?;
        tx.commit()?;
        Ok(())
    }

    /// Trusted legacy fixture helper: explicitly uses initial local-only
    /// policy and therefore refuses after an epoch change.
    /// No execution ticket escapes.
    pub fn claim_wave(
        &mut self,
        project: Id,
        session: Id,
        label: &str,
        attempt: Digest,
        peers: &[Peer],
        demand: Amount,
    ) -> Result<(), Error> {
        self.claim_wave_with_policy(
            project,
            session,
            label,
            attempt,
            peers,
            demand,
            DEFAULT_POLICY,
        )
    }

    /// Policy, budget, replay and recovery share one immediate transaction.
    #[allow(clippy::too_many_arguments)]
    pub fn claim_wave_with_policy(
        &mut self,
        project: Id,
        session: Id,
        label: &str,
        attempt: Digest,
        peers: &[Peer],
        demand: Amount,
        stamp: PolicyStamp,
    ) -> Result<(), Error> {
        validate_wave(label, attempt, peers)?;
        let budget = Budget {
            amount: demand,
            workers: peers.len() as u64,
        };
        if !budget.valid() {
            return Err(Error::Invalid);
        }
        let tx = self
            .guarded
            .store
            .db
            .transaction_with_behavior(TransactionBehavior::Immediate)?;
        if version(&tx)? != VERSION {
            return Err(Error::Schema);
        }
        if read_stop(&tx)? || stamp != read_policy(&tx)? {
            return Err(Error::Conflict);
        }
        tx.execute(
            "INSERT INTO harness_policy_claim VALUES(?1,?2,?3,?4)",
            params![
                session.as_slice(),
                attempt.as_slice(),
                sql_int(stamp.generation)?,
                stamp.local_only
            ],
        )?;
        tx.execute(
            "INSERT INTO harness_budget_claim VALUES (?1,?2,?3,?4,?5,?6,?7)",
            params![
                session.as_slice(),
                attempt.as_slice(),
                sql_int(demand.ram)?,
                sql_int(demand.vram)?,
                sql_int(demand.generated)?,
                sql_int(demand.prompt)?,
                sql_int(budget.workers)?
            ],
        )?;
        insert_wave(&tx, project, session, label, attempt, peers)?;
        tx.commit()?;
        Ok(())
    }

    /// A bounded consistent recovery snapshot across all sessions.
    /// Tokens of already drained waves remain charged in usage().
    pub fn pending(&self) -> Result<Vec<Pending>, Error> {
        let tx = self.guarded.store.db.unchecked_transaction()?;
        if version(&tx)? != VERSION {
            return Err(Error::Schema);
        }
        let result = read_pending(&tx)?;
        tx.commit()?;
        Ok(result)
    }

    /// Read all recovery facts at one SQLite snapshot. Never releases a
    /// claim or returns a launch ticket.
    pub fn recovery_view(&self) -> Result<RecoveryView, Error> {
        let tx = self.guarded.store.db.unchecked_transaction()?;
        if version(&tx)? != VERSION {
            return Err(Error::Schema);
        }
        let usage = usage(&tx)?;
        let policy = read_policy(&tx)?;
        let durable_stopped = read_stop(&tx)?;
        let pending = read_pending(&tx)?;
        let mut held = Amount::default();
        let mut workers = 0;
        for row in &pending {
            if row.policy != policy {
                return Err(Error::Schema);
            }
            // Each row is bounded by MAX_DIM, and there are at most 10.
            held.ram += row.demand.amount.ram;
            held.vram += row.demand.amount.vram;
            held.generated += row.demand.amount.generated;
            held.prompt += row.demand.amount.prompt;
            workers += row.demand.workers;
        }
        let charged = usage.held_and_charged;
        if held.ram != charged.amount.ram
            || held.vram != charged.amount.vram
            || workers != charged.workers
            || held.generated > charged.amount.generated
            || held.prompt > charged.amount.prompt
        {
            return Err(Error::Schema);
        }
        tx.commit()?;
        Ok(RecoveryView {
            usage,
            policy,
            durable_stopped,
            pending,
        })
    }

    /// Exact read-only correlation with immutable replay history.
    /// An absent record is not permission to dispatch or replay.
    pub(crate) fn coordination_attempt(
        &self,
        project: Id,
        session: Id,
        revision: Digest,
        task: u16,
        attempt: Digest,
    ) -> Result<Option<CoordinationAttempt>, Error> {
        use jarvis_core::artifact_contract::coordination_label;
        let label = coordination_label(revision, task).ok_or(Error::Invalid)?;
        if attempt == [0; 32] || project == [0; 16] || session == [0; 16] {
            return Err(Error::Invalid);
        }
        let tx = self.guarded.store.db.unchecked_transaction()?;
        if version(&tx)? != VERSION {
            return Err(Error::Schema);
        }
        let valid_scope: bool = tx.query_row(
            "SELECT EXISTS(SELECT 1 FROM sessions WHERE id=?1 AND project_id=?2)",
            params![session.as_slice(), project.as_slice()],
            |row| row.get(0),
        )?;
        if !valid_scope {
            return Err(Error::Conflict);
        }
        let current_policy = read_policy(&tx)?;
        let result = {
            let mut stmt = tx.prepare(
                "SELECT w.project_id,w.label,w.attempt,r.state,
                        b.ram,b.vram,b.generated,b.prompt,b.workers,p.generation,p.local_only
                 FROM harness_wave_replay w
                 LEFT JOIN harness_recovery r
                 ON w.session_id=r.session_id AND w.attempt=r.attempt
                 LEFT JOIN harness_budget_claim b
                 ON w.session_id=b.session_id AND w.attempt=b.attempt
                 LEFT JOIN harness_policy_claim p
                 ON w.session_id=p.session_id AND w.attempt=p.attempt
                 WHERE w.session_id=?1 AND (w.attempt=?2 OR w.label=?3) LIMIT 2",
            )?;
            let mut rows = stmt.query(params![session.as_slice(), attempt.as_slice(), label])?;
            if let Some(row) = rows.next()? {
                let observed_project: Id = row.get(0)?;
                let observed_label: String = row.get(1)?;
                let observed_attempt: Digest = row.get(2)?;
                if observed_project != project
                    || observed_label != label
                    || observed_attempt != attempt
                {
                    return Err(Error::Conflict);
                }
                let state = match row.get::<_, String>(3)?.as_str() {
                    "unresolved" => AttemptState::Unresolved,
                    "drained" => AttemptState::Drained,
                    _ => return Err(Error::Schema),
                };
                let demand = Budget {
                    amount: Amount {
                        ram: u64::from(row.get::<_, u32>(4)?),
                        vram: u64::from(row.get::<_, u32>(5)?),
                        generated: u64::from(row.get::<_, u32>(6)?),
                        prompt: u64::from(row.get::<_, u32>(7)?),
                    },
                    workers: u64::from(row.get::<_, u32>(8)?),
                };
                let policy = PolicyStamp {
                    generation: u64::try_from(row.get::<_, i64>(9)?).map_err(|_| Error::Schema)?,
                    local_only: row.get(10)?,
                };
                let peers = peers_for(&tx, session, attempt)?;
                if !demand.valid()
                    || peers.len() as u64 != demand.workers
                    || policy.generation == 0
                    || (state == AttemptState::Unresolved && policy != current_policy)
                    || rows.next()?.is_some()
                {
                    return Err(Error::Schema);
                }
                Some(CoordinationAttempt {
                    revision,
                    task,
                    attempt,
                    peers,
                    demand,
                    policy,
                    state,
                })
            } else {
                None
            }
        };
        tx.commit()?;
        Ok(result)
    }

    /// Existing plan history requires reconciliation, not a fresh pilot.
    pub(crate) fn has_coordination_history(
        &self,
        session: Id,
        revision: Digest,
    ) -> Result<bool, Error> {
        let label = jarvis_core::artifact_contract::coordination_label(revision, 1)
            .ok_or(Error::Invalid)?;
        let prefix = label.strip_suffix('1').ok_or(Error::Invalid)?;
        let pattern = format!("{prefix}*");
        let tx = self.guarded.store.db.unchecked_transaction()?;
        if version(&tx)? != VERSION {
            return Err(Error::Schema);
        }
        let exists = tx.query_row(
            "SELECT EXISTS(SELECT 1 FROM harness_wave_replay
             WHERE session_id=?1 AND label GLOB ?2)",
            params![session.as_slice(), pattern],
            |row| row.get(0),
        )?;
        tx.commit()?;
        Ok(exists)
    }

    pub(crate) fn verify_scope(&self, project: Id, session: Id) -> Result<(), Error> {
        self.guarded.verify_scope(project, session)
    }

    pub fn unresolved(&self, session: Id) -> Result<Option<Unresolved>, Error> {
        self.guarded.unresolved(session)
    }

    pub(crate) fn burn_approval(
        &mut self,
        session: Id,
        attempt: Digest,
        worker: Digest,
        request: Digest,
        action: Digest,
    ) -> Result<(), Error> {
        self.guarded
            .burn_approval(session, attempt, worker, request, action)
    }

    pub fn observe_drained(
        &mut self,
        session: Id,
        attempt: Digest,
        peers: &[Peer],
    ) -> Result<(), Error> {
        self.guarded.observe_drained(session, attempt, peers)
    }
}
