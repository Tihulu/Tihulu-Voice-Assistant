// SPDX-License-Identifier: AGPL-3.0-only
//! Read-only, full-snapshot client projection. Not AG-UI wire conformance.
//! Trusted owner supplies scope, display authority and task views.
use crate::artifact_contract::TaskView;
use std::collections::BTreeMap;

type Digest = [u8; 32];
const MAX_TASKS: usize = 256;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Scope {
    pub project: Digest,
    pub session: Digest,
    pub run: Digest,
    pub revision: Digest,
    pub audience: Digest,
    pub policy: u64,
}

impl Scope {
    fn valid(self) -> bool {
        self.policy != 0
            && [
                self.project,
                self.session,
                self.run,
                self.revision,
                self.audience,
            ]
            .iter()
            .all(|id| *id != [0; 32])
    }
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Snapshot {
    pub scope: Scope,
    pub sequence: u64,
    pub tasks: BTreeMap<u16, TaskView>,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error {
    Scope,
    DisplayDenied,
    InvalidSnapshot,
    Stale,
}

pub struct ClientView {
    scope: Scope,
    watermark: u64,
    revoked: bool,
    displayed: Option<Snapshot>,
}

impl ClientView {
    pub fn new(scope: Scope) -> Result<Self, Error> {
        Self::with_owner_floor(scope, 0)
    }

    /// Resume with the trusted owner's last accepted sequence for this exact
    /// audience and run. The caller must authenticate and persist that floor;
    /// this object does not provide durable storage or authorize a new view.
    pub fn with_owner_floor(scope: Scope, floor: u64) -> Result<Self, Error> {
        if !scope.valid() {
            return Err(Error::Scope);
        }
        Ok(Self {
            scope,
            watermark: floor,
            revoked: false,
            displayed: None,
        })
    }

    /// The trusted owner may persist this monotonically for the exact scope.
    pub fn watermark(&self) -> u64 {
        self.watermark
    }

    /// Disconnect clears the visible payload but not the high-water mark.
    /// No client action can start or approve work.
    pub fn disconnect(&mut self) {
        self.displayed = None;
    }

    fn revoke(&mut self) {
        self.revoked = true;
        self.disconnect();
    }

    pub fn update(
        &mut self,
        current: Scope,
        display_allowed: bool,
        snapshot: Snapshot,
    ) -> Result<(), Error> {
        if current != self.scope || snapshot.scope != self.scope {
            self.revoke();
            return Err(Error::Scope);
        }
        if !display_allowed || self.revoked {
            self.revoke();
            return Err(Error::DisplayDenied);
        }
        if snapshot.sequence == 0 || snapshot.tasks.len() > MAX_TASKS {
            self.disconnect();
            return Err(Error::InvalidSnapshot);
        }
        // Complete snapshots can skip sequences. Deltas are not supported.
        // Reconnect requires a newer owner snapshot, not replayed cache.
        if snapshot.sequence <= self.watermark {
            if self.displayed.as_ref() == Some(&snapshot) {
                return Ok(());
            }
            self.disconnect();
            return Err(Error::Stale);
        }
        self.watermark = snapshot.sequence;
        self.displayed = Some(snapshot);
        Ok(())
    }

    /// Recheck live display authority even in the absence of new events.
    pub fn visible(&mut self, current: Scope, display_allowed: bool) -> Option<&Snapshot> {
        if current != self.scope || !display_allowed {
            self.revoke();
        }
        self.displayed.as_ref()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn scope() -> Scope {
        Scope {
            project: [1; 32],
            session: [2; 32],
            run: [3; 32],
            revision: [4; 32],
            audience: [5; 32],
            policy: 1,
        }
    }

    fn snapshot(sequence: u64, state: TaskView) -> Snapshot {
        Snapshot {
            scope: scope(),
            sequence,
            tasks: BTreeMap::from([(1, state)]),
        }
    }

    #[test]
    fn exact_snapshot_replay_is_idempotent_but_conflict_clears() {
        let mut client = ClientView::new(scope()).unwrap();
        let initial = snapshot(1, TaskView::Running);
        client.update(scope(), true, initial.clone()).unwrap();
        client.update(scope(), true, initial).unwrap();
        assert_eq!(
            client.update(scope(), true, snapshot(1, TaskView::Accepted)),
            Err(Error::Stale)
        );
        assert!(client.visible(scope(), true).is_none());
    }

    #[test]
    fn reconnect_requires_newer_complete_snapshot() {
        let mut client = ClientView::new(scope()).unwrap();
        client
            .update(scope(), true, snapshot(3, TaskView::Draining))
            .unwrap();
        client.disconnect();
        assert_eq!(
            client.update(scope(), true, snapshot(3, TaskView::Draining)),
            Err(Error::Stale)
        );
        client
            .update(scope(), true, snapshot(8, TaskView::NeedsReconcile))
            .unwrap();
        assert_eq!(
            client.visible(scope(), true).unwrap().tasks[&1],
            TaskView::NeedsReconcile
        );
    }

    #[test]
    fn revoke_without_event_and_foreign_scope_clear() {
        let mut client = ClientView::new(scope()).unwrap();
        client
            .update(scope(), true, snapshot(1, TaskView::Running))
            .unwrap();
        assert!(client.visible(scope(), false).is_none());
        assert_eq!(
            client.update(scope(), false, snapshot(2, TaskView::Running)),
            Err(Error::DisplayDenied)
        );
        // Restoring a boolean alone cannot reopen a revoked policy scope.
        assert_eq!(
            client.update(scope(), true, snapshot(3, TaskView::Running)),
            Err(Error::DisplayDenied)
        );
        let foreign = Scope {
            audience: [6; 32],
            ..scope()
        };
        assert_eq!(
            client.update(foreign, true, snapshot(3, TaskView::Running)),
            Err(Error::Scope)
        );
        assert!(client.visible(scope(), true).is_none());
    }

    #[test]
    fn full_snapshot_replaces_tasks_and_preserves_owner_states() {
        let mut client = ClientView::new(scope()).unwrap();
        for (index, state) in [
            TaskView::Candidate,
            TaskView::Prepared,
            TaskView::AwaitingReceipt,
            TaskView::WaitingDependency,
            TaskView::WaitingNamespace,
            TaskView::NeedsReplicaEvidence,
            TaskView::Stopped,
            TaskView::Held,
            TaskView::Running,
            TaskView::Draining,
            TaskView::NeedsReconcile,
            TaskView::Failed,
            TaskView::Cancelled,
            TaskView::Accepted,
        ]
        .into_iter()
        .enumerate()
        {
            client
                .update(scope(), true, snapshot(index as u64 + 1, state))
                .unwrap();
            assert_eq!(client.visible(scope(), true).unwrap().tasks[&1], state);
        }
        let empty = Snapshot {
            scope: scope(),
            sequence: 15,
            tasks: BTreeMap::new(),
        };
        client.update(scope(), true, empty).unwrap();
        assert!(client.visible(scope(), true).unwrap().tasks.is_empty());
    }

    #[test]
    fn restored_owner_floor_rejects_cache_replay_after_recreation() {
        let mut old = ClientView::new(scope()).unwrap();
        old.update(scope(), true, snapshot(7, TaskView::Running))
            .unwrap();
        old.disconnect();
        let mut client = ClientView::with_owner_floor(scope(), old.watermark()).unwrap();
        assert_eq!(
            client.update(scope(), true, snapshot(7, TaskView::Running)),
            Err(Error::Stale)
        );
        assert!(client.visible(scope(), true).is_none());
        client
            .update(scope(), true, snapshot(8, TaskView::Draining))
            .unwrap();
        assert_eq!(client.watermark(), 8);
    }

    #[test]
    fn exhausted_owner_sequence_does_not_wrap() {
        let mut client = ClientView::with_owner_floor(scope(), u64::MAX).unwrap();
        assert_eq!(
            client.update(scope(), true, snapshot(u64::MAX, TaskView::Accepted)),
            Err(Error::Stale)
        );
        assert_eq!(client.watermark(), u64::MAX);
    }

    #[test]
    fn invalid_snapshot_and_policy_change_fail_closed() {
        let mut client = ClientView::new(scope()).unwrap();
        let oversized = Snapshot {
            scope: scope(),
            sequence: 1,
            tasks: (0..257).map(|id| (id, TaskView::Held)).collect(),
        };
        assert_eq!(
            client.update(scope(), true, oversized),
            Err(Error::InvalidSnapshot)
        );
        assert_eq!(
            client.update(scope(), true, snapshot(0, TaskView::Running)),
            Err(Error::InvalidSnapshot)
        );
        client
            .update(scope(), true, snapshot(1, TaskView::Running))
            .unwrap();
        let changed = Scope {
            policy: 2,
            ..scope()
        };
        assert!(client.visible(changed, true).is_none());
        assert_eq!(
            client.update(changed, true, snapshot(2, TaskView::Running)),
            Err(Error::Scope)
        );
    }
}
