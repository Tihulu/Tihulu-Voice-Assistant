// SPDX-License-Identifier: AGPL-3.0-only
use jarvis_core::budget::FixedPaperWork::{
    MeasureSelectedTemperatureCsv, PreviewTexTemperatureTable,
};
use jarvis_core::budget::{self, Amount, Demand};
use jarvis_core::deadline;
use jarvis_core::session::{Error, SelectedMeasurement, Session, Terminal};

fn amount(ram: u64, vram: u64, generated: u64, prompt: u64) -> Amount {
    Amount {
        ram,
        vram,
        generated,
        prompt,
    }
}

fn demand(worker: &str) -> Demand {
    Demand {
        worker: worker.into(),
        amount: amount(16, 8, 16, 112),
    }
}

fn session() -> Session {
    Session::new(amount(32, 16, 64, 448), 100, 100, 20).unwrap()
}

#[test]
fn complete_wave_and_keep_token_charge() {
    let mut s = session();
    let rows = s
        .reserve_wave("one", &[demand("a"), demand("b")], 100)
        .unwrap();
    assert_eq!(s.snapshot().reserved, amount(32, 16, 32, 224));
    for row in &rows {
        s.dispatch(row, 100).unwrap();
    }
    assert_eq!(
        s.settle_reaped(&rows[0], 110, Some((8, 14))),
        Ok(Terminal::Measured)
    );
    assert_eq!(
        s.reserve_wave("two", &[demand("a")], 111).unwrap_err(),
        Error::Busy
    );
    assert_eq!(
        s.settle_reaped(&rows[1], 112, Some((16, 14))),
        Ok(Terminal::Measured)
    );
    assert_eq!(s.snapshot().spent, amount(0, 0, 24, 28));
    assert_eq!(s.snapshot().reserved, Amount::default());
    assert!(s.reserve_wave("two", &[demand("a")], 113).is_ok());
}

#[test]
fn deadline_retains_live_resources_and_drains() {
    let mut s = session();
    let rows = s
        .reserve_wave("one", &[demand("a"), demand("b")], 100)
        .unwrap();
    s.dispatch(&rows[0], 100).unwrap();
    assert_eq!(s.remaining(&rows[0], 119), Ok(1));
    assert_eq!(
        s.checkpoint(120),
        Err(Error::Deadline(deadline::Error::Expired))
    );
    assert_eq!(s.snapshot().reserved, amount(32, 16, 32, 224));
    assert_eq!(s.dispatch(&rows[1], 120), Err(Error::Closed));
    assert_eq!(s.void_unstarted(&rows[0]), Err(Error::WrongPhase));
    s.void_unstarted(&rows[1]).unwrap();
    assert_eq!(
        s.settle_reaped(&rows[0], 121, Some((10, 14))),
        Ok(Terminal::Drained)
    );
    assert!(s.drained());
    assert_eq!(s.snapshot().spent, amount(0, 0, 10, 14));
}

#[test]
fn invalid_usage_charges_both_ceilings_and_stops() {
    let mut s = session();
    let rows = s
        .reserve_wave("one", &[demand("a"), demand("b")], 100)
        .unwrap();
    s.dispatch(&rows[0], 100).unwrap();
    s.dispatch(&rows[1], 100).unwrap();
    assert_eq!(
        s.settle_reaped(&rows[0], 101, Some((17, 10))),
        Ok(Terminal::UnknownUsage)
    );
    assert_eq!(s.snapshot().spent, amount(0, 0, 16, 112));
    assert_eq!(s.snapshot().reserved, amount(16, 8, 16, 112));
    assert_eq!(
        s.settle_reaped(&rows[1], 102, None),
        Ok(Terminal::UnknownUsage)
    );
    assert!(s.drained());
}

