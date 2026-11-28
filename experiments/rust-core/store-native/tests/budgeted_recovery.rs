// SPDX-License-Identifier: AGPL-3.0-only
use jarvis_core::budget::{Amount, Demand};
use jarvis_core::harness::{self, Capability, Kind, Manifest, Protocol, Route};
use jarvis_core::harness_wave::{Current, PolicyStamp, Worker};
use jarvis_core::session::Session;
use jarvis_core::synthetic_transport::Identity;
use jarvis_store_fixture::admission::{project_scope, session_scope, AdmissionError, GuardedWave};
use jarvis_store_fixture::replay::guarded::budgeted::{Budget, BudgetStore};
use jarvis_store_fixture::replay::{guarded::GuardedReplayStore, ReplayStore};
use jarvis_store_fixture::{Error, Store};
use rusqlite::Connection;
use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::path::PathBuf;
use std::sync::atomic::{AtomicU64, Ordering};

const P: [u8; 16] = [1; 16];
const Q: [u8; 16] = [2; 16];
const S: [u8; 16] = [3; 16];
const T: [u8; 16] = [4; 16];
const A: [u8; 32] = [1; 32];
const B: [u8; 32] = [2; 32];
const W: [u8; 32] = [3; 32];
const C: [u8; 32] = [4; 32];
const X: [u8; 32] = [5; 32];
const Y: [u8; 32] = [6; 32];
static NEXT: AtomicU64 = AtomicU64::new(1);

struct Fixture(PathBuf);

impl Fixture {
    fn new() -> Self {
        let path = std::env::temp_dir().join(format!(
            "jarvis-budget-recovery-{}-{}",
            std::process::id(),
            NEXT.fetch_add(1, Ordering::Relaxed)
        ));
        fs::create_dir(&path).unwrap();
        let f = Self(path);
        let v1 = Store::initialize(f.db()).unwrap();
        v1.project(P, "One").unwrap();
        v1.project(Q, "Two").unwrap();
        v1.session(S, Some(P)).unwrap();
        v1.session(T, Some(Q)).unwrap();
        drop(v1);
        drop(ReplayStore::upgrade_fixture(f.db()).unwrap());
        drop(GuardedReplayStore::upgrade_fixture(f.db()).unwrap());
        drop(GuardedReplayStore::upgrade_serial_fixture(f.db()).unwrap());
        f
    }

    fn db(&self) -> Connection {
        Connection::open(self.0.join("fixture.sqlite")).unwrap()
    }

    fn budgeted(&self, cap: Budget) -> BudgetStore {
        BudgetStore::upgrade_fixture(self.db(), cap).unwrap()
    }
}

