// SPDX-License-Identifier: AGPL-3.0-only
use jarvis_core::acp_v1::{Adapter, Ingress, Observation, StopReason};
use jarvis_core::budget::{self, Amount, Demand};
use jarvis_core::harness::{self, Capability, Event, Kind, Manifest, Protocol, Route};
use jarvis_core::harness_wave::{Current, PolicyStamp, ResultState, Worker};
use jarvis_core::host_pool::{Error, Limits, Pool, Spec};
use jarvis_core::synthetic_transport::Identity;
use std::collections::{BTreeMap, BTreeSet};

fn amount(ram: u64, vram: u64, generated: u64, prompt: u64) -> Amount {
    Amount {
        ram,
        vram,
        generated,
        prompt,
    }
}

fn spec(name: &str, session: u8, cap: Amount) -> Spec {
    Spec {
        name: name.into(),
        project: [1; 32],
        session: [session; 32],
        capacity: cap,
        now: 100,
        total_ns: 100,
        worker_ns: 20,
    }
}

fn manifest() -> Manifest {
    Manifest {
        kind: Kind::OpenCode,
        protocol: Protocol::OpenCodeV1,
        pin: [1; 32],
        supported: BTreeSet::from([Capability::Chat]),
        route: Route::Local,
    }
}

fn current(m: &Manifest) -> Current<'_> {
    Current {
        manifest: m,
        allowed: &m.supported,
        policy: PolicyStamp {
            generation: 1,
            local_only: true,
        },
    }
}

fn worker<'a>(name: &str, m: &'a Manifest, cap: Amount) -> Worker<'a> {
    Worker {
        demand: Demand {
            worker: name.into(),
            amount: cap,
        },
        plan: harness::negotiate(m, m, &m.supported, &m.supported, true).unwrap(),
        current: current(m),
    }
}

#[test]
fn partitions_across_sessions_share_all_four_capacity_dimensions() {
    let cap = amount(16, 8, 16, 112);
    let mut p = Pool::new(amount(32, 16, 32, 224)).unwrap();
    let a = p.admit(spec("a", 2, cap)).unwrap();
    let b = p.admit(spec("b", 3, cap)).unwrap();
    assert_eq!(p.snapshot().reserved, amount(32, 16, 32, 224));
    assert_eq!(p.session_snapshot(&a).unwrap().capacity, cap);
    assert_eq!(p.session_snapshot(&b).unwrap().capacity, cap);
    assert_eq!(
        p.admit(spec("c", 4, cap)).unwrap_err(),
        Error::Budget(budget::Error::Exhausted)
    );
    assert!(!p.stopped());
}

#[test]
fn concurrent_workers_keep_partition_until_exact_retirement() {
    let cap = amount(16, 8, 16, 112);
    let mut p = Pool::new(amount(32, 16, 32, 224)).unwrap();
    let a = p.admit(spec("a", 2, cap)).unwrap();
    let b = p.admit(spec("b", 3, cap)).unwrap();
    let m = manifest();
    let ka = p
        .reserve(&a, "one", vec![worker("x", &m, cap)], 100)
        .unwrap();
    let kb = p
        .reserve(&b, "one", vec![worker("x", &m, cap)], 100)
        .unwrap();
    p.dispatch(&a, &ka[0], &current(&m), 100).unwrap();
    p.dispatch(&b, &kb[0], &current(&m), 100).unwrap();
    assert_eq!(p.retire(&a), Err(Error::Busy));
    p.record(&a, &ka[0], &current(&m), 101, 1, Event::Started)
        .unwrap();
    p.record(&a, &ka[0], &current(&m), 102, 2, Event::ReportedDone)
        .unwrap();
    assert_eq!(p.retire(&a), Err(Error::Busy));
    assert_eq!(
        p.settle(&a, &ka[0], &current(&m), 103, Some((8, 14))),
        Ok(ResultState::MeasuredReport)
    );
    assert_eq!(p.snapshot().reserved, amount(32, 16, 32, 224));
    p.retire(&a).unwrap();
    assert_eq!(p.snapshot().reserved, cap);
    assert_eq!(p.snapshot().spent, amount(0, 0, 8, 14));
    let mut later = spec("c", 4, cap);
    later.now = 103;
    assert_eq!(
        p.admit(later).unwrap_err(),
        Error::Budget(budget::Error::Exhausted)
    );
    assert_eq!(p.session_snapshot(&b).unwrap().reserved, cap);
}

