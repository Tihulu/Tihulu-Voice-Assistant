// SPDX-License-Identifier: AGPL-3.0-only
#![cfg(target_os = "linux")]
use jarvis_core::acp_v1::{Adapter, Ingress, Observation, StopReason};
use jarvis_core::budget::{Amount, Demand};
use jarvis_core::harness::{self, Capability, Kind, Manifest, Protocol, Route};
use jarvis_core::harness_wave::{Current, PolicyStamp, ResultState, Worker};
use jarvis_core::session::Session;
use jarvis_core::synthetic_transport::Identity;
use jarvis_store_fixture::admission::{project_scope, session_scope, AdmissionError};
use jarvis_store_fixture::replay::budget_owner::BudgetOwner;
use jarvis_store_fixture::replay::exclusive::ExclusiveReplay;
use jarvis_store_fixture::replay::guarded::budgeted::Budget;
use jarvis_store_fixture::Error;
use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::os::unix::fs::{symlink, DirBuilderExt};
use std::path::PathBuf;
use std::sync::atomic::{AtomicU64, Ordering};

const P: [u8; 16] = [1; 16];
const Q: [u8; 16] = [2; 16];
const S: [u8; 16] = [3; 16];
const T: [u8; 16] = [4; 16];
static NEXT: AtomicU64 = AtomicU64::new(1);

struct Fixture(PathBuf);

impl Fixture {
    fn new() -> Self {
        let path = std::env::temp_dir().join(format!(
            "jarvis-budget-owner-{}-{}",
            std::process::id(),
            NEXT.fetch_add(1, Ordering::Relaxed)
        ));
        fs::DirBuilder::new().mode(0o700).create(&path).unwrap();
        Self(path)
    }
}

