// SPDX-License-Identifier: AGPL-3.0-only
use super::*;
use crate::harness_wave::{PolicyStamp, ResultState};
use crate::paper_studio::{preview_evidence, Edit, Error as PaperError};
use crate::paper_studio::{EvidenceEdit, Manuscript, SelectedView};

fn item(n: u8) -> Artifact {
    Artifact {
        schema: d(4),
        content: d(n),
    }
}

fn external_input(slot: u8) -> Input {
    Input {
        port: Port {
            slot: d(slot),
            schema: d(4),
        },
        producer: None,
    }
}

fn paper_tasks() -> (Fixture, Receipt) {
    let mut f = Fixture::new();
    f.external.insert(d(60), item(61));
    f.contracts[1].inputs.push(external_input(60));
    let mut writer = f.receipt(2);
    writer.inputs.insert(d(60), item(61));
    (f, writer)
}

fn paper_review(project: Digest, session: Digest) -> (Manuscript, EvidenceEdit) {
    let paper = Manuscript {
        project,
        revision: d(71),
        files: BTreeMap::from([("main.tex".into(), d(61)), ("refs.bib".into(), d(72))]),
    };
    let review = EvidenceEdit {
        session,
        document: d(74),
        preview_id: d(75),
        policy_generation: 1,
        selected: SelectedView {
            plan: d(30),
            task: 1,
            attempt: d(41),
            source_slot: d(10),
            source: item(20),
            view_slot: d(11),
            view: item(21),
        },
        writer_task: 2,
        writer_attempt: d(42),
        base_slot: d(60),
        replacement_slot: d(12),
        edit: Edit {
            project,
            base: paper.revision,
            next: d(76),
            path: "main.tex".into(),
            before: d(61),
            after: d(22),
        },
    };
    (paper, review)
}

struct Case {
    plan: Checked,
    rows: Vec<OwnerRow>,
    receipts: Vec<Receipt>,
    other: Receipt,
    paper: Manuscript,
    review: EvidenceEdit,
}

impl Case {
    fn new(include_b_in_draft: bool) -> Self {
        // Task 1 produces A; task 2 drafts a change from A and the TeX base.
        // Independent task 3 completes B after the user has selected A.
        let (mut f, mut writer) = paper_tasks();
        f.members[0].replicas = 2;
        f.tasks.push(Task {
            id: 3,
            ..f.tasks[0].clone()
        });
        f.assignments.push(Assignment {
            task: 3,
            ..f.assignments[0]
        });
        let mut third = f.contracts[0].clone();
        third.task = 3;
        third.inputs = vec![external_input(14)];
        third.outputs[0].slot = d(13);
        f.external.insert(d(14), item(22));
        if include_b_in_draft {
            f.tasks[1].dependencies.push(3);
            f.contracts[1].inputs.push(Input {
                port: third.outputs[0],
                producer: Some(3),
            });
            writer.inputs.insert(d(13), item(21));
        }
        f.contracts.push(third);
        let receipts = vec![f.receipt(1), writer];
        let rows = vec![
            OwnerRow {
                task: 1,
                phase: OwnerPhase::Accepted(d(41)),
                namespace: Some(d(8)),
            },
            OwnerRow {
                task: 2,
                phase: OwnerPhase::Accepted(d(42)),
                namespace: Some(d(8)),
            },
            OwnerRow {
                task: 3,
                phase: OwnerPhase::Pending,
                namespace: Some(d(8)),
            },
        ];
        let (paper, review) = paper_review(d(70), d(73));
        let mut other = f.receipt(3);
        // Equal view bytes, distinct source data, attempts and output slots.
        other.outputs.insert(d(13), item(21));
        Self {
            plan: f.check_limit(3).unwrap(),
            rows,
            receipts,
            other,
            paper,
            review,
        }
    }

    fn finish_b(&mut self) {
        self.receipts.insert(0, self.other.clone());
        self.rows[2].phase = OwnerPhase::Accepted(d(43));
    }

    fn preview(
        &self,
        review: &EvidenceEdit,
        visible: Option<&EvidenceEdit>,
        paper: &Manuscript,
    ) -> Result<Manuscript, PaperError> {
        preview_evidence(
            review,
            visible,
            paper,
            &self.plan,
            &self.rows,
            &self.receipts,
        )
    }
}