impl Drop for Fixture {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn amount(ram: u64, vram: u64, generated: u64, prompt: u64) -> Amount {
    Amount {
        ram,
        vram,
        generated,
        prompt,
    }
}

fn cap() -> Budget {
    Budget {
        amount: amount(32, 16, 32, 224),
        workers: 2,
    }
}

#[test]
fn simultaneous_sessions_share_durable_capacity_and_restart_preserves_charge() {
    let f = Fixture::new();
    let mut first = f.budgeted(cap());
    let mut second = BudgetStore::reopen(f.db()).unwrap();
    let demand = amount(16, 8, 16, 112);
    first.claim_wave(P, S, "one", A, &[(W, C)], demand).unwrap();
    second
        .claim_wave(Q, T, "two", B, &[(X, Y)], demand)
        .unwrap();
    assert_eq!(second.usage().unwrap().held_and_charged, cap());
    drop(first);
    drop(second);
    let mut reopened = BudgetStore::reopen(f.db()).unwrap();
    assert_eq!(reopened.usage().unwrap().held_and_charged, cap());
    assert!(reopened.observe_drained(S, A, &[(W, Y)]).is_err());
    reopened.observe_drained(S, A, &[(W, C)]).unwrap();
    assert_eq!(
        reopened.usage().unwrap().held_and_charged,
        Budget {
            amount: amount(16, 8, 32, 224),
            workers: 1,
        }
    );
    assert!(reopened
        .claim_wave(P, S, "three", [9; 32], &[(X, Y)], demand)
        .is_err());
}

#[test]
fn overcommit_competing_writers_have_one_winner() {
    let f = Fixture::new();
    let first = f.budgeted(cap());
    let second = BudgetStore::reopen(f.db()).unwrap();
    let demand = amount(24, 12, 16, 112);
    let barrier = std::sync::Barrier::new(2);
    let winners = std::thread::scope(|scope| {
        let a = scope.spawn(|| {
            let mut first = first;
            barrier.wait();
            first.claim_wave(P, S, "one", A, &[(W, C)], demand).is_ok()
        });
        let b = scope.spawn(|| {
            let mut second = second;
            barrier.wait();
            second.claim_wave(Q, T, "two", B, &[(X, Y)], demand).is_ok()
        });
        usize::from(a.join().unwrap()) + usize::from(b.join().unwrap())
    });
    assert_eq!(winners, 1);
    assert_eq!(
        BudgetStore::reopen(f.db())
            .unwrap()
            .usage()
            .unwrap()
            .held_and_charged,
        Budget {
            amount: demand,
            workers: 1,
        }
    );
}

#[test]
fn failed_peer_insertion_rolls_back_all_budget_and_history() {
    let f = Fixture::new();
    let mut store = f.budgeted(cap());
    let demand = amount(16, 8, 16, 112);
    assert!(store
        .claim_wave(P, S, "one", A, &[(W, C), (X, C)], demand)
        .is_err());
    assert_eq!(
        store.usage().unwrap().held_and_charged.amount,
        Amount::default()
    );
    store.claim_wave(P, S, "one", A, &[(W, C)], demand).unwrap();
}

#[test]
fn previous_history_cannot_reset_unknown_token_usage() {
    let f = Fixture::new();
    let mut old = GuardedReplayStore::reopen_serial(f.db()).unwrap();
    old.claim_wave(P, S, "one", A, &[(W, C)]).unwrap();
    old.observe_drained(S, A, &[(W, C)]).unwrap();
    drop(old);
    assert!(matches!(
        BudgetStore::upgrade_fixture(f.db(), cap()),
        Err(Error::Busy)
    ));
    assert!(GuardedReplayStore::reopen_serial(f.db()).is_ok());
}

#[test]
fn old_adapter_and_direct_replacement_cannot_bypass_budget() {
    let f = Fixture::new();
    let mut old = GuardedReplayStore::reopen_serial(f.db()).unwrap();
    let mut store = f.budgeted(cap());
    assert_eq!(
        old.claim_wave(P, S, "one", A, &[(W, C)]),
        Err(Error::Schema)
    );
    store
        .claim_wave(P, S, "one", A, &[(W, C)], amount(16, 8, 16, 112))
        .unwrap();
    assert_eq!(old.unresolved(S), Err(Error::Schema));
    assert_eq!(old.observe_drained(S, A, &[(W, C)]), Err(Error::Schema));
    assert_eq!(
        old.burn_approval(S, A, W, [8; 32], [9; 32]),
        Err(Error::Schema)
    );
    assert_eq!(
        store.usage().unwrap().held_and_charged.amount,
        amount(16, 8, 16, 112)
    );
    let db = f.db();
    for sql in [
        "UPDATE harness_budget_config SET ram=999",
        "DELETE FROM harness_budget_claim",
        "UPDATE harness_budget_claim SET generated=0",
        "INSERT OR REPLACE INTO harness_budget_config VALUES(1,999,16,32,224,2)",
    ] {
        assert!(db.execute(sql, []).is_err(), "{sql}");
    }
    assert!(matches!(
        GuardedReplayStore::reopen_serial(f.db()),
        Err(Error::Schema)
    ));
    assert!(BudgetStore::reopen(f.db()).is_ok());
}

fn manifest() -> Manifest {
    Manifest {
        kind: Kind::OpenCode,
        protocol: Protocol::AcpV1,
        pin: [1; 32],
        supported: BTreeSet::from([Capability::Chat, Capability::Cancel]),
        route: Route::Local,
    }
}

fn worker(m: &Manifest, demand: Amount) -> Worker<'_> {
    Worker {
        demand: Demand {
            worker: "a".into(),
            amount: demand,
        },
        plan: harness::negotiate(m, m, &m.supported, &m.supported, true).unwrap(),
        current: Current {
            manifest: m,
            allowed: &m.supported,
            policy: PolicyStamp {
                generation: 1,
                local_only: true,
            },
        },
    }
}