#[test]
fn unknown_usage_charges_ceiling_after_retirement() {
    let cap = amount(16, 8, 16, 112);
    let mut p = Pool::new(cap).unwrap();
    let a = p.admit(spec("a", 2, cap)).unwrap();
    let m = manifest();
    let keys = p
        .reserve(&a, "one", vec![worker("x", &m, cap)], 100)
        .unwrap();
    p.dispatch(&a, &keys[0], &current(&m), 100).unwrap();
    p.stop_session(&a).unwrap();
    assert_eq!(p.retire(&a), Err(Error::Busy));
    p.settle(&a, &keys[0], &current(&m), 101, None).unwrap();
    p.retire(&a).unwrap();
    assert_eq!(p.snapshot().spent, amount(0, 0, 16, 112));
    assert_eq!(p.snapshot().reserved, Amount::default());
}

#[test]
fn global_shrink_stops_both_sessions_but_retains_partitions() {
    let cap = amount(16, 8, 16, 112);
    let mut p = Pool::new(amount(32, 16, 32, 224)).unwrap();
    let a = p.admit(spec("a", 2, cap)).unwrap();
    let b = p.admit(spec("b", 3, cap)).unwrap();
    let m = manifest();
    let ka = p
        .reserve(&a, "one", vec![worker("x", &m, cap)], 100)
        .unwrap();
    let kb = p
        .reserve(&b, "one", vec![worker("x", &m, cap)], 100)
        .unwrap();
    p.dispatch(&a, &ka[0], &current(&m), 100).unwrap();
    p.resize_memory(31, 16).unwrap();
    assert!(p.stopped());
    assert_eq!(p.snapshot().reserved, amount(32, 16, 32, 224));
    assert!(p.dispatch(&b, &kb[0], &current(&m), 101).is_err());
    assert_eq!(p.retire(&a), Err(Error::Busy));
    p.void_unstarted(&b, &kb[0]).unwrap();
    p.retire(&b).unwrap();
    assert_eq!(p.snapshot().reserved, cap);
    assert_eq!(
        p.settle(&a, &ka[0], &current(&m), 102, Some((1, 2))),
        Ok(ResultState::NoPublication)
    );
    p.retire(&a).unwrap();
    assert_eq!(p.snapshot().reserved, Amount::default());
    assert_eq!(p.admit(spec("c", 4, cap)).unwrap_err(), Error::Closed);
}

#[test]
fn foreign_session_and_reused_scope_never_release_or_reopen() {
    let cap = amount(16, 8, 16, 112);
    let mut p = Pool::new(cap).unwrap();
    let mut other = Pool::new(cap).unwrap();
    let a = p.admit(spec("a", 2, cap)).unwrap();
    let foreign = other.admit(spec("a", 2, cap)).unwrap();
    assert_eq!(p.retire(&foreign), Err(Error::Foreign));
    assert_eq!(p.snapshot().reserved, cap);
    p.retire(&a).unwrap();
    assert_eq!(p.retire(&a), Err(Error::Foreign));
    assert_eq!(
        p.admit(spec("renamed", 2, cap)).unwrap_err(),
        Error::Duplicate
    );
    assert!(p.admit(spec("a", 3, cap)).is_err());
}

