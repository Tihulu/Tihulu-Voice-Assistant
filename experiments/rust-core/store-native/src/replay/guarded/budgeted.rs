// SPDX-License-Identifier: AGPL-3.0-only
//! Disposable v5 budget contract. All admitted token ceilings are burned,
//! even after drain. No measured refund, actual process proof or activation.
use super::{check_guard, peers_for, GuardedReplayStore, Peer, Unresolved};
use crate::replay::{
    check_integrity, check_replay, insert_wave, validate_wave, Digest, ReplayStore,
};
use crate::{configure, schema_rows, version, Error, Id, Store};
use jarvis_core::budget::Amount;
use rusqlite::{params, Connection, TransactionBehavior};

const MIGRATION: &str = include_str!("../../../../store/005_harness_budget.sql");
const MAX_DIM: u64 = 1_048_576;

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

fn reference_v4() -> Result<GuardedReplayStore, Error> {
    let v1 = Store::initialize(Connection::open_in_memory()?)?;
    let v2 = ReplayStore::upgrade_fixture(v1.db)?;
    let v3 = GuardedReplayStore::upgrade_fixture(v2.db)?;
    GuardedReplayStore::upgrade_serial_fixture(v3.store.db)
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
        if version(&tx)? != 5 {
            return Err(Error::Schema);
        }
        usage(&tx)?;
        tx.commit()?;
        Ok(Self {
            guarded: GuardedReplayStore {
                store: ReplayStore {
                    db,
                    schema_version: 5,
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
        if version(&tx)? != 5 || schema_rows(&tx)? != schema_rows(&expected.guarded.store.db)? {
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
             )",
            [],
            |r| r.get(0),
        )?;
        if invalid {
            return Err(Error::Schema);
        }
        usage(&tx)?;
        tx.commit()?;
        Ok(Self {
            guarded: GuardedReplayStore {
                store: ReplayStore {
                    db,
                    schema_version: 5,
                },
            },
        })
    }

    pub fn usage(&self) -> Result<Usage, Error> {
        let tx = self.guarded.store.db.unchecked_transaction()?;
        if version(&tx)? != 5 {
            return Err(Error::Schema);
        }
        let result = usage(&tx)?;
        tx.commit()?;
        Ok(result)
    }

    /// Claims and replay/recovery rows share one immediate transaction.
    /// No execution ticket escapes; caller-supplied demand is synthetic.
    pub fn claim_wave(
        &mut self,
        project: Id,
        session: Id,
        label: &str,
        attempt: Digest,
        peers: &[Peer],
        demand: Amount,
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
        if version(&tx)? != 5 {
            return Err(Error::Schema);
        }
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
        if version(&tx)? != 5 {
            return Err(Error::Schema);
        }
        let mut result = Vec::new();
        {
            let mut stmt = tx.prepare(
                "SELECT w.project_id,b.session_id,b.attempt,
                        b.ram,b.vram,b.generated,b.prompt,b.workers
                 FROM harness_budget_claim b JOIN harness_wave_replay w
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
                let peers = peers_for(&tx, session, attempt)?;
                if !demand.valid() || peers.len() as u64 != demand.workers {
                    return Err(Error::Schema);
                }
                result.push(Pending {
                    project,
                    session,
                    unresolved: Unresolved { attempt, peers },
                    demand,
                });
            }
        }
        if result.len() > 10 {
            return Err(Error::Schema);
        }
        tx.commit()?;
        Ok(result)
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
