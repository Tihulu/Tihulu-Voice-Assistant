// SPDX-License-Identifier: AGPL-3.0-only
use jarvis_core::budget::{self, Amount, Demand};
use jarvis_core::harness::{self, Capability, Event, Kind, Manifest, Protocol, Route};
use jarvis_core::harness_wave::{Current, PolicyStamp, ResultState, Worker};
use jarvis_core::host_pool::{Error, Pool, Spec};
use std::collections::BTreeSet;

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
    assert_eq!(
        p.admit(spec("c", 4, cap)).unwrap_err(),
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