#[test]
fn foreign_handle_cannot_poison_clock() {
    let mut s = session();
    let mut other = session();
    let a = s.reserve_wave("one", &[demand("a")], 100).unwrap();
    let b = other.reserve_wave("one", &[demand("a")], 100).unwrap();
    assert_eq!(s.dispatch(&b[0], 999), Err(Error::Foreign));
    s.dispatch(&a[0], 100).unwrap();
    assert_eq!(
        s.settle_reaped(&a[0], 101, Some((1, 1))),
        Ok(Terminal::Measured)
    );
    assert_eq!(s.settle_reaped(&a[0], 999, None), Err(Error::Foreign));
    assert!(!s.stopped());
}

#[test]
fn shrink_before_dispatch_stops_without_losing_reservation() {
    let mut s = session();
    let rows = s.reserve_wave("one", &[demand("a")], 100).unwrap();
    s.resize_memory(8, 8).unwrap();
    assert!(s.stopped());
    assert_eq!(s.dispatch(&rows[0], 101), Err(Error::Closed));
    assert_eq!(s.snapshot().reserved, amount(16, 8, 16, 112));
    s.void_unstarted(&rows[0]).unwrap();
    assert!(s.drained());
}

#[test]
fn no_partial_wave_on_exhaustion() {
    let mut s = session();
    assert_eq!(
        s.reserve_wave("one", &[demand("a"), demand("b"), demand("c")], 100)
            .unwrap_err(),
        Error::Budget(budget::Error::Exhausted)
    );
    assert!(s.drained());
    assert_eq!(s.snapshot().reserved, Amount::default());
}

#[test]
fn prepared_handle_cannot_settle_and_manual_stop_drains() {
    let mut s = session();
    let rows = s.reserve_wave("one", &[demand("a")], 100).unwrap();
    assert_eq!(s.settle_reaped(&rows[0], 100, None), Err(Error::WrongPhase));
    assert_eq!(s.void_unstarted(&rows[0]), Err(Error::WrongPhase));
    s.stop();
    s.void_unstarted(&rows[0]).unwrap();
    assert!(s.drained());
}

#[test]
fn shrink_running_session_suppresses_late_publication_and_retains_memory() {
    let mut s = session();
    let rows = s.reserve_wave("one", &[demand("a")], 100).unwrap();
    s.dispatch(&rows[0], 100).unwrap();
    s.resize_memory(32, 4).unwrap();
    assert!(s.stopped());
    assert_eq!(s.snapshot().reserved, amount(16, 8, 16, 112));
    assert_eq!(
        s.settle_reaped(&rows[0], 101, Some((2, 3))),
        Ok(Terminal::Drained)
    );
    assert_eq!(s.snapshot().spent, amount(0, 0, 2, 3));
    assert!(s.drained());
}

#[test]
fn valid_resize_within_reservation_does_not_stop_session() {
    let mut s = session();
    let rows = s.reserve_wave("one", &[demand("a")], 100).unwrap();
    s.resize_memory(16, 8).unwrap();
    assert!(!s.stopped());
    s.dispatch(&rows[0], 101).unwrap();
    assert_eq!(
        s.settle_reaped(&rows[0], 102, Some((2, 3))),
        Ok(Terminal::Measured)
    );
}

#[test]
fn both_fixed_operations_share_the_inference_ledger_without_spending_tokens() {
    let mut s = Session::new(amount(32, 8, 16, 112), 100, 100, 20).unwrap();
    let csv = s
        .reserve_fixed_paper_work("csv", MeasureSelectedTemperatureCsv, 32, 100)
        .unwrap();
    assert_eq!(s.snapshot().reserved, amount(32, 0, 0, 0));
    assert_eq!(
        s.reserve_wave("model", &[demand("a")], 100).unwrap_err(),
        Error::Busy
    );
    s.dispatch(&csv, 101).unwrap();
    assert_eq!(
        s.settle_reaped(&csv, 102, Some((0, 0))),
        Ok(Terminal::Measured)
    );
    assert_eq!(s.snapshot().spent, Amount::default());

    let model = s.reserve_wave("model", &[demand("a")], 103).unwrap();
    assert_eq!(
        s.reserve_fixed_paper_work("table", PreviewTexTemperatureTable, 24, 103)
            .unwrap_err(),
        Error::Busy
    );
    s.dispatch(&model[0], 104).unwrap();
    s.settle_reaped(&model[0], 105, Some((16, 112))).unwrap();
    let charged = s.snapshot();
    assert_eq!(charged.reserved, Amount::default());
    assert_eq!(charged.spent, amount(0, 0, 16, 112));

    // Both token pools are exhausted. The preview needs only RAM.
    let table = s
        .reserve_fixed_paper_work("table", PreviewTexTemperatureTable, 24, 106)
        .unwrap();
    assert_eq!(s.snapshot().reserved, amount(24, 0, 0, 0));
    assert_eq!(s.dispatch(&csv, 999), Err(Error::Foreign));
    s.dispatch(&table, 107).unwrap();
    assert_eq!(
        s.settle_reaped(&table, 108, Some((0, 0))),
        Ok(Terminal::Measured)
    );
    assert_eq!(s.snapshot(), charged);
    assert_eq!(
        s.reserve_wave("next", &[demand("a")], 109).unwrap_err(),
        Error::Budget(budget::Error::Exhausted)
    );
    assert_eq!(s.snapshot(), charged);
}

