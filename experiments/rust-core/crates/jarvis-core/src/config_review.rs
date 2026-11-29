// SPDX-License-Identifier: AGPL-3.0-only
//! Pure configuration conversation and review preflight. No setting writes,
//! permission grants, backup IO or execution. The existing owner/approval
//! registry must authenticate decisions and bind canonical content digests.

use crate::harness_wave::PolicyStamp;
use std::collections::{BTreeMap, BTreeSet};

pub type Digest = [u8; 32];

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Mode {
    Detailed,
    Guided,
    Quick,
}

#[derive(Clone, Copy, Debug, Eq, Ord, PartialEq, PartialOrd)]
pub enum Topic {
    Goal,
    Models,
    Agents,
    Tools,
    Voice,
    Appearance,
    Privacy,
    Connections,
    Compute,
    Storage,
    Budget,
    Recovery,
}

const TOPICS: [Topic; 12] = [
    Topic::Goal,
    Topic::Models,
    Topic::Agents,
    Topic::Tools,
    Topic::Voice,
    Topic::Appearance,
    Topic::Privacy,
    Topic::Connections,
    Topic::Compute,
    Topic::Storage,
    Topic::Budget,
    Topic::Recovery,
];

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Question {
    pub id: u16,
    pub topic: Topic,
    pub options: BTreeSet<Digest>,
    pub recommended: Digest,
    pub delegable: bool,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Choice {
    Explicit(Digest),
    Recommended,
    Delegated,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Effect {
    Setting,
    LinkExisting,
    Download,
    Install,
    PermissionRequest,
    ExternalSetup,
    Remove,
    Publish,
    SourceBuild,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Change {
    pub question: u16,
    pub effect: Effect,
    pub target: Digest,
    pub before: Digest,
    pub after: Digest,
    pub details: Digest,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Review {
    pub session: Digest,
    pub current: Digest,
    pub candidate: Digest,
    pub policy: PolicyStamp,
    pub mode: Mode,
    pub questions: Vec<Question>,
    pub choices: BTreeMap<u16, Choice>,
    pub changes: Vec<Change>,
    // Digest of the exact user-visible dependency, cost and impact report.
    pub impact: Digest,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Backup {
    pub config: Digest,
    pub snapshot: Digest,
    pub verified: bool,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error {
    Invalid,
    Unanswered,
    Delegation,
    Drift,
    Backup,
}

/// The caller supplies actual question/option contents, full diff and a
/// trusted inventory. These labels do not prove the diff is complete.
pub fn validate(review: &Review) -> Result<(), Error> {
    if [
        review.session,
        review.current,
        review.candidate,
        review.impact,
    ]
    .contains(&[0; 32])
        || review.current == review.candidate
        || review.policy.generation == 0
        || review.questions.len() > 128
        || review.changes.is_empty()
        || review.changes.len() > 512
        || review.choices.len() > 128
    {
        return Err(Error::Invalid);
    }
    let mut questions = BTreeMap::new();
    let mut topics = BTreeSet::new();
    for q in &review.questions {
        if q.id == 0
            || q.options.is_empty()
            || q.options.len() > 32
            || q.options.contains(&[0; 32])
            || !q.options.contains(&q.recommended)
            || (q.topic == Topic::Privacy && q.delegable)
            || questions.insert(q.id, q).is_some()
        {
            return Err(Error::Invalid);
        }
        topics.insert(q.topic);
        match review.choices.get(&q.id) {
            Some(Choice::Explicit(value)) if q.options.contains(value) => {}
            Some(Choice::Recommended) => {}
            Some(Choice::Delegated) if q.delegable && review.mode != Mode::Detailed => {}
            Some(Choice::Delegated) => return Err(Error::Delegation),
            Some(Choice::Explicit(_)) => return Err(Error::Invalid),
            None => return Err(Error::Unanswered),
        }
    }
    if topics != BTreeSet::from(TOPICS) || review.choices.len() != questions.len() {
        return Err(Error::Unanswered);
    }
    let mut targets = BTreeSet::new();
    for change in &review.changes {
        if !questions.contains_key(&change.question)
            || [change.target, change.details].contains(&[0; 32])
            || change.before == change.after
            || !targets.insert(change.target)
        {
            return Err(Error::Invalid);
        }
        if matches!(
            change.effect,
            Effect::PermissionRequest | Effect::Remove | Effect::Publish | Effect::SourceBuild
        ) && review.choices.get(&change.question) == Some(&Choice::Delegated)
        {
            return Err(Error::Delegation);
        }
    }
    Ok(())
}

/// Resolve every choice for the final screen, preserving its provenance.
/// Delegation chooses the displayed recommendation, not an arbitrary value.
pub fn resolved(review: &Review) -> Result<BTreeMap<u16, (Digest, Choice)>, Error> {
    validate(review)?;
    Ok(review
        .questions
        .iter()
        .map(|q| {
            let choice = review.choices[&q.id];
            let value = match choice {
                Choice::Explicit(value) => value,
                Choice::Recommended | Choice::Delegated => q.recommended,
            };
            (q.id, (value, choice))
        })
        .collect())
}

/// Compare the complete reviewed and observed plan before the existing
/// approval registry is consulted. Equality is not affirmative consent.
pub fn recheck(reviewed: &Review, observed: &Review) -> Result<(), Error> {
    validate(observed)?;
    if reviewed != observed {
        return Err(Error::Drift);
    }
    Ok(())
}

/// After explicit owner approval, require a verified backup of the exact
/// pre-change state before the existing transaction owner may proceed.
/// This checks trusted observations only; it never writes or authorizes.
pub fn check_backup(reviewed: &Review, backup: Backup) -> Result<(), Error> {
    validate(reviewed)?;
    if !backup.verified || backup.snapshot == [0; 32] || backup.config != reviewed.current {
        return Err(Error::Backup);
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn review(mode: Mode) -> Review {
        let questions: Vec<_> = TOPICS
            .into_iter()
            .enumerate()
            .map(|(i, topic)| Question {
                id: i as u16 + 1,
                topic,
                options: BTreeSet::from([[10; 32], [11; 32]]),
                recommended: [10; 32],
                delegable: topic != Topic::Privacy,
            })
            .collect();
        let choices = questions
            .iter()
            .map(|q| (q.id, Choice::Recommended))
            .collect();
        Review {
            session: [1; 32],
            current: [2; 32],
            candidate: [3; 32],
            policy: PolicyStamp {
                generation: 1,
                local_only: true,
            },
            mode,
            questions,
            choices,
            changes: vec![Change {
                question: 2,
                effect: Effect::LinkExisting,
                target: [4; 32],
                before: [0; 32],
                after: [5; 32],
                details: [6; 32],
            }],
            impact: [7; 32],
        }
    }

    #[test]
    fn all_modes_require_complete_question_review() {
        for mode in [Mode::Detailed, Mode::Guided, Mode::Quick] {
            let mut r = review(mode);
            assert_eq!(validate(&r), Ok(()));
            r.choices.remove(&2);
            assert_eq!(validate(&r), Err(Error::Unanswered));
        }
    }

    #[test]
    fn quick_delegation_is_not_permission_or_unanswered_default() {
        let mut r = review(Mode::Quick);
        r.choices.insert(2, Choice::Delegated);
        assert_eq!(validate(&r), Ok(()));
        r.choices.insert(7, Choice::Delegated);
        assert_eq!(validate(&r), Err(Error::Delegation));
        r.choices.insert(7, Choice::Recommended);
        r.mode = Mode::Detailed;
        assert_eq!(validate(&r), Err(Error::Delegation));
    }

    #[test]
    fn exact_diff_and_policy_drift_refuse_review() {
        let r = review(Mode::Quick);
        let mut changed = r.clone();
        changed.changes[0].effect = Effect::Download;
        assert_eq!(recheck(&r, &changed), Err(Error::Drift));
        changed = r.clone();
        changed.impact = [99; 32];
        assert_eq!(recheck(&r, &changed), Err(Error::Drift));
        changed = r.clone();
        changed.policy.generation = 2;
        assert_eq!(recheck(&r, &changed), Err(Error::Drift));
    }

    #[test]
    fn missing_topic_or_unlisted_change_refused() {
        let mut r = review(Mode::Guided);
        r.questions.pop();
        r.choices.remove(&12);
        assert_eq!(validate(&r), Err(Error::Unanswered));
        let mut r = review(Mode::Guided);
        r.changes[0].question = 99;
        assert_eq!(validate(&r), Err(Error::Invalid));
        let mut r = review(Mode::Guided);
        r.changes.push(r.changes[0]);
        assert_eq!(validate(&r), Err(Error::Invalid));
    }

    #[test]
    fn backup_must_be_verified_and_match_current_config() {
        let r = review(Mode::Quick);
        let backup = Backup {
            config: r.current,
            snapshot: [8; 32],
            verified: true,
        };
        assert_eq!(check_backup(&r, backup), Ok(()));
        assert_eq!(
            check_backup(
                &r,
                Backup {
                    verified: false,
                    ..backup
                }
            ),
            Err(Error::Backup)
        );
        assert_eq!(
            check_backup(
                &r,
                Backup {
                    config: [99; 32],
                    ..backup
                }
            ),
            Err(Error::Backup)
        );
    }

    #[test]
    fn resolved_defaults_are_visible_and_sensitive_changes_cannot_be_delegated() {
        let mut r = review(Mode::Quick);
        r.choices.insert(2, Choice::Delegated);
        r.choices.insert(3, Choice::Explicit([11; 32]));
        let values = resolved(&r).unwrap();
        assert_eq!(values[&2], ([10; 32], Choice::Delegated));
        assert_eq!(values[&3], ([11; 32], Choice::Explicit([11; 32])));
        r.changes[0].effect = Effect::PermissionRequest;
        assert_eq!(validate(&r), Err(Error::Delegation));
        r.changes[0].effect = Effect::Remove;
        assert_eq!(validate(&r), Err(Error::Delegation));
        r.changes[0].effect = Effect::Publish;
        assert_eq!(validate(&r), Err(Error::Delegation));
        r.changes[0].effect = Effect::SourceBuild;
        assert_eq!(validate(&r), Err(Error::Delegation));
        r.questions[6].delegable = true;
        assert_eq!(validate(&r), Err(Error::Invalid));
    }

    #[test]
    fn final_review_does_not_approve_existing_registry_request() {
        use crate::approval::{Binding, Phase, Registry};
        let r = review(Mode::Quick);
        let binding = Binding {
            subject: r.session,
            action: [20; 32],
            policy: r.policy,
            expires_at: 100,
        };
        // Canonical action digest supplied by the trusted fixture caller.
        let mut registry = Registry::new(r.policy, 1).unwrap();
        let key = registry.register([21; 32], binding, r.policy, 1).unwrap();
        recheck(&r, &r).unwrap();
        resolved(&r).unwrap();
        assert_eq!(registry.phase(&key), Ok(Phase::Pending));
        // Explicit trusted owner decision, separate from the model's draft.
        let receipt = registry.approve(&key, &binding, r.policy, 2).unwrap();
        check_backup(
            &r,
            Backup {
                config: r.current,
                snapshot: [8; 32],
                verified: true,
            },
        )
        .unwrap();
        registry
            .consume(&key, &receipt, &binding, r.policy, 3)
            .unwrap();
        assert_eq!(registry.phase(&key), Ok(Phase::Consumed));
        assert!(registry
            .consume(&key, &receipt, &binding, r.policy, 4)
            .is_err());
    }
}