fn identity(project: [u8; 16], session: [u8; 16], attempt: [u8; 32]) -> Identity {
    Identity {
        project: project_scope(project),
        session: session_scope(session),
        attempt,
        worker: W,
        connection: C,
    }
}

#[test]
fn budgeted_wave_charges_exact_reservation_before_keys_escape() {
    let f = Fixture::new();
    let demand = amount(16, 8, 16, 112);
    let mut first = GuardedWave::new_budgeted(
        f.budgeted(cap()),
        Session::new(cap().amount, 100, 100, 20).unwrap(),
        P,
        S,
    )
    .unwrap();
    let mut second = GuardedWave::new_budgeted(
        BudgetStore::reopen(f.db()).unwrap(),
        Session::new(cap().amount, 100, 100, 20).unwrap(),
        Q,
        T,
    )
    .unwrap();
    let m = manifest();
    let id = identity(P, S, A);
    let other = identity(Q, T, B);
    let keys = first
        .prepare(
            "one",
            vec![worker(&m, demand)],
            BTreeMap::from([("a".into(), id)]),
            100,
        )
        .unwrap();
    assert_eq!(
        first
            .durable_usage()
            .unwrap()
            .unwrap()
            .held_and_charged
            .amount,
        first.snapshot().reserved
    );
    assert!(matches!(
        second.prepare(
            "two",
            vec![worker(&m, amount(24, 8, 16, 112))],
            BTreeMap::from([("a".into(), other)]),
            100
        ),
        Err(AdmissionError::Storage(_))
    ));
    assert!(second.stopped());
    assert_eq!(second.snapshot().reserved, Amount::default());
    assert_eq!(first.snapshot().reserved, demand);
    assert_eq!(first.finish(), Err(AdmissionError::Busy));
    first.stop();
    first.void_unstarted(&keys[0], id).unwrap();
    first.finish().unwrap();
    assert_eq!(
        first
            .durable_usage()
            .unwrap()
            .unwrap()
            .held_and_charged
            .amount,
        amount(0, 0, 16, 112)
    );
}

#[test]
fn dropping_budgeted_wave_preserves_pending_memory_and_token_ceiling() {
    let f = Fixture::new();
    let demand = amount(16, 8, 16, 112);
    let mut wave = GuardedWave::new_budgeted(
        f.budgeted(cap()),
        Session::new(demand, 100, 100, 20).unwrap(),
        P,
        S,
    )
    .unwrap();
    let m = manifest();
    let id = identity(P, S, A);
    wave.prepare(
        "one",
        vec![worker(&m, demand)],
        BTreeMap::from([("a".into(), id)]),
        100,
    )
    .unwrap();
    drop(wave);
    let reopened = BudgetStore::reopen(f.db()).unwrap();
    assert_eq!(reopened.usage().unwrap().held_and_charged.amount, demand);
    assert_eq!(reopened.unresolved(S).unwrap().unwrap().attempt, A);
    assert!(matches!(
        GuardedWave::new_budgeted(reopened, Session::new(demand, 100, 100, 20).unwrap(), P, S),
        Err(AdmissionError::Busy)
    ));
}