#[test]
fn ordinary_demands_always_require_both_token_ceilings() {
    for worker in ["arbitrary", "selected_csv_analysis", "make_table_preview"] {
        for (generated, prompt) in [(0, 0), (0, 1), (1, 0)] {
            let mut s = session();
            let before = s.snapshot();
            let mut row = demand(worker);
            row.amount = amount(8, 0, generated, prompt);
            assert_eq!(
                s.reserve_wave("one", &[demand("valid"), row], 100)
                    .unwrap_err(),
                Error::Budget(budget::Error::Invalid)
            );
            assert!(s.drained());
            assert_eq!(s.snapshot(), before);
        }
    }
}

#[test]
fn fixed_reservation_refuses_invalid_ram_capacity_and_expired_time_atomically() {
    for (ram, now, error) in [
        (0, 100, Error::Budget(budget::Error::Invalid)),
        (u64::MAX, 100, Error::Budget(budget::Error::Invalid)),
        (33, 100, Error::Budget(budget::Error::Exhausted)),
        (8, 200, Error::Deadline(deadline::Error::Expired)),
    ] {
        let mut s = session();
        let before = s.snapshot();
        assert_eq!(
            s.reserve_fixed_paper_work("one", MeasureSelectedTemperatureCsv, ram, now)
                .unwrap_err(),
            error
        );
        assert_eq!(s.snapshot(), before);
        assert!(s.drained());
    }
}

#[test]
fn fixed_attempt_cannot_be_replayed_under_another_operation_or_inference_worker() {
    for next in [
        Some(MeasureSelectedTemperatureCsv),
        Some(PreviewTexTemperatureTable),
        None,
    ] {
        let mut s = session();
        let row = s
            .reserve_fixed_paper_work("one", MeasureSelectedTemperatureCsv, 8, 100)
            .unwrap();
        s.dispatch(&row, 100).unwrap();
        s.settle_reaped(&row, 101, Some((0, 0))).unwrap();
        let before = s.snapshot();
        let error = match next {
            Some(work) => s.reserve_fixed_paper_work("one", work, 8, 102).unwrap_err(),
            None => s
                .reserve_wave("one", &[demand("another-worker")], 102)
                .unwrap_err(),
        };
        assert_eq!(error, Error::Budget(budget::Error::Duplicate));
        assert_eq!(s.snapshot(), before);
        assert!(s.drained());
    }

    let mut s = session();
    // Inference retains its existing (attempt, worker) scope.
    for worker in ["selected_csv_analysis", "another-worker"] {
        let rows = s.reserve_wave("one", &[demand(worker)], 100).unwrap();
        s.dispatch(&rows[0], 100).unwrap();
        s.settle_reaped(&rows[0], 100, Some((1, 1))).unwrap();
    }
    let before = s.snapshot();
    assert_eq!(
        s.reserve_fixed_paper_work("one", PreviewTexTemperatureTable, 8, 101)
            .unwrap_err(),
        Error::Budget(budget::Error::Duplicate)
    );
    assert_eq!(s.snapshot(), before);
}