#[test]
fn global_worker_limit_applies_across_session_partitions() {
    let cap = amount(10, 0, 10, 10);
    let mut p = Pool::new(amount(20, 0, 20, 20)).unwrap();
    let a = p.admit(spec("a", 2, cap)).unwrap();
    let b = p.admit(spec("b", 3, cap)).unwrap();
    let m = manifest();
    let small = amount(1, 0, 1, 1);
    let workers = (0..10)
        .map(|i| worker(&format!("w{i}"), &m, small))
        .collect();
    p.reserve(&a, "one", workers, 100).unwrap();
    assert_eq!(p.worker_count(), 10);
    assert!(matches!(
        p.reserve(&b, "one", vec![worker("x", &m, small)], 100),
        Err(Error::Limit)
    ));
    assert_eq!(p.session_snapshot(&b).unwrap().reserved, Amount::default());
}

fn acp_manifest() -> Manifest {
    let mut m = manifest();
    m.protocol = Protocol::AcpV1;
    m.supported.insert(Capability::Cancel);
    m
}

fn source(session: u8, attempt: u8) -> Identity {
    Identity {
        project: [1; 32],
        session: [session; 32],
        attempt: [attempt; 32],
        worker: [4; 32],
        connection: [5; 32],
    }
}

fn ready(m: &Manifest, source: Identity) -> Adapter {
    let mut a = Adapter::new(source, m, &current(m), &m.supported).unwrap();
    a.initialized(source, &current(m), 0, 1, false).unwrap();
    a.begin_session(source, &current(m)).unwrap();
    a.session_created(source, &current(m), 1, "sess_1").unwrap();
    a
}