#[test]
fn later_equal_content_view_cannot_replace_the_selected_output() {
    let mut case = Case::new(false);
    let review = case.review.clone();
    let before = case.preview(&review, Some(&review), &case.paper).unwrap();
    case.finish_b();
    assert_eq!(
        case.preview(&review, Some(&review), &case.paper),
        Ok(before.clone())
    );
    assert_eq!(before.files["main.tex"], d(22));
    assert_eq!(before.files["refs.bib"], d(72));
    assert_eq!(case.paper.files["main.tex"], d(61));

    let mut wrong = review.clone();
    wrong.selected = SelectedView {
        task: 3,
        attempt: d(43),
        source_slot: d(14),
        source: case.other.inputs[&d(14)],
        view_slot: d(13),
        ..review.selected
    };
    assert_eq!(
        case.preview(&wrong, Some(&wrong), &case.paper),
        Err(PaperError::Drift)
    );
    wrong = review.clone();
    wrong.selected.source.content = d(99);
    assert_eq!(
        case.preview(&wrong, Some(&wrong), &case.paper),
        Err(PaperError::Drift)
    );
    wrong = review.clone();
    wrong.edit.after = d(90);
    assert_eq!(
        case.preview(&wrong, Some(&wrong), &case.paper),
        Err(PaperError::Drift)
    );
    assert_eq!(
        case.preview(&review, Some(&review), &before),
        Err(PaperError::Drift)
    );
}

#[test]
fn ambiguous_writer_inputs_are_held_even_if_the_graph_is_fully_accepted() {
    let mut case = Case::new(true);
    case.finish_b();
    let views = case
        .plan
        .owner_view(d(30), false, &case.rows, &case.receipts)
        .unwrap();
    assert!(views.values().all(|v| *v == TaskView::Accepted));
    let review = &case.review;
    assert_eq!(
        case.preview(review, Some(review), &case.paper),
        Err(PaperError::Drift)
    );
}

#[test]
fn changed_display_scope_and_lost_acceptance_hold_the_preview() {
    let mut case = Case::new(false);
    let review = case.review.clone();
    let mut other = review.clone();
    other.document = d(92);
    let mut policy = review.clone();
    policy.policy_generation += 1;
    let mut session = review.clone();
    session.session = d(93);
    for visible in [None, Some(&other), Some(&policy), Some(&session)] {
        assert_eq!(
            case.preview(&review, visible, &case.paper),
            Err(PaperError::Held)
        );
    }
    case.rows[0].phase = OwnerPhase::Draining(d(41));
    assert_eq!(
        case.preview(&review, Some(&review), &case.paper),
        Err(PaperError::Held)
    );
}

fn accept_paper_tasks(paper: &Manuscript, review: &EvidenceEdit) -> (LocalSequence, PolicyStamp) {
    let (f, writer) = paper_tasks();
    let manifest = local_manifest();
    let current = local_binding(&f, 1, &manifest).worker.current;
    let mut seq = local_sequence(&f, 32);
    for (receipt, start) in [(f.receipt(1), 100), (writer, 105)] {
        let task = receipt.task;
        let attempt = receipt.attempt;
        seq.reserve(attempt, local_binding(&f, task, &manifest), start)
            .unwrap();
        report(&mut seq, attempt, &current, start);
        assert_eq!(
            seq.settle(attempt, &current, start + 3, Some((2, 3))),
            Ok(ResultState::MeasuredReport)
        );
        let ledger = seq.snapshot();
        assert_eq!(
            seq.preview_paper_edit(review, Some(review), paper, current.policy, start + 3),
            Err(PaperError::Held)
        );
        assert_eq!(seq.view().unwrap()[&task], TaskView::AwaitingReceipt);
        assert_eq!(seq.snapshot(), ledger);
        seq.accept(receipt, current.policy, start + 4).unwrap();
    }
    (seq, current.policy)
}