#[test]
fn fixed_ram_is_held_until_the_exact_never_started_or_drained_observation() {
    let mut prepared = session();
    let mut running = session();
    let a = prepared
        .reserve_fixed_paper_work("one", PreviewTexTemperatureTable, 32, 100)
        .unwrap();
    let b = running
        .reserve_fixed_paper_work("one", PreviewTexTemperatureTable, 32, 100)
        .unwrap();
    assert_eq!(prepared.dispatch(&b, 999), Err(Error::Foreign));
    assert_eq!(prepared.void_unstarted(&a), Err(Error::WrongPhase));
    prepared.stop();
    assert_eq!(prepared.dispatch(&a, 101), Err(Error::Closed));
    assert_eq!(prepared.void_unstarted(&b), Err(Error::Foreign));
    assert_eq!(prepared.snapshot().reserved, amount(32, 0, 0, 0));
    prepared.void_unstarted(&a).unwrap();
    assert!(prepared.drained());
    assert_eq!(prepared.snapshot().reserved, Amount::default());

    running.dispatch(&b, 100).unwrap();
    assert_eq!(running.remaining(&b, 119), Ok(1));
    assert_eq!(
        running.checkpoint(120),
        Err(Error::Deadline(deadline::Error::Expired))
    );
    assert_eq!(running.void_unstarted(&b), Err(Error::WrongPhase));
    assert_eq!(
        running.settle_reaped(&a, 121, Some((0, 0))),
        Err(Error::Foreign)
    );
    assert_eq!(running.snapshot().reserved, amount(32, 0, 0, 0));
    assert_eq!(
        running.settle_reaped(&b, 121, Some((0, 0))),
        Ok(Terminal::Drained)
    );
    assert!(running.drained());
    assert_eq!(running.snapshot().reserved, Amount::default());
    assert_eq!(running.snapshot().spent, Amount::default());
}

#[test]
fn unknown_or_nonzero_usage_for_fixed_work_stops_without_spending_tokens() {
    for usage in [None, Some((1, 0)), Some((0, 1))] {
        let mut s = session();
        let before = s.snapshot();
        let row = s
            .reserve_fixed_paper_work("one", MeasureSelectedTemperatureCsv, 8, 100)
            .unwrap();
        s.dispatch(&row, 100).unwrap();
        assert_eq!(
            s.settle_reaped(&row, 101, usage),
            Ok(Terminal::UnknownUsage)
        );
        assert!(s.drained());
        assert_eq!(s.snapshot(), before);
    }
}

#[test]
fn cancel_fixed_prepared_keeps_ram_until_void_and_burns_the_attempt() {
    let mut s = session();
    let before = s.snapshot();
    let queued = s
        .reserve_fixed_paper_work("queued", MeasureSelectedTemperatureCsv, 32, 100)
        .unwrap();
    s.cancel_fixed_paper_work(&queued).unwrap();
    s.cancel_fixed_paper_work(&queued).unwrap();
    assert_eq!(s.snapshot().reserved, amount(32, 0, 0, 0));
    assert_eq!(
        s.reserve_fixed_paper_work("next", MeasureSelectedTemperatureCsv, 32, 101)
            .unwrap_err(),
        Error::Busy
    );
    assert_eq!(s.settle_reaped(&queued, 101, None), Err(Error::WrongPhase));
    s.void_unstarted(&queued).unwrap();
    assert_eq!(s.snapshot(), before);
    let next = s
        .reserve_fixed_paper_work("next", MeasureSelectedTemperatureCsv, 32, 102)
        .unwrap();
    assert_eq!(s.cancel_fixed_paper_work(&queued), Err(Error::Foreign));
    s.dispatch(&next, 102).unwrap();
    assert_eq!(
        s.settle_reaped(&next, 103, Some((0, 0))),
        Ok(Terminal::Measured)
    );
    assert_eq!(
        s.reserve_wave("queued", &[demand("other")], 104)
            .unwrap_err(),
        Error::Budget(budget::Error::Duplicate)
    );
}