fn ingress(source: Identity, observation: Observation<'_>) -> Ingress<'_> {
    Ingress {
        source,
        observation,
    }
}

#[test]
fn typed_acp_and_local_worker_share_parent_and_exact_cleanup() {
    let cap = amount(16, 8, 16, 112);
    let mut p = Pool::new(amount(32, 16, 32, 224)).unwrap();
    let a = p.admit(spec("a", 2, cap)).unwrap();
    let b = p.admit(spec("b", 3, cap)).unwrap();
    let m = acp_manifest();
    let local = manifest();
    let id = source(2, 8);
    let mut adapter = ready(&m, id);
    let keys = p
        .reserve_with_transport(
            &a,
            "one",
            vec![worker("x", &m, cap)],
            BTreeMap::from([("x".into(), id)]),
            100,
        )
        .unwrap();
    let peers = p
        .reserve(&b, "one", vec![worker("x", &local, cap)], 100)
        .unwrap();
    p.bind_acp_v1(&a, &keys[0], &current(&m), id, &adapter, 100)
        .unwrap();
    assert!(p.dispatch(&a, &keys[0], &current(&m), 100).is_err());
    p.dispatch_acp_v1(&a, &keys[0], &current(&m), id, &adapter, 100)
        .unwrap();
    p.dispatch(&b, &peers[0], &current(&local), 100).unwrap();
    p.record_acp_v1(
        &a,
        &keys[0],
        &current(&m),
        101,
        &mut adapter,
        ingress(id, Observation::PromptSent),
    )
    .unwrap();
    assert!(p
        .record_acp_v1(
            &b,
            &keys[0],
            &current(&m),
            102,
            &mut adapter,
            ingress(id, Observation::Fault),
        )
        .is_err());
    p.record_acp_v1(
        &a,
        &keys[0],
        &current(&m),
        102,
        &mut adapter,
        ingress(
            id,
            Observation::Result {
                rpc_id: 2,
                reason: StopReason::EndTurn,
            },
        ),
    )
    .unwrap();
    assert_eq!(p.retire(&a), Err(Error::Busy));
    assert!(p.settle(&a, &keys[0], &current(&m), 103, None).is_err());
    assert_eq!(
        p.settle_transport(&a, &keys[0], &current(&m), 103, id, Some((2, 3))),
        Ok(ResultState::MeasuredReport)
    );
    p.retire(&a).unwrap();
    assert_eq!(p.snapshot().spent, amount(0, 0, 2, 3));
    assert_eq!(p.session_snapshot(&b).unwrap().reserved, cap);
}

#[test]
fn cancelled_acp_session_does_not_release_other_partition() {
    let cap = amount(16, 8, 16, 112);
    let mut p = Pool::new(amount(32, 16, 32, 224)).unwrap();
    let a = p.admit(spec("a", 2, cap)).unwrap();
    let b = p.admit(spec("b", 3, cap)).unwrap();
    let m = acp_manifest();
    let id = source(2, 8);
    let mut adapter = ready(&m, id);
    let keys = p
        .reserve_with_transport(
            &a,
            "one",
            vec![worker("x", &m, cap)],
            BTreeMap::from([("x".into(), id)]),
            100,
        )
        .unwrap();
    p.bind_acp_v1(&a, &keys[0], &current(&m), id, &adapter, 100)
        .unwrap();
    p.dispatch_acp_v1(&a, &keys[0], &current(&m), id, &adapter, 100)
        .unwrap();
    p.record_acp_v1(
        &a,
        &keys[0],
        &current(&m),
        101,
        &mut adapter,
        ingress(id, Observation::PromptSent),
    )
    .unwrap();
    assert!(p
        .cancel_acp_v1(&a, &keys[0], id, &mut adapter)
        .unwrap()
        .sends_cancel());
    assert_eq!(p.retire(&a), Err(Error::Busy));
    assert_eq!(p.snapshot().reserved, amount(32, 16, 32, 224));
    assert_eq!(
        p.settle_transport(&a, &keys[0], &current(&m), 102, id, None),
        Ok(ResultState::NoPublication)
    );
    p.retire(&a).unwrap();
    assert_eq!(p.snapshot().spent, amount(0, 0, 16, 112));
    assert_eq!(p.session_snapshot(&b).unwrap().capacity, cap);
    assert!(!p.stopped());
}

#[test]
fn pool_refuses_unreviewed_acp_v2_before_worker_reservation() {
    let cap = amount(16, 8, 16, 112);
    let mut p = Pool::new(cap).unwrap();
    let a = p.admit(spec("a", 2, cap)).unwrap();
    let mut m = acp_manifest();
    m.protocol = Protocol::AcpV2;
    assert!(matches!(
        p.reserve_with_transport(
            &a,
            "one",
            vec![worker("x", &m, cap)],
            BTreeMap::from([("x".into(), source(2, 8))]),
            100,
        ),
        Err(Error::Unsupported)
    ));
    assert_eq!(p.session_snapshot(&a).unwrap().reserved, Amount::default());
}

#[test]
fn global_policy_change_stops_every_live_partition_without_release() {
    let cap = amount(16, 8, 16, 112);
    let mut p = Pool::new(amount(32, 16, 32, 224)).unwrap();
    let a = p.admit(spec("a", 2, cap)).unwrap();
    let b = p.admit(spec("b", 3, cap)).unwrap();
    let m = manifest();
    let ka = p
        .reserve(&a, "one", vec![worker("x", &m, cap)], 100)
        .unwrap();
    let kb = p
        .reserve(&b, "one", vec![worker("x", &m, cap)], 100)
        .unwrap();
    p.dispatch(&a, &ka[0], &current(&m), 100).unwrap();
    p.dispatch(&b, &kb[0], &current(&m), 100).unwrap();
    let mut changed = current(&m);
    changed.policy.generation = 2;
    assert_eq!(p.tick(101, changed.policy), Err(Error::PolicyDrift));
    assert!(p.stopped());
    assert_eq!(p.snapshot().reserved, amount(32, 16, 32, 224));
    for (session, keys) in [(&a, &ka), (&b, &kb)] {
        assert_eq!(
            p.settle(session, &keys[0], &changed, 102, None),
            Ok(ResultState::NoPublication)
        );
        p.retire(session).unwrap();
    }
    assert_eq!(p.snapshot().reserved, Amount::default());
}

#[test]
fn distinct_session_cannot_admit_contradictory_policy() {
    let cap = amount(16, 8, 16, 112);
    let mut p = Pool::new(amount(32, 16, 32, 224)).unwrap();
    let a = p.admit(spec("a", 2, cap)).unwrap();
    let b = p.admit(spec("b", 3, cap)).unwrap();
    let m = manifest();
    p.reserve(&a, "one", vec![worker("x", &m, cap)], 100)
        .unwrap();
    let mut wrong = worker("x", &m, cap);
    wrong.current.policy.local_only = false;
    assert!(matches!(
        p.reserve(&b, "one", vec![wrong], 100),
        Err(Error::PolicyDrift)
    ));
    assert_eq!(p.session_snapshot(&b).unwrap().reserved, Amount::default());
    assert!(!p.stopped());
}

#[test]
fn global_heartbeat_isolates_worker_timeout_and_keeps_all_partitions() {
    let cap = amount(16, 8, 16, 112);
    let mut p = Pool::new(amount(32, 16, 32, 224)).unwrap();
    let a = p.admit(spec("a", 2, cap)).unwrap();
    let mut long = spec("b", 3, cap);
    long.worker_ns = 40;
    let b = p.admit(long).unwrap();
    let m = manifest();
    let ka = p
        .reserve(&a, "one", vec![worker("x", &m, cap)], 100)
        .unwrap();
    let kb = p
        .reserve(&b, "one", vec![worker("x", &m, cap)], 100)
        .unwrap();
    p.dispatch(&a, &ka[0], &current(&m), 100).unwrap();
    p.dispatch(&b, &kb[0], &current(&m), 100).unwrap();
    assert!(p.tick(120, current(&m).policy).is_err());
    assert!(!p.stopped());
    assert_eq!(p.snapshot().reserved, amount(32, 16, 32, 224));
    p.record(&b, &kb[0], &current(&m), 121, 1, Event::Started)
        .unwrap();
    assert!(p
        .record(&a, &ka[0], &current(&m), 121, 1, Event::Started)
        .is_err());
    assert_eq!(
        p.settle(&a, &ka[0], &current(&m), 122, None),
        Ok(ResultState::NoPublication)
    );
    p.retire(&a).unwrap();
    assert_eq!(p.session_snapshot(&b).unwrap().reserved, cap);
}

#[test]
fn heartbeat_regression_stops_pool_without_releasing_partitions() {
    let cap = amount(16, 8, 16, 112);
    let mut p = Pool::new(cap).unwrap();
    let a = p.admit(spec("a", 2, cap)).unwrap();
    let m = manifest();
    p.tick(101, current(&m).policy).unwrap();
    assert_eq!(p.tick(100, current(&m).policy), Err(Error::ClockRegression));
    assert!(p.stopped());
    assert_eq!(p.session_snapshot(&a).unwrap().capacity, cap);
    assert_eq!(p.snapshot().reserved, cap);
}

#[test]
fn configurable_agent_and_session_limits_apply_across_partitions() {
    let cap = amount(16, 8, 16, 112);
    let limits = Limits {
        sessions: 2,
        workers: 1,
    };
    let mut p = Pool::with_limits(amount(48, 24, 48, 336), limits).unwrap();
    let a = p.admit(spec("a", 2, cap)).unwrap();
    let b = p.admit(spec("b", 3, cap)).unwrap();
    assert_eq!(p.admit(spec("c", 4, cap)).unwrap_err(), Error::Limit);
    let m = manifest();
    p.reserve(&a, "one", vec![worker("x", &m, cap)], 100)
        .unwrap();
    assert!(matches!(
        p.reserve(&b, "one", vec![worker("x", &m, cap)], 100),
        Err(Error::Limit)
    ));
    assert_eq!(p.usage().unwrap().limits, limits);
    assert_eq!(p.usage().unwrap().workers, 1);
}

#[test]
fn invalid_limit_change_never_mutates_or_stops() {
    let cap = amount(16, 8, 16, 112);
    let mut p = Pool::new(cap).unwrap();
    let before = p.usage().unwrap();
    for limits in [
        Limits {
            sessions: 0,
            workers: 1,
        },
        Limits {
            sessions: 1,
            workers: 11,
        },
    ] {
        assert_eq!(p.set_limits(limits), Err(Error::InvalidLimits));
        assert_eq!(p.usage().unwrap(), before);
        assert!(!p.stopped());
    }
}

#[test]
fn lowering_worker_limit_never_releases_prepared_or_running_resources() {
    let cap = amount(16, 8, 16, 112);
    let mut p = Pool::new(amount(32, 16, 32, 224)).unwrap();
    let a = p.admit(spec("a", 2, cap)).unwrap();
    let b = p.admit(spec("b", 3, cap)).unwrap();
    let m = manifest();
    let ka = p
        .reserve(&a, "one", vec![worker("x", &m, cap)], 100)
        .unwrap();
    let kb = p
        .reserve(&b, "one", vec![worker("x", &m, cap)], 100)
        .unwrap();
    p.dispatch(&a, &ka[0], &current(&m), 100).unwrap();
    p.set_limits(Limits {
        sessions: 2,
        workers: 1,
    })
    .unwrap();
    assert!(p.stopped());
    assert_eq!(p.usage().unwrap().workers, 2);
    assert_eq!(p.usage().unwrap().worker_reserved, amount(32, 16, 32, 224));
    assert_eq!(p.retire(&a), Err(Error::Busy));
    p.void_unstarted(&b, &kb[0]).unwrap();
    p.retire(&b).unwrap();
    assert_eq!(p.usage().unwrap().worker_reserved, cap);
}

#[test]
fn usage_distinguishes_partition_worker_reservation_and_cumulative_charge() {
    let cap = amount(16, 8, 16, 112);
    let mut p = Pool::new(amount(32, 16, 32, 224)).unwrap();
    let a = p.admit(spec("a", 2, cap)).unwrap();
    let b = p.admit(spec("b", 3, cap)).unwrap();
    let m = manifest();
    let ka = p
        .reserve(&a, "one", vec![worker("x", &m, cap)], 100)
        .unwrap();
    p.dispatch(&a, &ka[0], &current(&m), 100).unwrap();
    p.record(&a, &ka[0], &current(&m), 101, 1, Event::Started)
        .unwrap();
    p.record(&a, &ka[0], &current(&m), 102, 2, Event::ReportedDone)
        .unwrap();
    p.settle(&a, &ka[0], &current(&m), 103, Some((2, 3)))
        .unwrap();
    let before = p.usage().unwrap();
    assert_eq!(before.allocated, amount(32, 16, 32, 224));
    assert_eq!(before.worker_reserved, Amount::default());
    assert_eq!(before.charged, amount(0, 0, 2, 3));
    assert_eq!(before.retired_charges, Amount::default());
    p.retire(&a).unwrap();
    let after = p.usage().unwrap();
    assert_eq!(after.charged, before.charged);
    assert_eq!(after.retired_charges, before.charged);
    assert_eq!(after.allocated, cap);
    assert_eq!(p.session_snapshot(&b).unwrap().capacity, cap);
}

#[test]
fn failed_initial_admission_does_not_pin_global_policy() {
    let cap = amount(16, 8, 16, 112);
    let mut p = Pool::new(amount(32, 16, 32, 224)).unwrap();
    let a = p.admit(spec("a", 2, cap)).unwrap();
    let b = p.admit(spec("b", 3, cap)).unwrap();
    let m = manifest();
    let oversized = worker("x", &m, amount(17, 8, 16, 112));
    assert!(p.reserve(&a, "one", vec![oversized], 100).is_err());
    assert_eq!(p.session_snapshot(&a).unwrap().reserved, Amount::default());
    let mut next = worker("x", &m, cap);
    next.current.policy.generation = 2;
    assert!(p.reserve(&b, "one", vec![next], 100).is_ok());
    assert_eq!(p.worker_count(), 1);
}

#[test]
fn successful_operations_share_one_clock_across_sessions() {
    let cap = amount(16, 8, 16, 112);
    let mut p = Pool::new(amount(32, 16, 32, 224)).unwrap();
    let a = p.admit(spec("a", 2, cap)).unwrap();
    let b = p.admit(spec("b", 3, cap)).unwrap();
    let m = manifest();
    let ka = p
        .reserve(&a, "one", vec![worker("x", &m, cap)], 100)
        .unwrap();
    let kb = p
        .reserve(&b, "one", vec![worker("x", &m, cap)], 100)
        .unwrap();
    p.dispatch(&a, &ka[0], &current(&m), 101).unwrap();
    assert_eq!(
        p.dispatch(&b, &kb[0], &current(&m), 100),
        Err(Error::ClockRegression)
    );
    assert_eq!(p.snapshot().reserved, amount(32, 16, 32, 224));
    p.dispatch(&b, &kb[0], &current(&m), 102).unwrap();
    p.record(&a, &ka[0], &current(&m), 103, 1, Event::Started)
        .unwrap();
    assert_eq!(
        p.record(&b, &kb[0], &current(&m), 102, 1, Event::Started),
        Err(Error::ClockRegression)
    );
    p.record(&b, &kb[0], &current(&m), 103, 1, Event::Started)
        .unwrap();
    assert!(!p.stopped());
}

#[test]
fn stale_cleanup_retains_resources_and_fresh_observation_can_drain() {
    let cap = amount(16, 8, 16, 112);
    let mut p = Pool::new(amount(32, 16, 32, 224)).unwrap();
    let a = p.admit(spec("a", 2, cap)).unwrap();
    let b = p.admit(spec("b", 3, cap)).unwrap();
    let m = manifest();
    let ka = p
        .reserve(&a, "one", vec![worker("x", &m, cap)], 100)
        .unwrap();
    let kb = p
        .reserve(&b, "one", vec![worker("x", &m, cap)], 100)
        .unwrap();
    p.dispatch(&a, &ka[0], &current(&m), 100).unwrap();
    p.stop_session(&a).unwrap();
    p.dispatch(&b, &kb[0], &current(&m), 105).unwrap();
    assert_eq!(
        p.settle(&a, &ka[0], &current(&m), 104, None),
        Err(Error::ClockRegression)
    );
    assert_eq!(p.retire(&a), Err(Error::Busy));
    assert_eq!(
        p.settle(&a, &ka[0], &current(&m), 105, None),
        Ok(ResultState::NoPublication)
    );
    p.retire(&a).unwrap();
    assert_eq!(p.snapshot().reserved, cap);
}

#[test]
fn foreign_worker_and_failed_operation_do_not_advance_shared_clock() {
    let cap = amount(16, 8, 16, 112);
    let mut p = Pool::new(amount(32, 16, 32, 224)).unwrap();
    let a = p.admit(spec("a", 2, cap)).unwrap();
    let b = p.admit(spec("b", 3, cap)).unwrap();
    let m = manifest();
    let ka = p
        .reserve(&a, "one", vec![worker("x", &m, cap)], 100)
        .unwrap();
    let kb = p
        .reserve(&b, "one", vec![worker("x", &m, cap)], 100)
        .unwrap();
    assert!(p.dispatch(&a, &kb[0], &current(&m), 999).is_err());
    p.dispatch(&a, &ka[0], &current(&m), 101).unwrap();
    assert!(p.dispatch(&a, &ka[0], &current(&m), 999).is_err());
    p.dispatch(&b, &kb[0], &current(&m), 101).unwrap();
    assert!(!p.stopped());
}