#[test]
fn restart_discovers_all_unresolved_scopes_and_keeps_drained_charges() {
    let f = Fixture::new();
    let mut store = f.budgeted(cap());
    let demand = amount(16, 8, 16, 112);
    store.claim_wave(P, S, "one", A, &[(W, C)], demand).unwrap();
    store.claim_wave(Q, T, "two", B, &[(X, Y)], demand).unwrap();
    drop(store);
    let mut store = BudgetStore::reopen(f.db()).unwrap();
    let pending = store.pending().unwrap();
    assert_eq!(pending.len(), 2);
    assert_eq!((pending[0].project, pending[0].session), (P, S));
    assert_eq!(pending[0].unresolved.attempt, A);
    assert_eq!(pending[0].unresolved.peers, vec![(W, C)]);
    assert_eq!(pending[0].demand.amount, demand);
    assert_eq!((pending[1].project, pending[1].session), (Q, T));
    assert_eq!(pending[1].unresolved.attempt, B);
    store.observe_drained(T, B, &[(X, Y)]).unwrap();
    let pending = store.pending().unwrap();
    assert_eq!(pending.len(), 1);
    assert_eq!(pending[0].session, S);
    assert_eq!(
        store.usage().unwrap().held_and_charged.amount,
        amount(16, 8, 32, 224)
    );
}

#[test]
fn every_budget_dimension_and_invalid_integer_bound_are_enforced() {
    let f = Fixture::new();
    let mut store = f.budgeted(cap());
    for demand in [
        amount(33, 8, 16, 112),
        amount(16, 17, 16, 112),
        amount(16, 8, 33, 112),
        amount(16, 8, 16, 225),
        amount(u64::MAX, 0, 1, 1),
        amount(0, 0, 1, 1),
    ] {
        assert!(store.claim_wave(P, S, "one", A, &[(W, C)], demand).is_err());
        assert!(store.pending().unwrap().is_empty());
    }
    assert!(store
        .claim_wave(
            P,
            S,
            "one",
            A,
            &[(W, C), (X, Y), (B, A)],
            amount(16, 8, 16, 112)
        )
        .is_err());
    assert_eq!(
        store.usage().unwrap().held_and_charged.amount,
        Amount::default()
    );
    store
        .claim_wave(P, S, "one", A, &[(W, C)], amount(32, 16, 32, 224))
        .unwrap();
}

#[test]
fn orphan_claim_cannot_commit_with_foreign_keys_enabled() {
    let f = Fixture::new();
    drop(f.budgeted(cap()));
    let db = f.db();
    db.execute_batch("PRAGMA foreign_keys=ON; BEGIN IMMEDIATE;")
        .unwrap();
    db.execute(
        "INSERT INTO harness_policy_claim VALUES (?1,?2,1,1)",
        rusqlite::params![S.as_slice(), A.as_slice()],
    )
    .unwrap();
    db.execute(
        "INSERT INTO harness_budget_claim VALUES (?1,?2,16,8,16,112,1)",
        rusqlite::params![S.as_slice(), A.as_slice()],
    )
    .unwrap();
    assert!(db.execute_batch("COMMIT;").is_err());
    db.execute_batch("ROLLBACK;").unwrap();
    assert!(BudgetStore::reopen(f.db())
        .unwrap()
        .pending()
        .unwrap()
        .is_empty());
}

#[test]
fn stale_v2_writer_cannot_admit_after_v3_upgrade() {
    let f = Fixture::new();
    // Use a separate fresh in-memory v1/v2 DB file for this transition.
    let path = f.0.join("other.sqlite");
    let v1 = Store::initialize(Connection::open(&path).unwrap()).unwrap();
    v1.project(P, "One").unwrap();
    v1.session(S, Some(P)).unwrap();
    drop(v1);
    let mut old = ReplayStore::upgrade_fixture(Connection::open(&path).unwrap()).unwrap();
    let mut new = GuardedReplayStore::upgrade_fixture(Connection::open(&path).unwrap()).unwrap();
    assert_eq!(
        old.claim_wave(P, S, "one", A, &[(W, C)]),
        Err(Error::Schema)
    );
    assert!(new.unresolved(S).unwrap().is_none());
    new.claim_wave(P, S, "one", A, &[(W, C)]).unwrap();
    assert_eq!(
        old.burn_approval(S, A, W, [8; 32], [9; 32]),
        Err(Error::Schema)
    );
    assert_eq!(new.unresolved(S).unwrap().unwrap().attempt, A);
}