#[test]
fn cancel_fixed_prepared_rejects_late_dispatch_without_stopping_the_owner() {
    let mut s = session();
    let queued = s
        .reserve_fixed_paper_work("queued", PreviewTexTemperatureTable, 8, 100)
        .unwrap();
    s.cancel_fixed_paper_work(&queued).unwrap();
    assert_eq!(s.dispatch(&queued, 101), Err(Error::WrongPhase));
    assert!(!s.stopped());
    assert_eq!(s.snapshot().reserved, amount(8, 0, 0, 0));
    s.void_unstarted(&queued).unwrap();
    // The failed dispatch did not leave a worker deadline behind.
    s.checkpoint(150).unwrap();
}

#[test]
fn cancel_fixed_dispatched_drains_without_refunding_spent_or_permitting_replay() {
    let mut s = session();
    let model = s.reserve_wave("prior", &[demand("a")], 100).unwrap();
    s.dispatch(&model[0], 100).unwrap();
    s.settle_reaped(&model[0], 101, Some((7, 19))).unwrap();
    let before = s.snapshot();
    assert_eq!(before.spent, amount(0, 0, 7, 19));

    let running = s
        .reserve_fixed_paper_work("running", MeasureSelectedTemperatureCsv, 32, 102)
        .unwrap();
    s.dispatch(&running, 103).unwrap();
    assert_eq!(s.remaining(&running, 104), Ok(19));
    s.cancel_fixed_paper_work(&running).unwrap();
    s.cancel_fixed_paper_work(&running).unwrap();
    assert_eq!(s.void_unstarted(&running), Err(Error::WrongPhase));
    assert_eq!(
        s.reserve_fixed_paper_work("next", PreviewTexTemperatureTable, 32, 105)
            .unwrap_err(),
        Error::Busy
    );
    assert_eq!(s.snapshot().reserved, amount(32, 0, 0, 0));
    assert_eq!(s.remaining(&running, 105), Err(Error::WrongPhase));
    assert_eq!(
        s.settle_reaped(&running, 106, Some((0, 0))),
        Ok(Terminal::Drained)
    );
    assert_eq!(s.snapshot(), before);
    assert!(!s.drained()); // The owner itself has not stopped.
    let next = s
        .reserve_fixed_paper_work("next", PreviewTexTemperatureTable, 32, 107)
        .unwrap();
    assert_eq!(s.cancel_fixed_paper_work(&running), Err(Error::Foreign));
    assert_eq!(s.settle_reaped(&running, 999, None), Err(Error::Foreign));
    s.dispatch(&next, 107).unwrap();
    assert_eq!(
        s.settle_reaped(&next, 108, Some((0, 0))),
        Ok(Terminal::Measured)
    );
    assert_eq!(
        s.reserve_fixed_paper_work("running", PreviewTexTemperatureTable, 8, 109)
            .unwrap_err(),
        Error::Budget(budget::Error::Duplicate)
    );
    assert_eq!(s.snapshot(), before);
}

#[test]
fn cancel_fixed_dispatched_refuses_progress_but_keeps_global_deadlines_and_stop() {
    for explicit_stop in [false, true] {
        let mut s = session();
        let row = s
            .reserve_fixed_paper_work("one", PreviewTexTemperatureTable, 8, 100)
            .unwrap();
        s.dispatch(&row, 101).unwrap();
        s.cancel_fixed_paper_work(&row).unwrap();
        assert_eq!(s.remaining(&row, 102), Err(Error::WrongPhase));
        assert_eq!(s.dispatch(&row, 103), Err(Error::WrongPhase));
        assert!(!s.stopped());
        if explicit_stop {
            s.stop();
        } else {
            assert_eq!(
                s.checkpoint(121),
                Err(Error::Deadline(deadline::Error::Expired))
            );
        }
        assert_eq!(s.remaining(&row, 122), Err(Error::Closed));
        assert_eq!(s.snapshot().reserved, amount(8, 0, 0, 0));
        assert_eq!(
            s.settle_reaped(&row, 122, Some((0, 0))),
            Ok(Terminal::Drained)
        );
        assert!(s.drained());
        assert_eq!(
            s.reserve_fixed_paper_work("next", MeasureSelectedTemperatureCsv, 8, 123)
                .unwrap_err(),
            Error::Closed
        );
    }
}

