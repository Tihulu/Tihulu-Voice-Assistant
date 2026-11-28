// SPDX-License-Identifier: AGPL-3.0-only
use jarvis_core::budget::{Amount, Demand};
use jarvis_core::harness::{self, Capability, Kind, Manifest, Protocol, Route};
use jarvis_core::harness_wave::{Current, PolicyStamp, Worker};
use jarvis_core::session::Session;
use jarvis_core::synthetic_transport::Identity;
use jarvis_store_fixture::admission::{project_scope, session_scope, AdmissionError, GuardedWave};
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
            "jarvis-serial-recovery-{}-{}",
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
        f
    }

    fn db(&self) -> Connection {
        Connection::open(self.0.join("fixture.sqlite")).unwrap()
    }

    fn serial(&self) -> GuardedReplayStore {
        GuardedReplayStore::upgrade_serial_fixture(self.db()).unwrap()
    }
}

impl Drop for Fixture {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

#[test]
fn cross_project_admission_waits_for_exact_drain_even_after_restart() {
    let f = Fixture::new();
    let mut first = f.serial();
    let mut second = GuardedReplayStore::reopen_serial(f.db()).unwrap();
    first.claim_wave(P, S, "one", A, &[(W, C)]).unwrap();
    assert!(second.claim_wave(Q, T, "two", B, &[(X, Y)]).is_err());
    assert!(second.unresolved(T).unwrap().is_none());
    drop(first);
    drop(second);
    let mut reopened = GuardedReplayStore::reopen_serial(f.db()).unwrap();
    assert!(reopened.claim_wave(Q, T, "two", B, &[(X, Y)]).is_err());
    assert!(reopened.observe_drained(S, A, &[(W, Y)]).is_err());
    reopened.observe_drained(S, A, &[(W, C)]).unwrap();
    reopened.claim_wave(Q, T, "two", B, &[(X, Y)]).unwrap();
    assert_eq!(reopened.unresolved(T).unwrap().unwrap().attempt, B);
}

#[test]
fn migration_requires_idle_v3_and_preserves_replay_history() {
    let f = Fixture::new();
    let mut old = GuardedReplayStore::reopen(f.db()).unwrap();
    old.claim_wave(P, S, "one", A, &[(W, C)]).unwrap();
    assert!(matches!(
        GuardedReplayStore::upgrade_serial_fixture(f.db()),
        Err(Error::Busy)
    ));
    old.observe_drained(S, A, &[(W, C)]).unwrap();
    drop(old);
    let mut serial = f.serial();
    assert!(serial.claim_wave(P, S, "one", A, &[(W, C)]).is_err());
    assert!(serial.claim_wave(Q, T, "two", B, &[(X, Y)]).is_ok());
    assert!(matches!(
        GuardedReplayStore::reopen(f.db()),
        Err(Error::Schema)
    ));
}

#[test]
fn simultaneous_cross_session_admission_has_one_winner() {
    let f = Fixture::new();
    drop(f.serial());
    let a = GuardedReplayStore::reopen_serial(f.db()).unwrap();
    let b = GuardedReplayStore::reopen_serial(f.db()).unwrap();
    let barrier = std::sync::Barrier::new(2);
    let winners = std::thread::scope(|scope| {
        let first = scope.spawn(|| {
            let mut a = a;
            barrier.wait();
            a.claim_wave(P, S, "one", A, &[(W, C)]).is_ok()
        });
        let second = scope.spawn(|| {
            let mut b = b;
            barrier.wait();
            b.claim_wave(Q, T, "two", B, &[(X, Y)]).is_ok()
        });
        usize::from(first.join().unwrap()) + usize::from(second.join().unwrap())
    });
    assert_eq!(winners, 1);
}

#[test]
fn native_wave_constructor_checks_project_before_admission() {
    let f = Fixture::new();
    let store = f.serial();
    let runtime = Session::new(Amount::default(), 100, 100, 20).unwrap();
    assert!(matches!(
        GuardedWave::new(store, runtime, Q, S),
        Err(AdmissionError::Storage(Error::Conflict))
    ));
}

#[test]
fn missing_serial_index_rejected_even_with_version_four() {
    let f = Fixture::new();
    drop(f.serial());
    f.db()
        .execute("DROP INDEX one_unresolved_database_harness", [])
        .unwrap();
    assert!(matches!(
        GuardedReplayStore::reopen_serial(f.db()),
        Err(Error::Schema)
    ));
}

fn capacity() -> Amount {
    Amount {
        ram: 16,
        vram: 8,
        generated: 16,
        prompt: 112,
    }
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

fn worker(m: &Manifest) -> Worker<'_> {
    Worker {
        demand: Demand {
            worker: "a".into(),
            amount: capacity(),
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
fn serial_wave_rejects_competing_session_before_keys_escape() {
    let f = Fixture::new();
    let first_store = f.serial();
    let second_store = GuardedReplayStore::reopen_serial(f.db()).unwrap();
    let mut first = GuardedWave::new(
        first_store,
        Session::new(capacity(), 100, 100, 20).unwrap(),
        P,
        S,
    )
    .unwrap();
    let mut second = GuardedWave::new(
        second_store,
        Session::new(capacity(), 100, 100, 20).unwrap(),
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
            vec![worker(&m)],
            BTreeMap::from([("a".into(), id)]),
            100,
        )
        .unwrap();
    assert!(matches!(
        second.prepare(
            "two",
            vec![worker(&m)],
            BTreeMap::from([("a".into(), other)]),
            100
        ),
        Err(AdmissionError::Storage(_))
    ));
    assert!(second.stopped());
    assert_eq!(second.snapshot().reserved, Amount::default());
    assert_eq!(first.snapshot().reserved, capacity());
    let monitor = GuardedReplayStore::reopen_serial(f.db()).unwrap();
    let pending = monitor.serial_pending().unwrap().unwrap();
    assert_eq!((pending.project, pending.session), (P, S));
    assert_eq!(pending.unresolved.attempt, A);
    assert_eq!(pending.unresolved.peers, vec![(W, C)]);
    first.stop();
    first.void_unstarted(&keys[0], id).unwrap();
    first.finish().unwrap();
    assert!(monitor.serial_pending().unwrap().is_none());
}

#[test]
fn global_recovery_lookup_is_not_available_on_v3() {
    let f = Fixture::new();
    let old = GuardedReplayStore::reopen(f.db()).unwrap();
    assert_eq!(old.serial_pending(), Err(Error::Schema));
}