impl Drop for Fixture {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn demand() -> Amount {
    Amount {
        ram: 16,
        vram: 8,
        generated: 16,
        prompt: 112,
    }
}

fn capacity() -> Budget {
    Budget {
        amount: Amount {
            ram: 32,
            vram: 16,
            generated: 32,
            prompt: 224,
        },
        workers: 2,
    }
}

fn runtime() -> Session {
    Session::new(demand(), 100, 100, 20).unwrap()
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
            amount: demand(),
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

fn identity(project: [u8; 16], session: [u8; 16], attempt: u8) -> Identity {
    Identity {
        project: project_scope(project),
        session: session_scope(session),
        attempt: [attempt; 32],
        worker: [5; 32],
        connection: [6; 32],
    }
}

#[test]
fn one_owner_multiple_waves_and_lock_survives_owner_drop() {
    let f = Fixture::new();
    let mut owner = BudgetOwner::initialize(&f.0, capacity(), &[(P, S), (Q, T)]).unwrap();
    let mut a = owner.wave(runtime(), P, S).unwrap();
    let mut b = owner.wave(runtime(), Q, T).unwrap();
    let m = manifest();
    let first = identity(P, S, 7);
    let second = identity(Q, T, 8);
    a.prepare(
        "one",
        vec![worker(&m)],
        BTreeMap::from([("a".into(), first)]),
        100,
    )
    .unwrap();
    b.prepare(
        "two",
        vec![worker(&m)],
        BTreeMap::from([("a".into(), second)]),
        100,
    )
    .unwrap();
    assert_eq!(owner.usage().unwrap().held_and_charged, capacity());
    assert_eq!(owner.pending().unwrap().len(), 2);
    assert_eq!(
        owner.observe_drained(S, first.attempt, &[(first.worker, first.connection)]),
        Err(Error::Busy)
    );
    assert!(matches!(BudgetOwner::reopen(&f.0), Err(Error::Busy)));
    assert!(matches!(
        ExclusiveReplay::reopen_serial(&f.0),
        Err(Error::Busy)
    ));
    drop(owner);
    drop(a);
    assert!(matches!(BudgetOwner::reopen(&f.0), Err(Error::Busy)));
    drop(b);
    let mut recovered = BudgetOwner::reopen(&f.0).unwrap();
    assert_eq!(recovered.pending().unwrap().len(), 2);
    recovered
        .observe_drained(S, first.attempt, &[(first.worker, first.connection)])
        .unwrap();
    assert_eq!(recovered.pending().unwrap().len(), 1);
    assert_eq!(
        recovered.usage().unwrap().held_and_charged.amount.generated,
        32
    );
}

#[test]
fn idle_wrappers_are_bounded_and_wrong_scope_denied() {
    let f = Fixture::new();
    let scopes: Vec<_> = (10..20).map(|id| (P, [id; 16])).collect();
    let mut owner = BudgetOwner::initialize(&f.0, capacity(), &scopes).unwrap();
    assert!(matches!(
        owner.wave(runtime(), Q, scopes[0].1),
        Err(AdmissionError::Storage(Error::Conflict))
    ));
    let mut waves = Vec::new();
    for &(project, session) in &scopes {
        waves.push(owner.wave(runtime(), project, session).unwrap());
    }
    assert!(matches!(
        owner.wave(runtime(), P, scopes[9].1),
        Err(AdmissionError::Busy)
    ));
    waves.pop();
    assert!(owner.wave(runtime(), P, scopes[9].1).is_ok());
}

#[test]
fn invalid_scope_set_does_not_create_fixture() {
    let f = Fixture::new();
    assert!(matches!(
        BudgetOwner::initialize(&f.0, capacity(), &[(P, S), (Q, S)]),
        Err(Error::Invalid)
    ));
    assert!(!f.0.join("fixture.sqlite").exists());
}

#[test]
fn invalid_capacity_does_not_create_or_lock_fixture() {
    let f = Fixture::new();
    let mut cap = capacity();
    cap.amount.ram = u64::MAX;
    assert!(matches!(
        BudgetOwner::initialize(&f.0, cap, &[(P, S)]),
        Err(Error::Invalid)
    ));
    assert!(!f.0.join("fixture.sqlite").exists());
    assert!(!f.0.join("owner.lock").exists());
    assert!(BudgetOwner::initialize(&f.0, capacity(), &[(P, S)]).is_ok());
}

#[test]
fn opening_additional_wave_rechecks_private_database_aliases() {
    let f = Fixture::new();
    let mut owner = BudgetOwner::initialize(&f.0, capacity(), &[(P, S)]).unwrap();
    let target = f.0.join("target");
    fs::write(&target, b"untouched").unwrap();
    let sidecar = f.0.join("fixture.sqlite-journal");
    symlink(&target, &sidecar).unwrap();
    assert!(matches!(
        owner.wave(runtime(), P, S),
        Err(AdmissionError::Storage(Error::Invalid))
    ));
    assert_eq!(fs::read(&target).unwrap(), b"untouched");
    fs::remove_file(sidecar).unwrap();
    let alias = f.0.join("alias");
    fs::hard_link(f.0.join("fixture.sqlite"), &alias).unwrap();
    assert!(matches!(
        owner.wave(runtime(), P, S),
        Err(AdmissionError::Storage(Error::Invalid))
    ));
    fs::remove_file(alias).unwrap();
    assert!(owner.wave(runtime(), P, S).is_ok());
}

#[test]
fn one_live_runtime_per_session_even_before_durable_admission() {
    let f = Fixture::new();
    let mut owner = BudgetOwner::initialize(&f.0, capacity(), &[(P, S), (Q, T)]).unwrap();
    let a = owner.wave(runtime(), P, S).unwrap();
    assert!(matches!(
        owner.wave(runtime(), P, S),
        Err(AdmissionError::Busy)
    ));
    let b = owner.wave(runtime(), Q, T).unwrap();
    assert!(owner.pending().unwrap().is_empty());
    drop(a);
    let replacement = owner.wave(runtime(), P, S).unwrap();
    assert!(matches!(
        owner.wave(runtime(), P, S),
        Err(AdmissionError::Busy)
    ));
    drop(replacement);
    drop(b);
    assert!(owner.wave(runtime(), P, S).is_ok());
}

#[test]
fn durable_policy_refuses_contradictory_session_and_survives_restart() {
    let f = Fixture::new();
    let mut owner = BudgetOwner::initialize(&f.0, capacity(), &[(P, S), (Q, T)]).unwrap();
    let first = owner.policy().unwrap();
    assert_eq!(first.generation, 1);
    assert!(first.local_only);
    let mut a = owner.wave(runtime(), P, S).unwrap();
    let mut b = owner.wave(runtime(), Q, T).unwrap();
    let m = manifest();
    let id = identity(P, S, 7);
    let other = identity(Q, T, 8);
    a.prepare(
        "one",
        vec![worker(&m)],
        BTreeMap::from([("a".into(), id)]),
        100,
    )
    .unwrap();
    let mut wrong = worker(&m);
    wrong.current.policy.local_only = false;
    assert!(matches!(
        b.prepare(
            "two",
            vec![wrong],
            BTreeMap::from([("a".into(), other)]),
            100
        ),
        Err(AdmissionError::Storage(Error::Conflict))
    ));
    assert_eq!(b.snapshot().reserved, Amount::default());
    assert_eq!(owner.pending().unwrap()[0].policy, first);
    let next = PolicyStamp {
        generation: 2,
        local_only: false,
    };
    assert_eq!(owner.advance_policy(next), Err(Error::Busy));
    drop(a);
    drop(b);
    assert_eq!(owner.advance_policy(next), Err(Error::Busy));
    owner
        .observe_drained(S, id.attempt, &[(id.worker, id.connection)])
        .unwrap();
    owner.advance_policy(next).unwrap();
    assert_eq!(owner.advance_policy(first), Err(Error::Conflict));
    drop(owner);
    let mut owner = BudgetOwner::reopen(&f.0).unwrap();
    assert_eq!(owner.policy().unwrap(), next);
    let mut b = owner.wave(runtime(), Q, T).unwrap();
    let mut fresh = worker(&m);
    fresh.current.policy = next;
    b.prepare(
        "two",
        vec![fresh],
        BTreeMap::from([("a".into(), other)]),
        100,
    )
    .unwrap();
    assert_eq!(owner.pending().unwrap()[0].policy, next);
}

#[test]
fn durable_owner_stop_blocks_all_prepared_sessions_and_survives_reopen() {
    let f = Fixture::new();
    let mut owner = BudgetOwner::initialize(&f.0, capacity(), &[(P, S), (Q, T)]).unwrap();
    let mut a = owner.wave(runtime(), P, S).unwrap();
    let mut b = owner.wave(runtime(), Q, T).unwrap();
    let m = manifest();
    let id = identity(P, S, 7);
    let other = identity(Q, T, 8);
    let ka = a
        .prepare(
            "one",
            vec![worker(&m)],
            BTreeMap::from([("a".into(), id)]),
            100,
        )
        .unwrap();
    let kb = b
        .prepare(
            "two",
            vec![worker(&m)],
            BTreeMap::from([("a".into(), other)]),
            100,
        )
        .unwrap();
    owner.stop_all().unwrap();
    owner.stop_all().unwrap();
    assert!(owner.stopped().unwrap());
    assert!(a.stopped() && b.stopped());
    assert_eq!(
        a.bind(&ka[0], &worker(&m).current, id, 101),
        Err(AdmissionError::OwnerStopped)
    );
    assert_eq!(
        b.tick(101, worker(&m).current.policy),
        Err(AdmissionError::OwnerStopped)
    );
    assert_eq!(owner.usage().unwrap().held_and_charged, capacity());
    a.void_unstarted(&ka[0], id).unwrap();
    a.finish().unwrap();
    b.void_unstarted(&kb[0], other).unwrap();
    b.finish().unwrap();
    drop(a);
    drop(b);
    drop(owner);
    let mut owner = BudgetOwner::reopen(&f.0).unwrap();
    assert!(owner.stopped().unwrap());
    assert!(owner.pending().unwrap().is_empty());
    assert_eq!(owner.usage().unwrap().held_and_charged.amount.generated, 32);
    assert!(matches!(
        owner.wave(runtime(), P, S),
        Err(AdmissionError::OwnerStopped)
    ));
    assert_eq!(
        owner.advance_policy(PolicyStamp {
            generation: 2,
            local_only: true,
        }),
        Err(Error::Conflict)
    );
}

#[test]
fn durable_stop_refuses_new_claim_even_through_raw_fixture_adapter() {
    let f = Fixture::new();
    let mut owner = BudgetOwner::initialize(&f.0, capacity(), &[(P, S)]).unwrap();
    owner.stop_all().unwrap();
    let db = rusqlite::Connection::open(f.0.join("fixture.sqlite")).unwrap();
    assert!(db.execute("DELETE FROM harness_owner_stop", []).is_err());
    assert!(db
        .execute("INSERT OR REPLACE INTO harness_owner_stop VALUES(1)", [])
        .is_err());
    let mut store =
        jarvis_store_fixture::replay::guarded::budgeted::BudgetStore::reopen(db).unwrap();
    let id = identity(P, S, 7);
    assert_eq!(
        store.claim_wave(
            P,
            S,
            "one",
            id.attempt,
            &[(id.worker, id.connection)],
            demand()
        ),
        Err(Error::Conflict)
    );
    assert!(store.pending().unwrap().is_empty());
}

#[test]
fn owner_stop_suppresses_reported_success_but_allows_exact_cleanup() {
    let f = Fixture::new();
    let mut owner = BudgetOwner::initialize(&f.0, capacity(), &[(P, S)]).unwrap();
    let mut wave = owner.wave(runtime(), P, S).unwrap();
    let m = manifest();
    let id = identity(P, S, 7);
    let current = worker(&m).current;
    let mut adapter = Adapter::new(id, &m, &current, &m.supported).unwrap();
    adapter.initialized(id, &current, 0, 1, false).unwrap();
    adapter.begin_session(id, &current).unwrap();
    adapter
        .session_created(id, &current, 1, "fixture_1")
        .unwrap();
    let keys = wave
        .prepare(
            "one",
            vec![worker(&m)],
            BTreeMap::from([("a".into(), id)]),
            100,
        )
        .unwrap();
    let key = &keys[0];
    wave.bind_acp_v1(key, &current, id, &adapter, 100).unwrap();
    wave.dispatch_acp_v1(key, &current, id, &adapter, 100)
        .unwrap();
    wave.record_acp_v1(
        key,
        &current,
        101,
        &mut adapter,
        Ingress {
            source: id,
            observation: Observation::PromptSent,
        },
    )
    .unwrap();
    wave.record_acp_v1(
        key,
        &current,
        102,
        &mut adapter,
        Ingress {
            source: id,
            observation: Observation::Result {
                rpc_id: 2,
                reason: StopReason::EndTurn,
            },
        },
    )
    .unwrap();
    owner.stop_all().unwrap();
    assert_eq!(wave.snapshot().reserved, demand());
    assert_eq!(
        wave.settle(key, &current, 103, id, Some((2, 3))),
        Ok(ResultState::NoPublication)
    );
    assert_eq!(owner.pending().unwrap().len(), 1);
    wave.finish().unwrap();
    assert!(owner.pending().unwrap().is_empty());
    assert_eq!(owner.usage().unwrap().held_and_charged.amount.generated, 16);
}

#[test]
fn failed_durable_stop_write_closes_current_gate_and_can_be_retried() {
    let f = Fixture::new();
    let mut owner = BudgetOwner::initialize(&f.0, capacity(), &[(P, S)]).unwrap();
    let mut wave = owner.wave(runtime(), P, S).unwrap();
    let m = manifest();
    let id = identity(P, S, 7);
    let keys = wave
        .prepare(
            "one",
            vec![worker(&m)],
            BTreeMap::from([("a".into(), id)]),
            100,
        )
        .unwrap();
    let blocker = rusqlite::Connection::open(f.0.join("fixture.sqlite")).unwrap();
    blocker.execute_batch("BEGIN IMMEDIATE;").unwrap();
    assert_eq!(owner.stop_all(), Err(Error::Database));
    assert!(owner.stopped().unwrap());
    assert!(wave.stopped());
    assert_eq!(
        wave.bind(&keys[0], &worker(&m).current, id, 101),
        Err(AdmissionError::OwnerStopped)
    );
    assert_eq!(wave.snapshot().reserved, demand());
    blocker.execute_batch("ROLLBACK;").unwrap();
    owner.stop_all().unwrap();
    wave.void_unstarted(&keys[0], id).unwrap();
    wave.finish().unwrap();
    drop(wave);
    drop(owner);
    assert!(BudgetOwner::reopen(&f.0).unwrap().stopped().unwrap());
}

#[test]
fn additional_wave_refuses_same_path_database_replacement() {
    let f = Fixture::new();
    let mut owner = BudgetOwner::initialize(&f.0, capacity(), &[(P, S), (Q, T)]).unwrap();
    let first = owner.wave(runtime(), P, S).unwrap();
    let path = f.0.join("fixture.sqlite");
    let original = f.0.join("original.sqlite");
    fs::rename(&path, &original).unwrap();
    fs::copy(&original, &path).unwrap();
    assert!(matches!(
        owner.wave(runtime(), Q, T),
        Err(AdmissionError::Storage(Error::Invalid))
    ));
    fs::remove_file(&path).unwrap();
    fs::rename(&original, &path).unwrap();
    assert!(owner.wave(runtime(), Q, T).is_ok());
    drop(first);
}

#[test]
fn additional_wave_refuses_replaced_owner_lock() {
    let f = Fixture::new();
    let mut owner = BudgetOwner::initialize(&f.0, capacity(), &[(P, S)]).unwrap();
    let path = f.0.join("owner.lock");
    let original = f.0.join("original.lock");
    fs::rename(&path, &original).unwrap();
    fs::copy(&original, &path).unwrap();
    assert!(matches!(
        owner.wave(runtime(), P, S),
        Err(AdmissionError::Storage(Error::Invalid))
    ));
    fs::remove_file(&path).unwrap();
    fs::rename(&original, &path).unwrap();
    assert!(owner.wave(runtime(), P, S).is_ok());
}

#[test]
fn owner_sidecar_preflight_rejects_reads_and_writes_before_sqlite() {
    let f = Fixture::new();
    let mut owner = BudgetOwner::initialize(&f.0, capacity(), &[(P, S)]).unwrap();
    let target = f.0.join("outside-marker");
    fs::write(&target, b"untouched").unwrap();
    let sidecar = f.0.join("fixture.sqlite-journal");
    symlink(&target, &sidecar).unwrap();
    assert!(matches!(owner.usage(), Err(Error::Invalid)));
    assert!(matches!(owner.policy(), Err(Error::Invalid)));
    assert!(matches!(owner.pending(), Err(Error::Invalid)));
    assert!(matches!(owner.stopped(), Err(Error::Invalid)));
    assert_eq!(
        owner.advance_policy(PolicyStamp {
            generation: 2,
            local_only: true,
        }),
        Err(Error::Invalid)
    );
    let id = identity(P, S, 7);
    assert_eq!(
        owner.observe_drained(S, id.attempt, &[(id.worker, id.connection)]),
        Err(Error::Invalid)
    );
    assert_eq!(owner.stop_all(), Err(Error::Invalid));
    assert!(owner.stopped().unwrap());
    assert_eq!(fs::read(&target).unwrap(), b"untouched");
    fs::remove_file(&sidecar).unwrap();
    owner.stop_all().unwrap();
    drop(owner);
    assert!(BudgetOwner::reopen(&f.0).unwrap().stopped().unwrap());
}

#[test]
fn replaced_database_refuses_owner_inspection_before_sqlite() {
    let f = Fixture::new();
    let owner = BudgetOwner::initialize(&f.0, capacity(), &[(P, S)]).unwrap();
    let path = f.0.join("fixture.sqlite");
    let original = f.0.join("original.sqlite");
    fs::rename(&path, &original).unwrap();
    fs::copy(&original, &path).unwrap();
    assert!(matches!(owner.usage(), Err(Error::Invalid)));
    assert!(matches!(owner.policy(), Err(Error::Invalid)));
    assert!(matches!(owner.pending(), Err(Error::Invalid)));
    fs::remove_file(&path).unwrap();
    fs::rename(&original, &path).unwrap();
    assert!(owner.usage().is_ok());
}

#[test]
fn owned_wave_path_failure_preserves_durable_barrier_and_allows_retry() {
    let f = Fixture::new();
    let mut owner = BudgetOwner::initialize(&f.0, capacity(), &[(P, S)]).unwrap();
    let mut wave = owner.wave(runtime(), P, S).unwrap();
    let m = manifest();
    let id = identity(P, S, 7);
    let keys = wave
        .prepare(
            "one",
            vec![worker(&m)],
            BTreeMap::from([("a".into(), id)]),
            100,
        )
        .unwrap();
    let target = f.0.join("outside-marker");
    fs::write(&target, b"untouched").unwrap();
    let sidecar = f.0.join("fixture.sqlite-journal");
    symlink(&target, &sidecar).unwrap();
    assert!(matches!(
        wave.durable_usage(),
        Err(AdmissionError::Storage(Error::Invalid))
    ));
    assert_eq!(
        wave.bind(&keys[0], &worker(&m).current, id, 101),
        Err(AdmissionError::Storage(Error::Invalid))
    );
    assert!(wave.stopped());
    assert_eq!(wave.snapshot().reserved, demand());
    wave.void_unstarted(&keys[0], id).unwrap();
    assert_eq!(wave.finish(), Err(AdmissionError::Storage(Error::Invalid)));
    assert_eq!(fs::read(&target).unwrap(), b"untouched");
    fs::remove_file(&sidecar).unwrap();
    assert_eq!(owner.pending().unwrap().len(), 1);
    assert_eq!(owner.usage().unwrap().held_and_charged.amount.ram, 16);
    wave.finish().unwrap();
    assert!(owner.pending().unwrap().is_empty());
    assert_eq!(owner.usage().unwrap().held_and_charged.amount.ram, 0);
}

#[test]
fn owned_wave_retains_path_identity_after_owner_drop() {
    let f = Fixture::new();
    let mut owner = BudgetOwner::initialize(&f.0, capacity(), &[(P, S)]).unwrap();
    let mut wave = owner.wave(runtime(), P, S).unwrap();
    drop(owner);
    assert!(matches!(BudgetOwner::reopen(&f.0), Err(Error::Busy)));
    let path = f.0.join("owner.lock");
    let original = f.0.join("original.lock");
    fs::rename(&path, &original).unwrap();
    fs::copy(&original, &path).unwrap();
    let m = manifest();
    let id = identity(P, S, 7);
    assert!(matches!(
        wave.prepare(
            "one",
            vec![worker(&m)],
            BTreeMap::from([("a".into(), id)]),
            100,
        ),
        Err(AdmissionError::Storage(Error::Invalid))
    ));
    assert!(wave.stopped());
    assert_eq!(wave.snapshot().reserved, Amount::default());
    fs::remove_file(&path).unwrap();
    fs::rename(&original, &path).unwrap();
    drop(wave);
    let mut recovered = BudgetOwner::reopen(&f.0).unwrap();
    assert!(recovered.pending().unwrap().is_empty());
    assert!(recovered.wave(runtime(), P, S).is_ok());
}

#[test]
fn cooperating_parallel_waves_and_owner_reads_do_not_false_stop() {
    for _ in 0..8 {
        let f = Fixture::new();
        let mut owner = BudgetOwner::initialize(&f.0, capacity(), &[(P, S), (Q, T)]).unwrap();
        let a = owner.wave(runtime(), P, S).unwrap();
        let b = owner.wave(runtime(), Q, T).unwrap();
        let start = std::sync::Barrier::new(3);
        std::thread::scope(|scope| {
            let mut handles = Vec::new();
            for (mut wave, id, label) in [
                (a, identity(P, S, 7), "one"),
                (b, identity(Q, T, 8), "two"),
            ] {
                let start = &start;
                handles.push(scope.spawn(move || {
                    let m = manifest();
                    start.wait();
                    let keys = wave
                        .prepare(
                            label,
                            vec![worker(&m)],
                            BTreeMap::from([("a".into(), id)]),
                            100,
                        )
                        .unwrap();
                    assert!(!wave.stopped());
                    wave.bind(&keys[0], &worker(&m).current, id, 101)
                        .unwrap();
                    assert!(wave.durable_usage().unwrap().is_some());
                    wave.stop();
                    wave.void_unstarted(&keys[0], id).unwrap();
                    wave.finish().unwrap();
                }));
            }
            start.wait();
            for _ in 0..64 {
                assert!(!owner.stopped().unwrap());
                assert!(owner.policy().unwrap().local_only);
                assert!(owner.pending().unwrap().len() <= 2);
                assert!(owner.usage().unwrap().held_and_charged.workers <= 2);
                std::thread::yield_now();
            }
            for handle in handles {
                handle.join().unwrap();
            }
        });
        assert!(owner.pending().unwrap().is_empty());
        let usage = owner.usage().unwrap().held_and_charged;
        assert_eq!(usage.amount.ram, 0);
        assert_eq!(usage.amount.vram, 0);
        assert_eq!(usage.workers, 0);
        assert_eq!(usage.amount.generated, capacity().amount.generated);
        assert_eq!(usage.amount.prompt, capacity().amount.prompt);
        assert!(!owner.stopped().unwrap());
    }
}

#[test]
fn optional_sidecars_still_reject_symlinks_hardlinks_and_public_files() {
    use std::os::unix::fs::PermissionsExt;

    let f = Fixture::new();
    let owner = BudgetOwner::initialize(&f.0, capacity(), &[(P, S)]).unwrap();
    let target = f.0.join("outside-marker");
    fs::write(&target, b"untouched").unwrap();
    fs::set_permissions(&target, fs::Permissions::from_mode(0o600)).unwrap();
    for name in [
        "fixture.sqlite-journal",
        "fixture.sqlite-wal",
        "fixture.sqlite-shm",
    ] {
        let path = f.0.join(name);
        symlink(&target, &path).unwrap();
        assert!(matches!(owner.usage(), Err(Error::Invalid)), "{name}");
        fs::remove_file(&path).unwrap();

        fs::hard_link(&target, &path).unwrap();
        assert!(matches!(owner.usage(), Err(Error::Invalid)), "{name}");
        fs::remove_file(&path).unwrap();

        fs::write(&path, b"invalid fixture").unwrap();
        fs::set_permissions(&path, fs::Permissions::from_mode(0o644)).unwrap();
        assert!(matches!(owner.usage(), Err(Error::Invalid)), "{name}");
        fs::remove_file(&path).unwrap();

        assert_eq!(fs::read(&target).unwrap(), b"untouched");
        assert!(owner.usage().is_ok());
    }
}