#[test]
fn cancel_fixed_rejects_foreign_and_inference_handles_even_with_fixed_worker_names() {
    let mut a = session();
    let mut b = session();
    let local = a
        .reserve_fixed_paper_work("same", MeasureSelectedTemperatureCsv, 8, 100)
        .unwrap();
    let foreign = b
        .reserve_fixed_paper_work("same", MeasureSelectedTemperatureCsv, 8, 100)
        .unwrap();
    assert_eq!(a.cancel_fixed_paper_work(&foreign), Err(Error::Foreign));
    a.dispatch(&local, 101).unwrap();
    assert_eq!(
        a.settle_reaped(&local, 102, Some((0, 0))),
        Ok(Terminal::Measured)
    );
    b.dispatch(&foreign, 101).unwrap();
    assert_eq!(
        b.settle_reaped(&foreign, 102, Some((0, 0))),
        Ok(Terminal::Measured)
    );

    let wave = a
        .reserve_wave(
            "model",
            &[
                demand("selected_csv_analysis"),
                demand("make_table_preview"),
            ],
            103,
        )
        .unwrap();
    for row in &wave {
        assert_eq!(a.cancel_fixed_paper_work(row), Err(Error::WrongPhase));
        a.dispatch(row, 103).unwrap();
        assert_eq!(a.cancel_fixed_paper_work(row), Err(Error::WrongPhase));
    }
    for row in &wave {
        assert_eq!(
            a.settle_reaped(row, 104, Some((1, 2))),
            Ok(Terminal::Measured)
        );
    }
    assert_eq!(a.snapshot().spent, amount(0, 0, 2, 4));
    assert_eq!(a.void_unstarted(&wave[0]), Err(Error::WrongPhase));
    assert!(!a.stopped());
}

#[test]
fn cancel_fixed_does_not_turn_unknown_or_invalid_usage_into_a_clean_drain() {
    for usage in [None, Some((0, 1)), Some((1, 0))] {
        let mut s = session();
        let before = s.snapshot();
        let row = s
            .reserve_fixed_paper_work("one", MeasureSelectedTemperatureCsv, 8, 100)
            .unwrap();
        s.dispatch(&row, 100).unwrap();
        s.cancel_fixed_paper_work(&row).unwrap();
        assert_eq!(
            s.settle_reaped(&row, 101, usage),
            Ok(Terminal::UnknownUsage)
        );
        assert!(s.drained());
        assert_eq!(s.snapshot(), before);
    }
}

const MEASUREMENT_LABEL: &str = "000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f";

fn measurement() -> SelectedMeasurement {
    SelectedMeasurement {
        attempt: std::array::from_fn(|i| i as u8),
        job: [42; 16],
        input_sha256: [93; 32],
    }
}

#[test]
fn selected_measurement_rejects_each_mismatch_without_consuming_the_prepared_job() {
    let mut s = Session::new(amount(32, 0, 0, 0), 100, 100, 20).unwrap();
    let before = s.snapshot();
    let expected = measurement();
    let handle = s.reserve_selected_measurement(expected, 32, 100).unwrap();
    let held = s.snapshot();
    assert_eq!(held.reserved, amount(32, 0, 0, 0));
    let mut sibling = expected;
    sibling.job[15] ^= 1; // Same attempt and identical reviewed input.
    let mut other_attempt = expected;
    other_attempt.attempt[31] ^= 1;
    let mut other_input = expected;
    other_input.input_sha256[31] ^= 1;
    for (observed, now) in [(sibling, 100), (other_attempt, 199), (other_input, 999)] {
        assert_eq!(
            s.dispatch_selected_measurement(&handle, observed, now),
            Err(Error::WrongPhase)
        );
        assert_eq!(s.snapshot(), held);
        assert!(!s.stopped());
    }
    assert_eq!(s.settle_reaped(&handle, 100, None), Err(Error::WrongPhase));
    s.dispatch_selected_measurement(&handle, expected, 101)
        .unwrap();
    assert_eq!(
        s.dispatch_selected_measurement(&handle, expected, 999),
        Err(Error::WrongPhase)
    );
    assert_eq!(
        s.settle_reaped(&handle, 102, Some((0, 0))),
        Ok(Terminal::Measured)
    );
    assert_eq!(s.snapshot(), before);
}