#[test]
fn owner_previews_only_after_both_receipts_and_leaves_the_paper_and_ledger_intact() {
    let (paper, review) = paper_review(d(61), d(62));
    let original = paper.clone();
    let (mut seq, policy) = accept_paper_tasks(&paper, &review);
    let ledger = seq.snapshot();
    let views = seq.view().unwrap();
    assert!(views.values().all(|v| *v == TaskView::Accepted));
    assert_eq!(ledger.reserved, crate::budget::Amount::default());
    assert_eq!((ledger.spent.generated, ledger.spent.prompt), (4, 6));

    let preview = seq
        .preview_paper_edit(&review, Some(&review), &paper, policy, 110)
        .unwrap();
    assert_eq!(preview.revision, review.edit.next);
    assert_eq!(preview.files["main.tex"], review.edit.after);
    assert_eq!(preview.files["refs.bib"], original.files["refs.bib"]);
    assert_eq!(paper, original);
    assert_eq!(
        seq.preview_paper_edit(&review, None, &paper, policy, 111),
        Err(PaperError::Held)
    );
    let mut changed_file = paper.clone();
    changed_file.files.insert("main.tex".into(), d(83));
    let changed_revision = Manuscript {
        revision: preview.revision,
        ..paper.clone()
    };
    for changed in [changed_file, changed_revision] {
        assert_eq!(
            seq.preview_paper_edit(&review, Some(&review), &changed, policy, 112),
            Err(PaperError::Drift)
        );
    }
    assert_eq!(seq.view().unwrap(), views);
    assert_eq!(seq.snapshot(), ledger);
    seq.stop();
    assert_eq!(
        seq.preview_paper_edit(&review, Some(&review), &paper, policy, 113),
        Err(PaperError::Held)
    );
    assert!(seq.stopped());
}

#[test]
fn matching_review_and_display_do_not_override_owner_scope_or_accepted_identity() {
    let (paper, review) = paper_review(d(61), d(62));
    let (mut seq, policy) = accept_paper_tasks(&paper, &review);
    // A fresh sequence with identical scope and plan has no accepted work.
    let (fixture, _) = paper_tasks();
    let mut fresh = local_sequence(&fixture, 32);
    assert_eq!(
        fresh.preview_paper_edit(&review, Some(&review), &paper, policy, 110),
        Err(PaperError::Held)
    );
    let (foreign_paper, foreign_review) = paper_review(d(80), review.session);
    assert_eq!(
        seq.preview_paper_edit(
            &foreign_review,
            Some(&foreign_review),
            &foreign_paper,
            policy,
            110
        ),
        Err(PaperError::Held)
    );
    for other in [
        EvidenceEdit {
            session: d(81),
            ..review.clone()
        },
        EvidenceEdit {
            policy_generation: 2,
            ..review.clone()
        },
        EvidenceEdit {
            selected: SelectedView {
                plan: d(82),
                ..review.selected
            },
            ..review.clone()
        },
        EvidenceEdit {
            selected: SelectedView {
                attempt: d(83),
                ..review.selected
            },
            ..review.clone()
        },
        EvidenceEdit {
            writer_attempt: d(84),
            ..review.clone()
        },
    ] {
        assert_eq!(
            seq.preview_paper_edit(&other, Some(&other), &paper, policy, 110),
            Err(PaperError::Held)
        );
    }
    assert!(seq
        .preview_paper_edit(&review, Some(&review), &paper, policy, 110)
        .is_ok());
}

#[test]
fn preview_heartbeat_stops_on_deadline_or_changed_runtime_policy() {
    let (paper, review) = paper_review(d(61), d(62));
    for (now, generation, local_only) in [(200, 1, true), (110, 2, true), (110, 1, false)] {
        let (mut seq, admitted_policy) = accept_paper_tasks(&paper, &review);
        let ledger = seq.snapshot();
        let policy = PolicyStamp {
            generation,
            local_only,
        };
        assert_eq!(
            seq.preview_paper_edit(&review, Some(&review), &paper, policy, now),
            Err(PaperError::Held)
        );
        assert!(seq.stopped());
        assert_eq!(
            seq.preview_paper_edit(&review, Some(&review), &paper, admitted_policy, now),
            Err(PaperError::Held)
        );
        assert_eq!(seq.snapshot(), ledger);
    }
}