#[test]
fn raw_budget_claim_cannot_bypass_durable_policy_and_history_is_immutable() {
    let f = Fixture::new();
    let mut store = f.budgeted(cap());
    let db = f.db();
    db.execute_batch("PRAGMA foreign_keys=ON;").unwrap();
    assert!(db
        .execute(
            "INSERT INTO harness_budget_claim VALUES (?1,?2,16,8,16,112,1)",
            rusqlite::params![S.as_slice(), A.as_slice()],
        )
        .is_err());
    let demand = amount(16, 8, 16, 112);
    store.claim_wave(P, S, "one", A, &[(W, C)], demand).unwrap();
    for sql in [
        "UPDATE harness_policy_epoch SET local_only=0",
        "DELETE FROM harness_policy_epoch",
        "INSERT OR REPLACE INTO harness_policy_epoch VALUES(1,0)",
        "INSERT INTO harness_policy_epoch VALUES(2,0)",
        "DELETE FROM harness_policy_claim",
        "UPDATE harness_policy_claim SET local_only=0",
    ] {
        assert!(db.execute(sql, []).is_err(), "{sql}");
    }
    assert_eq!(store.pending().unwrap()[0].policy, store.policy().unwrap());
}

#[test]
fn stale_v1_store_cannot_mutate_or_read_newer_harness_schema() {
    let f = Fixture::new();
    let path = f.0.join("v1-stale.sqlite");
    let mut old = Store::initialize(Connection::open(&path).unwrap()).unwrap();
    old.project(P, "One").unwrap();
    old.session(S, Some(P)).unwrap();
    let replay = ReplayStore::upgrade_fixture(Connection::open(&path).unwrap()).unwrap();
    assert_eq!(old.project(Q, "Two"), Err(Error::Schema));
    assert_eq!(old.session(T, Some(P)), Err(Error::Schema));
    assert_eq!(old.history(S), Err(Error::Schema));
    assert_eq!(old.recovery(S), Err(Error::Schema));
    assert_eq!(old.submit(S, T, 0, "one", "text"), Err(Error::Schema));
    assert_eq!(old.archive(S, 0), Err(Error::Schema));
    assert_eq!(old.cancel(S, T, "one", 0), Err(Error::Schema));
    assert_eq!(old.drain(S, T, "one"), Err(Error::Schema));
    assert_eq!(old.complete(S, T, "one", "reply"), Err(Error::Schema));
    drop(replay);
    let db = Connection::open(&path).unwrap();
    let turns: i64 = db
        .query_row("SELECT count(*) FROM turns", [], |r| r.get(0))
        .unwrap();
    assert_eq!(turns, 0);
    let sessions: i64 = db
        .query_row("SELECT count(*) FROM sessions", [], |r| r.get(0))
        .unwrap();
    assert_eq!(sessions, 1);
}

#[test]
fn staged_policy_claim_blocks_epoch_change_before_recovery_barrier() {
    let f = Fixture::new();
    let mut store = f.budgeted(cap());
    let db = f.db();
    db.execute_batch("PRAGMA foreign_keys=ON; BEGIN IMMEDIATE;")
        .unwrap();
    db.execute(
        "INSERT INTO harness_policy_claim VALUES (?1,?2,1,1)",
        rusqlite::params![S.as_slice(), A.as_slice()],
    )
    .unwrap();
    assert!(db
        .execute("INSERT INTO harness_policy_epoch VALUES(2,0)", [])
        .is_err());
    db.execute(
        "INSERT INTO harness_budget_claim VALUES (?1,?2,16,8,16,112,1)",
        rusqlite::params![S.as_slice(), A.as_slice()],
    )
    .unwrap();
    assert!(db
        .execute("INSERT INTO harness_policy_epoch VALUES(2,0)", [])
        .is_err());
    db.execute_batch("ROLLBACK;").unwrap();
    assert_eq!(store.policy().unwrap().generation, 1);
    assert_eq!(
        store.usage().unwrap().held_and_charged.amount,
        Amount::default()
    );
    store
        .claim_wave(P, S, "one", A, &[(W, C)], amount(16, 8, 16, 112))
        .unwrap();
    assert_eq!(store.pending().unwrap()[0].policy.generation, 1);
}