#[test]
fn selected_measurement_has_no_handle_only_dispatch() {
    let mut s = session();
    let expected = measurement();
    let handle = s.reserve_selected_measurement(expected, 8, 100).unwrap();
    assert_eq!(s.dispatch(&handle, 100), Err(Error::WrongPhase));
    assert_eq!(s.dispatch(&handle, 999), Err(Error::WrongPhase));
    assert_eq!(s.snapshot().reserved, amount(8, 0, 0, 0));
    s.dispatch_selected_measurement(&handle, expected, 100)
        .unwrap();
    assert_eq!(s.remaining(&handle, 101), Ok(19));
    s.settle_reaped(&handle, 102, Some((0, 0))).unwrap();
}

#[test]
fn selected_measurement_checked_dispatch_refuses_unbound_work_with_the_same_spelling() {
    for work in [
        Some(MeasureSelectedTemperatureCsv),
        Some(PreviewTexTemperatureTable),
        None,
    ] {
        let mut s = session();
        let handle = match work {
            Some(work) => s
                .reserve_fixed_paper_work(MEASUREMENT_LABEL, work, 8, 100)
                .unwrap(),
            None => s
                .reserve_wave(MEASUREMENT_LABEL, &[demand("selected_csv_analysis")], 100)
                .unwrap()
                .pop()
                .unwrap(),
        };
        let held = s.snapshot();
        assert_eq!(
            s.dispatch_selected_measurement(&handle, measurement(), 100),
            Err(Error::WrongPhase)
        );
        assert_eq!(s.snapshot(), held);
        s.dispatch(&handle, 101).unwrap();
        assert_eq!(
            s.settle_reaped(&handle, 102, Some((0, 0))),
            Ok(Terminal::Measured)
        );
    }
}

#[test]
fn selected_measurement_foreign_and_retired_handles_cannot_claim_a_matching_entry() {
    let mut s = session();
    let mut other = session();
    let binding = measurement();
    let handle = s.reserve_selected_measurement(binding, 8, 100).unwrap();
    let foreign = other.reserve_selected_measurement(binding, 8, 100).unwrap();
    assert_eq!(
        s.dispatch_selected_measurement(&foreign, binding, 999),
        Err(Error::Foreign)
    );
    s.dispatch_selected_measurement(&handle, binding, 101)
        .unwrap();
    s.settle_reaped(&handle, 102, Some((0, 0))).unwrap();

    let next = SelectedMeasurement {
        attempt: [23; 32],
        ..binding
    };
    let fresh = s.reserve_selected_measurement(next, 8, 103).unwrap();
    assert_eq!(
        s.dispatch_selected_measurement(&handle, next, 999),
        Err(Error::Foreign)
    );
    assert_eq!(s.snapshot().reserved, amount(8, 0, 0, 0));
    s.dispatch_selected_measurement(&fresh, next, 104).unwrap();
    other
        .dispatch_selected_measurement(&foreign, binding, 100)
        .unwrap();
    s.settle_reaped(&fresh, 105, Some((0, 0))).unwrap();
    other.settle_reaped(&foreign, 101, Some((0, 0))).unwrap();
}

