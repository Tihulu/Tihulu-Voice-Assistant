// SPDX-License-Identifier: AGPL-3.0-only
use jarvis_core::acp_v1::{
    Adapter, CancelObservation, Error, Ingress, Observation, Phase, StopReason, Update,
};
use jarvis_core::budget::{Amount, Demand};
use jarvis_core::harness::{self, Capability, Event, Kind, Manifest, Protocol, Route};
use jarvis_core::harness_wave::{
    self, Current, HarnessWave, PolicyStamp, ResultState, Worker, WorkerKey,
};
use jarvis_core::session::Session;
use jarvis_core::synthetic_transport::{decode, Identity};
use std::collections::{BTreeMap, BTreeSet};

fn manifest() -> Manifest {
    Manifest {
        kind: Kind::OpenCode,
        protocol: Protocol::AcpV1,
        pin: [1; 32],
        supported: BTreeSet::from([Capability::Chat, Capability::Stream, Capability::Cancel]),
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

fn id() -> Identity {
    Identity {
        project: [1; 32],
        session: [2; 32],
        attempt: [3; 32],
        worker: [4; 32],
        connection: [5; 32],
    }
}

fn adapter(m: &Manifest) -> Adapter {
    Adapter::new(id(), m, &current(m), &m.supported).unwrap()
}

fn ready(m: &Manifest) -> Adapter {
    let mut a = adapter(m);
    a.initialized(id(), &current(m), 0, 1, false).unwrap();
    a.begin_session(id(), &current(m)).unwrap();
    a.session_created(id(), &current(m), 1, "sess_1").unwrap();
    a
}

#[test]
fn exact_handshake_required_and_foreign_reply_does_not_mutate() {
    let m = manifest();
    let mut a = adapter(&m);
    let wrong = Identity {
        connection: [9; 32],
        ..id()
    };
    assert_eq!(
        a.initialized(wrong, &current(&m), 0, 1, false),
        Err(Error::Foreign)
    );
    assert_eq!(a.phase(), Phase::Initializing);
    a.initialized(id(), &current(&m), 0, 1, false).unwrap();
    a.begin_session(id(), &current(&m)).unwrap();
    a.session_created(id(), &current(&m), 1, "sess_1").unwrap();
    assert_eq!(a.phase(), Phase::Ready);
}

#[test]
fn wrong_version_id_auth_and_out_of_order_fail_closed() {
    let m = manifest();
    for (rpc, version, auth, error) in [
        (1, 1, false, Error::RpcId),
        (0, 2, false, Error::Version),
        (0, 0, false, Error::Version),
        (0, 1, true, Error::Authentication),
    ] {
        let mut a = adapter(&m);
        assert_eq!(
            a.initialized(id(), &current(&m), rpc, version, auth),
            Err(error)
        );
        assert_eq!(a.phase(), Phase::Closed);
        assert!(a.initialized(id(), &current(&m), 0, 1, false).is_err());
    }
    let mut a = adapter(&m);
    assert_eq!(a.begin_prompt(id(), &current(&m)), Err(Error::Phase));
}

#[test]
fn v2_and_unsupported_capabilities_not_admitted() {
    let mut m = manifest();
    m.protocol = Protocol::AcpV2;
    assert!(matches!(
        Adapter::new(id(), &m, &current(&m), &m.supported),
        Err(Error::Version)
    ));
    m.protocol = Protocol::AcpV1;
    m.supported.insert(Capability::History);
    assert!(matches!(
        Adapter::new(id(), &m, &current(&m), &m.supported),
        Err(Error::Unsupported)
    ));
}

#[test]
fn session_id_limits_and_scope_drift() {
    let m = manifest();
    for bad in ["", "bad\n", "/path", &"x".repeat(257)] {
        let mut a = adapter(&m);
        a.initialized(id(), &current(&m), 0, 1, false).unwrap();
        a.begin_session(id(), &current(&m)).unwrap();
        assert_eq!(
            a.session_created(id(), &current(&m), 1, bad),
            Err(Error::Session)
        );
    }
    let mut a = ready(&m);
    a.begin_prompt(id(), &current(&m)).unwrap();
    assert_eq!(
        a.update(id(), &current(&m), "other", Update::Plan),
        Err(Error::Session)
    );
}

#[test]
fn policy_or_manifest_drift_closes_before_event() {
    let m = manifest();
    let mut a = ready(&m);
    let mut changed = current(&m);
    changed.policy.generation = 2;
    assert_eq!(a.begin_prompt(id(), &changed), Err(Error::Policy));
    let mut a = ready(&m);
    let mut other = m.clone();
    other.pin = [9; 32];
    assert!(matches!(
        a.begin_prompt(id(), &current(&other)),
        Err(Error::Harness(_))
    ));
}

#[test]
fn permission_holds_and_never_reports_success() {
    let m = manifest();
    let mut a = ready(&m);
    a.begin_prompt(id(), &current(&m)).unwrap();
    let frame = a
        .permission_requested(id(), &current(&m), "sess_1")
        .unwrap();
    assert_eq!(frame.event, Event::ApprovalNeeded);
    assert_eq!(a.phase(), Phase::Held);
    assert!(a
        .prompt_result(id(), &current(&m), 2, StopReason::EndTurn)
        .is_err());
}

#[test]
fn unsupported_tools_and_oversized_updates_fail_closed() {
    let m = manifest();
    for update in [
        Update::ToolCall,
        Update::ToolCallUpdate,
        Update::Unsupported,
        Update::Text { bytes: 16_385 },
    ] {
        let mut a = ready(&m);
        a.begin_prompt(id(), &current(&m)).unwrap();
        assert!(a.update(id(), &current(&m), "sess_1", update).is_err());
        assert_eq!(a.phase(), Phase::Closed);
    }
}

#[test]
fn only_end_turn_reports_success_and_no_duplicate_terminal() {
    let m = manifest();
    for reason in [
        StopReason::EndTurn,
        StopReason::MaxTokens,
        StopReason::MaxTurnRequests,
        StopReason::Refusal,
        StopReason::Cancelled,
        StopReason::Unknown,
    ] {
        let mut a = ready(&m);
        a.begin_prompt(id(), &current(&m)).unwrap();
        let frame = a.prompt_result(id(), &current(&m), 2, reason).unwrap();
        assert_eq!(
            frame.event,
            if reason == StopReason::EndTurn {
                Event::ReportedDone
            } else {
                Event::ReportedFailure
            }
        );
        assert!(a.prompt_result(id(), &current(&m), 2, reason).is_err());
    }
}

#[test]
fn typed_events_flow_through_existing_wave_and_trusted_settle() {
    let m = manifest();
    let capacity = Amount {
        ram: 16,
        vram: 8,
        generated: 16,
        prompt: 112,
    };
    let worker = Worker {
        demand: Demand {
            worker: "a".into(),
            amount: capacity,
        },
        plan: harness::negotiate(&m, &m, &m.supported, &m.supported, true).unwrap(),
        current: current(&m),
    };
    let mut w = HarnessWave::new_scoped(
        Session::new(capacity, 100, 100, 20).unwrap(),
        id().project,
        id().session,
    )
    .unwrap();
    let keys = w
        .reserve_with_transport(
            "one",
            vec![worker],
            BTreeMap::from([("a".into(), id())]),
            100,
        )
        .unwrap();
    let mut a = ready(&m);
    w.bind_transport(&keys[0], &current(&m), id(), 100).unwrap();
    w.dispatch(&keys[0], &current(&m), 100).unwrap();
    let frames = [
        a.begin_prompt(id(), &current(&m)).unwrap(),
        a.update(id(), &current(&m), "sess_1", Update::Text { bytes: 5 })
            .unwrap(),
        a.prompt_result(id(), &current(&m), 2, StopReason::EndTurn)
            .unwrap(),
    ];
    for (i, frame) in frames.into_iter().enumerate() {
        let bytes = frame.encode().unwrap();
        assert_eq!(decode(&bytes), Ok(frame));
        w.record_frame(&keys[0], &current(&m), 101 + i as u64, id(), &bytes)
            .unwrap();
    }
    assert_eq!(w.snapshot().reserved, capacity);
    assert_eq!(
        w.settle_transport(&keys[0], &current(&m), 104, id(), Some((0, 0))),
        Ok(ResultState::MeasuredReport)
    );
    assert!(w.idle());
}

fn bound_wave(m: &Manifest, a: &Adapter) -> (HarnessWave, WorkerKey, Amount) {
    let amount = Amount {
        ram: 16,
        vram: 8,
        generated: 16,
        prompt: 112,
    };
    let worker = Worker {
        demand: Demand {
            worker: "a".into(),
            amount,
        },
        plan: harness::negotiate(m, m, &m.supported, &m.supported, true).unwrap(),
        current: current(m),
    };
    let mut w = HarnessWave::new_scoped(
        Session::new(amount, 100, 100, 20).unwrap(),
        id().project,
        id().session,
    )
    .unwrap();
    let mut keys = w
        .reserve_with_transport(
            "one",
            vec![worker],
            BTreeMap::from([("a".into(), id())]),
            100,
        )
        .unwrap();
    let key = keys.pop().unwrap();
    w.bind_acp_v1(&key, &current(m), id(), a, 100).unwrap();
    (w, key, amount)
}

fn prepared_wave(m: &Manifest, a: &Adapter) -> (HarnessWave, WorkerKey, Amount) {
    let (mut w, key, amount) = bound_wave(m, a);
    w.dispatch_acp_v1(&key, &current(m), id(), a, 100).unwrap();
    (w, key, amount)
}

fn ingress(observation: Observation<'_>) -> Ingress<'_> {
    Ingress {
        source: id(),
        observation,
    }
}

#[test]
fn typed_ingress_success_requires_existing_trusted_settle() {
    let m = manifest();
    let mut a = ready(&m);
    let (mut w, key, amount) = prepared_wave(&m, &a);
    w.record_acp_v1(
        &key,
        &current(&m),
        101,
        &mut a,
        ingress(Observation::PromptSent),
    )
    .unwrap();
    w.record_acp_v1(
        &key,
        &current(&m),
        102,
        &mut a,
        ingress(Observation::Result {
            rpc_id: 2,
            reason: StopReason::EndTurn,
        }),
    )
    .unwrap();
    assert_eq!(w.snapshot().reserved, amount);
    assert_eq!(
        w.settle_transport(&key, &current(&m), 103, id(), Some((0, 0))),
        Ok(ResultState::MeasuredReport)
    );
}

#[test]
fn typed_ingress_fault_stops_wave_and_retains_reservation() {
    let m = manifest();
    let mut a = ready(&m);
    let (mut w, key, amount) = prepared_wave(&m, &a);
    w.record_acp_v1(
        &key,
        &current(&m),
        101,
        &mut a,
        ingress(Observation::PromptSent),
    )
    .unwrap();
    assert_eq!(
        w.record_acp_v1(
            &key,
            &current(&m),
            102,
            &mut a,
            ingress(Observation::Update {
                session_id: "sess_1",
                update: Update::ToolCall,
            }),
        ),
        Err(harness_wave::Error::Acp(Error::Unsupported))
    );
    assert!(w.stopped());
    assert_eq!(a.phase(), Phase::Closed);
    assert_eq!(w.snapshot().reserved, amount);
    assert_eq!(
        w.settle_transport(&key, &current(&m), 103, id(), None),
        Ok(ResultState::NoPublication)
    );
}

#[test]
fn typed_ingress_foreign_source_cannot_poison_wave_or_adapter() {
    let m = manifest();
    let mut a = ready(&m);
    let (mut w, key, _) = prepared_wave(&m, &a);
    let foreign = Ingress {
        source: Identity {
            connection: [9; 32],
            ..id()
        },
        observation: Observation::PromptSent,
    };
    assert_eq!(
        w.record_acp_v1(&key, &current(&m), 999, &mut a, foreign),
        Err(harness_wave::Error::Foreign)
    );
    assert!(!w.stopped());
    assert_eq!(a.phase(), Phase::Ready);
    w.record_acp_v1(
        &key,
        &current(&m),
        101,
        &mut a,
        ingress(Observation::PromptSent),
    )
    .unwrap();
}

#[test]
fn typed_ingress_mismatched_requested_plan_cannot_start() {
    let m = manifest();
    let original = ready(&m);
    let (mut w, key, amount) = prepared_wave(&m, &original);
    let mut a = Adapter::new(id(), &m, &current(&m), &BTreeSet::from([Capability::Chat])).unwrap();
    a.initialized(id(), &current(&m), 0, 1, false).unwrap();
    a.begin_session(id(), &current(&m)).unwrap();
    a.session_created(id(), &current(&m), 1, "sess_1").unwrap();
    assert_eq!(
        w.record_acp_v1(
            &key,
            &current(&m),
            101,
            &mut a,
            ingress(Observation::PromptSent),
        ),
        Err(harness_wave::Error::Phase)
    );
    assert!(w.stopped());
    assert_eq!(w.snapshot().reserved, amount);
}

#[test]
fn typed_ingress_permission_stops_and_late_result_cannot_resume() {
    let m = manifest();
    let mut a = ready(&m);
    let (mut w, key, amount) = prepared_wave(&m, &a);
    w.record_acp_v1(
        &key,
        &current(&m),
        101,
        &mut a,
        ingress(Observation::PromptSent),
    )
    .unwrap();
    w.record_acp_v1(
        &key,
        &current(&m),
        102,
        &mut a,
        ingress(Observation::Permission {
            session_id: "sess_1",
        }),
    )
    .unwrap();
    assert!(w.stopped());
    assert_eq!(a.phase(), Phase::Held);
    assert!(w
        .record_acp_v1(
            &key,
            &current(&m),
            103,
            &mut a,
            ingress(Observation::Result {
                rpc_id: 2,
                reason: StopReason::EndTurn,
            }),
        )
        .is_err());
    assert_eq!(w.snapshot().reserved, amount);
}

#[test]
fn unsupported_plan_update_does_not_infer_propose_capability() {
    let m = manifest();
    let mut a = ready(&m);
    a.begin_prompt(id(), &current(&m)).unwrap();
    assert_eq!(
        a.update(id(), &current(&m), "sess_1", Update::Plan),
        Err(Error::Unsupported)
    );
    assert_eq!(a.phase(), Phase::Closed);
}

#[test]
fn typed_row_rejects_raw_frame_even_with_exact_source() {
    let m = manifest();
    let mut a = ready(&m);
    let (mut w, key, amount) = prepared_wave(&m, &a);
    let forged = a
        .begin_prompt(id(), &current(&m))
        .unwrap()
        .encode()
        .unwrap();
    assert_eq!(
        w.record_frame(&key, &current(&m), 101, id(), &forged),
        Err(harness_wave::Error::Phase)
    );
    assert!(w.stopped());
    assert_eq!(w.snapshot().reserved, amount);
}

#[test]
fn typed_row_rejects_raw_chunk_even_with_exact_source() {
    let m = manifest();
    let a = ready(&m);
    let (mut w, key, amount) = prepared_wave(&m, &a);
    assert_eq!(
        w.record_chunk(&key, &current(&m), 101, id(), b"JHF1"),
        Err(harness_wave::Error::Phase)
    );
    assert!(w.stopped());
    assert_eq!(w.snapshot().reserved, amount);
}

#[test]
fn equal_plan_and_identity_cannot_substitute_adapter_instance() {
    let m = manifest();
    let a = ready(&m);
    let (mut w, key, amount) = prepared_wave(&m, &a);
    let mut replacement = ready(&m);
    assert_eq!(
        w.record_acp_v1(
            &key,
            &current(&m),
            101,
            &mut replacement,
            ingress(Observation::PromptSent),
        ),
        Err(harness_wave::Error::Phase)
    );
    assert!(w.stopped());
    assert_eq!(w.snapshot().reserved, amount);
}

#[test]
fn typed_dispatch_cannot_bypass_ready_adapter_check() {
    let m = manifest();
    let a = ready(&m);
    let (mut w, key, amount) = bound_wave(&m, &a);
    assert_eq!(
        w.dispatch(&key, &current(&m), 100),
        Err(harness_wave::Error::Phase)
    );
    assert!(!w.stopped());
    assert_eq!(w.snapshot().reserved, amount);
    w.dispatch_acp_v1(&key, &current(&m), id(), &a, 100)
        .unwrap();
}

#[test]
fn adapter_closed_after_bind_cannot_dispatch() {
    let m = manifest();
    let mut a = ready(&m);
    let (mut w, key, amount) = bound_wave(&m, &a);
    a.close();
    assert_eq!(
        w.dispatch_acp_v1(&key, &current(&m), id(), &a, 101),
        Err(harness_wave::Error::Acp(Error::Phase))
    );
    assert!(w.stopped());
    assert_eq!(w.snapshot().reserved, amount);
    w.void_transport_unstarted(&key, id()).unwrap();
    assert!(w.idle());
}

#[test]
fn policy_change_between_bind_and_dispatch_is_denied() {
    let m = manifest();
    let a = ready(&m);
    let (mut w, key, amount) = bound_wave(&m, &a);
    let mut changed = current(&m);
    changed.policy.generation = 2;
    assert_eq!(
        w.dispatch_acp_v1(&key, &changed, id(), &a, 101),
        Err(harness_wave::Error::Acp(Error::Policy))
    );
    assert!(w.stopped());
    assert_eq!(w.snapshot().reserved, amount);
    w.void_transport_unstarted(&key, id()).unwrap();
}

#[test]
fn foreign_source_dispatch_does_not_mutate_owner_state() {
    let m = manifest();
    let a = ready(&m);
    let (mut w, key, _) = bound_wave(&m, &a);
    let wrong = Identity {
        connection: [9; 32],
        ..id()
    };
    assert_eq!(
        w.dispatch_acp_v1(&key, &current(&m), wrong, &a, 999),
        Err(harness_wave::Error::Foreign)
    );
    assert!(!w.stopped());
    w.dispatch_acp_v1(&key, &current(&m), id(), &a, 100)
        .unwrap();
}

#[test]
fn typed_permission_cancellation_preserves_exact_request_and_reservation() {
    let m = manifest();
    let mut a = ready(&m);
    let (mut w, key, amount) = prepared_wave(&m, &a);
    w.record_acp_v1(
        &key,
        &current(&m),
        101,
        &mut a,
        ingress(Observation::PromptSent),
    )
    .unwrap();
    w.record_acp_v1(
        &key,
        &current(&m),
        102,
        &mut a,
        ingress(Observation::PermissionRequest {
            session_id: "sess_1",
            rpc_id: 5,
        }),
    )
    .unwrap();
    let plan = w.cancel_acp_v1(&key, id(), &mut a).unwrap();
    assert_eq!(plan.session_id(), "sess_1");
    assert!(plan.sends_cancel());
    assert_eq!(plan.cancelled_permission(), Some(5));
    assert_eq!(a.phase(), Phase::Cancelling);
    let repeated = w.cancel_acp_v1(&key, id(), &mut a).unwrap();
    assert!(!repeated.sends_cancel());
    assert_eq!(repeated.cancelled_permission(), None);
    let later = w
        .cancel_pending_acp_permission(&key, id(), &mut a, "sess_1", 6)
        .unwrap();
    assert!(!later.sends_cancel());
    assert_eq!(later.cancelled_permission(), Some(6));
    assert!(w
        .cancel_pending_acp_permission(&key, id(), &mut a, "sess_1", 5)
        .is_err());
    assert_eq!(a.phase(), Phase::Closed);
    assert_eq!(w.snapshot().reserved, amount);
}

#[test]
fn foreign_cancel_and_replacement_adapter_cannot_stop_wave() {
    let m = manifest();
    let mut a = ready(&m);
    let (mut w, key, amount) = prepared_wave(&m, &a);
    w.record_acp_v1(
        &key,
        &current(&m),
        101,
        &mut a,
        ingress(Observation::PromptSent),
    )
    .unwrap();
    let wrong = Identity {
        connection: [9; 32],
        ..id()
    };
    assert_eq!(
        w.cancel_acp_v1(&key, wrong, &mut a),
        Err(harness_wave::Error::Foreign)
    );
    let mut replacement = ready(&m);
    assert_eq!(
        w.cancel_acp_v1(&key, id(), &mut replacement),
        Err(harness_wave::Error::Foreign)
    );
    assert!(!w.stopped());
    let plan = w.cancel_acp_v1(&key, id(), &mut a).unwrap();
    assert!(plan.sends_cancel());
    assert_eq!(plan.cancelled_permission(), None);
    assert!(w.stopped());
    assert_eq!(w.snapshot().reserved, amount);
}

#[test]
fn cancellation_reply_limit_never_evicts_history() {
    let m = manifest();
    let mut a = ready(&m);
    let (mut w, key, amount) = prepared_wave(&m, &a);
    w.record_acp_v1(
        &key,
        &current(&m),
        101,
        &mut a,
        ingress(Observation::PromptSent),
    )
    .unwrap();
    w.cancel_acp_v1(&key, id(), &mut a).unwrap();
    for i in 0..jarvis_core::acp_v1::MAX_PERMISSION_REPLIES as u64 {
        let reply = w
            .cancel_pending_acp_permission(&key, id(), &mut a, "sess_1", i)
            .unwrap();
        assert_eq!(reply.cancelled_permission(), Some(i));
    }
    assert!(w
        .cancel_pending_acp_permission(&key, id(), &mut a, "sess_1", 100)
        .is_err());
    assert_eq!(w.snapshot().reserved, amount);
}

#[test]
fn cancelled_ack_is_diagnostic_only_and_late_text_is_discarded() {
    let m = manifest();
    let mut a = ready(&m);
    let (mut w, key, amount) = prepared_wave(&m, &a);
    w.record_acp_v1(
        &key,
        &current(&m),
        101,
        &mut a,
        ingress(Observation::PromptSent),
    )
    .unwrap();
    w.cancel_acp_v1(&key, id(), &mut a).unwrap();
    assert_eq!(
        w.observe_acp_cancellation(
            &key,
            &mut a,
            ingress(Observation::Update {
                session_id: "sess_1",
                update: Update::Text { bytes: 5 },
            }),
        ),
        Ok(CancelObservation::DiscardedProgress)
    );
    assert_eq!(
        w.observe_acp_cancellation(
            &key,
            &mut a,
            ingress(Observation::Result {
                rpc_id: 2,
                reason: StopReason::Cancelled,
            }),
        ),
        Ok(CancelObservation::ReportedCancelled)
    );
    assert_eq!(a.phase(), Phase::Terminal);
    assert!(w
        .cancel_pending_acp_permission(&key, id(), &mut a, "sess_1", 7)
        .is_err());
    assert_eq!(w.snapshot().reserved, amount);
    assert_eq!(
        w.settle_transport(&key, &current(&m), 103, id(), None),
        Ok(ResultState::NoPublication)
    );
}

#[test]
fn success_or_wrong_rpc_after_cancel_closes_without_release() {
    let m = manifest();
    for (rpc_id, reason) in [(2, StopReason::EndTurn), (3, StopReason::Cancelled)] {
        let mut a = ready(&m);
        let (mut w, key, amount) = prepared_wave(&m, &a);
        w.record_acp_v1(
            &key,
            &current(&m),
            101,
            &mut a,
            ingress(Observation::PromptSent),
        )
        .unwrap();
        w.cancel_acp_v1(&key, id(), &mut a).unwrap();
        assert!(w
            .observe_acp_cancellation(
                &key,
                &mut a,
                ingress(Observation::Result { rpc_id, reason }),
            )
            .is_err());
        assert_eq!(a.phase(), Phase::Closed);
        assert_eq!(w.snapshot().reserved, amount);
    }
}

#[test]
fn foreign_cancellation_diagnostic_cannot_mutate_exact_adapter() {
    let m = manifest();
    let mut a = ready(&m);
    let (mut w, key, _) = prepared_wave(&m, &a);
    w.record_acp_v1(
        &key,
        &current(&m),
        101,
        &mut a,
        ingress(Observation::PromptSent),
    )
    .unwrap();
    w.cancel_acp_v1(&key, id(), &mut a).unwrap();
    let wrong = Ingress {
        source: Identity {
            connection: [9; 32],
            ..id()
        },
        observation: Observation::Result {
            rpc_id: 2,
            reason: StopReason::Cancelled,
        },
    };
    assert_eq!(
        w.observe_acp_cancellation(&key, &mut a, wrong),
        Err(harness_wave::Error::Foreign)
    );
    assert_eq!(a.phase(), Phase::Cancelling);
}

#[test]
fn repeated_owner_cancel_never_replays_or_prevents_pending_reply() {
    let m = manifest();
    let mut a = ready(&m);
    let (mut w, key, amount) = prepared_wave(&m, &a);
    w.record_acp_v1(
        &key,
        &current(&m),
        101,
        &mut a,
        ingress(Observation::PromptSent),
    )
    .unwrap();
    assert!(w.cancel_acp_v1(&key, id(), &mut a).unwrap().sends_cancel());
    for _ in 0..4 {
        let plan = w.cancel_acp_v1(&key, id(), &mut a).unwrap();
        assert!(!plan.sends_cancel());
        assert_eq!(plan.cancelled_permission(), None);
    }
    let reply = w
        .cancel_pending_acp_permission(&key, id(), &mut a, "sess_1", 9)
        .unwrap();
    assert_eq!(reply.cancelled_permission(), Some(9));
    assert_eq!(w.snapshot().reserved, amount);
    assert!(w.stopped());
}

#[test]
fn cancellation_wire_lines_are_exact_and_repeated_stop_is_empty() {
    let m = manifest();
    let mut a = ready(&m);
    let (mut w, key, amount) = prepared_wave(&m, &a);
    w.record_acp_v1(
        &key,
        &current(&m),
        101,
        &mut a,
        ingress(Observation::PromptSent),
    )
    .unwrap();
    w.record_acp_v1(
        &key,
        &current(&m),
        102,
        &mut a,
        ingress(Observation::PermissionRequest {
            session_id: "sess_1",
            rpc_id: 5,
        }),
    )
    .unwrap();
    let lines = w
        .cancel_acp_v1(&key, id(), &mut a)
        .unwrap()
        .into_wire_lines()
        .unwrap();
    assert_eq!(lines.len(), 2);
    assert_eq!(
        lines[0],
        b"{\"jsonrpc\":\"2.0\",\"method\":\"session/cancel\",\"params\":{\"sessionId\":\"sess_1\"}}\n"
    );
    assert_eq!(
        lines[1],
        b"{\"jsonrpc\":\"2.0\",\"id\":5,\"result\":{\"outcome\":{\"outcome\":\"cancelled\"}}}\n"
    );
    assert!(w
        .cancel_acp_v1(&key, id(), &mut a)
        .unwrap()
        .into_wire_lines()
        .unwrap()
        .is_empty());
    assert_eq!(w.snapshot().reserved, amount);
}

#[test]
fn cancellation_wire_keeps_maximum_numeric_id_without_option_selection() {
    let m = manifest();
    let mut a = ready(&m);
    let (mut w, key, _) = prepared_wave(&m, &a);
    w.record_acp_v1(
        &key,
        &current(&m),
        101,
        &mut a,
        ingress(Observation::PromptSent),
    )
    .unwrap();
    w.cancel_acp_v1(&key, id(), &mut a).unwrap();
    let lines = w
        .cancel_pending_acp_permission(&key, id(), &mut a, "sess_1", u64::MAX)
        .unwrap()
        .into_wire_lines()
        .unwrap();
    assert_eq!(lines.len(), 1);
    assert_eq!(
        lines[0],
        b"{\"jsonrpc\":\"2.0\",\"id\":18446744073709551615,\"result\":{\"outcome\":{\"outcome\":\"cancelled\"}}}\n"
    );
    assert!(w.stopped());
}

#[test]
fn shared_python_rust_cancellation_wire_vectors_match() {
    let corpus = include_str!("../../../protocol-reference/cancel_wire_vectors.tsv");
    let mut rows = corpus.lines();
    assert_eq!(rows.next(), Some("case\tpermission_id\tline_1\tline_2"));
    let mut names = Vec::new();
    for row in rows {
        let fields: Vec<_> = row.split('\t').collect();
        assert_eq!(fields.len(), 4);
        let case = fields[0];
        names.push(case);
        let m = manifest();
        let mut a = ready(&m);
        let (mut w, key, amount) = prepared_wave(&m, &a);
        w.record_acp_v1(
            &key,
            &current(&m),
            101,
            &mut a,
            ingress(Observation::PromptSent),
        )
        .unwrap();
        if matches!(case, "permission_later" | "repeat_stop") {
            w.cancel_acp_v1(&key, id(), &mut a).unwrap();
        }
        let plan = match case {
            "owner_cancel" | "repeat_stop" => w.cancel_acp_v1(&key, id(), &mut a).unwrap(),
            "permission_first" => {
                w.record_acp_v1(
                    &key,
                    &current(&m),
                    102,
                    &mut a,
                    ingress(Observation::PermissionRequest {
                        session_id: "sess_1",
                        rpc_id: fields[1].parse().unwrap(),
                    }),
                )
                .unwrap();
                w.cancel_acp_v1(&key, id(), &mut a).unwrap()
            }
            "permission_later" => w
                .cancel_pending_acp_permission(
                    &key,
                    id(),
                    &mut a,
                    "sess_1",
                    fields[1].parse().unwrap(),
                )
                .unwrap(),
            _ => panic!("unknown shared vector"),
        };
        let expected: Vec<_> = fields[2..]
            .iter()
            .filter(|line| **line != "-")
            .map(|line| format!("{line}\n").into_bytes())
            .collect();
        assert_eq!(plan.into_wire_lines().unwrap(), expected, "{case}");
        assert_eq!(w.snapshot().reserved, amount);
    }
    assert_eq!(
        names,
        [
            "owner_cancel",
            "permission_first",
            "permission_later",
            "repeat_stop"
        ]
    );
}

#[test]
fn cancellation_late_update_count_is_bounded_even_for_empty_chunks() {
    let m = manifest();
    let mut a = ready(&m);
    let (mut w, key, amount) = prepared_wave(&m, &a);
    w.record_acp_v1(
        &key,
        &current(&m),
        101,
        &mut a,
        ingress(Observation::PromptSent),
    )
    .unwrap();
    w.cancel_acp_v1(&key, id(), &mut a).unwrap();
    for _ in 0..jarvis_core::acp_v1::MAX_CANCEL_UPDATES {
        assert_eq!(
            w.observe_acp_cancellation(
                &key,
                &mut a,
                ingress(Observation::Update {
                    session_id: "sess_1",
                    update: Update::Text { bytes: 0 },
                }),
            ),
            Ok(CancelObservation::DiscardedProgress)
        );
    }
    assert!(w
        .observe_acp_cancellation(
            &key,
            &mut a,
            ingress(Observation::Update {
                session_id: "sess_1",
                update: Update::Text { bytes: 0 },
            }),
        )
        .is_err());
    assert_eq!(a.phase(), Phase::Closed);
    assert_eq!(w.snapshot().reserved, amount);
}

#[test]
fn cancellation_byte_budget_allows_exact_boundary_but_never_overflow() {
    let m = manifest();
    for overflow in [false, true] {
        let mut a = ready(&m);
        let (mut w, key, amount) = prepared_wave(&m, &a);
        w.record_acp_v1(
            &key,
            &current(&m),
            101,
            &mut a,
            ingress(Observation::PromptSent),
        )
        .unwrap();
        w.cancel_acp_v1(&key, id(), &mut a).unwrap();
        let max = jarvis_core::acp_v1::MAX_UPDATE_BYTES;
        for _ in 0..jarvis_core::acp_v1::MAX_CANCEL_BYTES / max {
            assert_eq!(
                w.observe_acp_cancellation(
                    &key,
                    &mut a,
                    ingress(Observation::Update {
                        session_id: "sess_1",
                        update: Update::Text { bytes: max },
                    }),
                ),
                Ok(CancelObservation::DiscardedProgress)
            );
        }
        if overflow {
            assert!(w
                .observe_acp_cancellation(
                    &key,
                    &mut a,
                    ingress(Observation::Update {
                        session_id: "sess_1",
                        update: Update::Text { bytes: 1 },
                    }),
                )
                .is_err());
            assert_eq!(a.phase(), Phase::Closed);
        } else {
            assert_eq!(
                w.observe_acp_cancellation(
                    &key,
                    &mut a,
                    ingress(Observation::Result {
                        rpc_id: 2,
                        reason: StopReason::Cancelled,
                    }),
                ),
                Ok(CancelObservation::ReportedCancelled)
            );
        }
        assert_eq!(w.snapshot().reserved, amount);
    }
}