#[test]
fn selected_measurement_zero_sentinels_do_not_reserve_or_dispatch() {
    let mut s = session();
    let before = s.snapshot();
    let valid = measurement();
    let missing = [
        SelectedMeasurement {
            attempt: [0; 32],
            ..valid
        },
        SelectedMeasurement {
            job: [0; 16],
            ..valid
        },
        SelectedMeasurement {
            input_sha256: [0; 32],
            ..valid
        },
    ];
    for invalid in missing {
        assert_eq!(
            s.reserve_selected_measurement(invalid, 8, 999).unwrap_err(),
            Error::Budget(budget::Error::Invalid)
        );
        assert_eq!(s.snapshot(), before);
    }
    let handle = s.reserve_selected_measurement(valid, 8, 100).unwrap();
    for invalid in missing {
        assert_eq!(
            s.dispatch_selected_measurement(&handle, invalid, 100),
            Err(Error::WrongPhase)
        );
    }
    s.dispatch_selected_measurement(&handle, valid, 101)
        .unwrap();
    s.settle_reaped(&handle, 102, Some((0, 0))).unwrap();
    assert_eq!(s.snapshot(), before);
}

#[test]
fn selected_measurement_shares_the_canonical_fixed_replay_label_in_both_directions() {
    let mut s = session();
    let binding = measurement();
    let bound = s.reserve_selected_measurement(binding, 8, 100).unwrap();
    s.cancel_fixed_paper_work(&bound).unwrap();
    s.void_unstarted(&bound).unwrap();
    assert_eq!(
        s.reserve_fixed_paper_work(MEASUREMENT_LABEL, PreviewTexTemperatureTable, 8, 101)
            .unwrap_err(),
        Error::Budget(budget::Error::Duplicate)
    );

    let mut s = session();
    let unbound = s
        .reserve_fixed_paper_work(MEASUREMENT_LABEL, MeasureSelectedTemperatureCsv, 8, 100)
        .unwrap();
    s.dispatch(&unbound, 100).unwrap();
    s.settle_reaped(&unbound, 101, Some((0, 0))).unwrap();
    assert_eq!(
        s.reserve_selected_measurement(binding, 8, 102).unwrap_err(),
        Error::Budget(budget::Error::Duplicate)
    );
}

#[test]
fn selected_measurement_preserves_never_started_and_dispatched_cancellation() {
    let mut s = session();
    let before = s.snapshot();
    let binding = measurement();
    let queued = s.reserve_selected_measurement(binding, 32, 100).unwrap();
    s.cancel_fixed_paper_work(&queued).unwrap();
    assert_eq!(
        s.dispatch_selected_measurement(&queued, binding, 101),
        Err(Error::WrongPhase)
    );
    assert_eq!(s.snapshot().reserved, amount(32, 0, 0, 0));
    s.void_unstarted(&queued).unwrap();
    assert_eq!(s.snapshot(), before);

    let next = SelectedMeasurement {
        attempt: [23; 32],
        ..binding
    };
    let running = s.reserve_selected_measurement(next, 32, 102).unwrap();
    s.dispatch_selected_measurement(&running, next, 103)
        .unwrap();
    s.cancel_fixed_paper_work(&running).unwrap();
    assert_eq!(s.void_unstarted(&running), Err(Error::WrongPhase));
    assert_eq!(s.remaining(&running, 104), Err(Error::WrongPhase));
    assert_eq!(s.snapshot().reserved, amount(32, 0, 0, 0));
    assert_eq!(
        s.settle_reaped(&running, 105, Some((0, 0))),
        Ok(Terminal::Drained)
    );
    assert_eq!(s.snapshot(), before);
    assert!(!s.stopped());
    let sibling = SelectedMeasurement {
        job: [44; 16],
        ..next
    };
    assert_eq!(
        s.reserve_selected_measurement(sibling, 8, 106).unwrap_err(),
        Error::Budget(budget::Error::Duplicate)
    );
}

#[test]
fn selected_measurement_matching_callback_cannot_override_stop_or_deadline() {
    for explicit_stop in [true, false] {
        let mut s = session();
        let binding = measurement();
        let handle = s.reserve_selected_measurement(binding, 8, 100).unwrap();
        let error = if explicit_stop {
            s.stop();
            Error::Closed
        } else {
            Error::Deadline(deadline::Error::Expired)
        };
        assert_eq!(
            s.dispatch_selected_measurement(&handle, binding, 200),
            Err(error)
        );
        assert_eq!(s.snapshot().reserved, amount(8, 0, 0, 0));
        s.void_unstarted(&handle).unwrap();
        assert!(s.drained());
    }
}
