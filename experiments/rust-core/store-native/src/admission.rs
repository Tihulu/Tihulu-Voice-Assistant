// SPDX-License-Identifier: AGPL-3.0-only
//! Disposable composition of the existing wave ledger and durable barrier.
//! No OS launch, authenticated evidence, provider IO, or real permission grant.
use crate::replay::guarded::budgeted::{BudgetStore, Usage};
use crate::replay::guarded::{GuardedReplayStore, Peer, Unresolved};
use crate::replay::Digest;
use crate::{Error, Id};
use jarvis_core::acp_v1::{Adapter, CancelObservation, CancelPlan, Ingress};
use jarvis_core::approval_broker::{self, Broker, Observation, Request};
use jarvis_core::budget::{Amount, Snapshot};
use jarvis_core::harness_wave::{
    self, Current, HarnessWave, PolicyStamp, ResultState, Worker, WorkerKey,
};
use jarvis_core::session::Session;
use jarvis_core::synthetic_transport::Identity;
use std::collections::{BTreeMap, BTreeSet};
use std::sync::{Arc, Mutex, MutexGuard};

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum AdmissionError {
    Storage(Error),
    Wave(harness_wave::Error),
    Review(approval_broker::Error),
    Invalid,
    Busy,
    OwnerStopped,
}

struct Review {
    turn: Digest,
    broker: Broker,
    denied: BTreeSet<Digest>,
}

struct Active {
    attempt: Digest,
    peers: Vec<Peer>,
    review: Option<Review>,
}

enum AdmissionStore {
    Legacy(GuardedReplayStore),
    Budgeted(BudgetStore),
}

impl AdmissionStore {
    fn verify_scope(&self, project: Id, session: Id) -> Result<(), Error> {
        match self {
            Self::Legacy(s) => s.verify_scope(project, session),
            Self::Budgeted(s) => s.verify_scope(project, session),
        }
    }

    fn unresolved(&self, session: Id) -> Result<Option<Unresolved>, Error> {
        match self {
            Self::Legacy(s) => s.unresolved(session),
            Self::Budgeted(s) => s.unresolved(session),
        }
    }

    #[allow(clippy::too_many_arguments)]
    fn claim_wave(
        &mut self,
        project: Id,
        session: Id,
        label: &str,
        attempt: Digest,
        peers: &[Peer],
        demand: Amount,
        policy: PolicyStamp,
    ) -> Result<(), Error> {
        match self {
            Self::Legacy(s) => s.claim_wave(project, session, label, attempt, peers),
            Self::Budgeted(s) => {
                s.claim_wave_with_policy(project, session, label, attempt, peers, demand, policy)
            }
        }
    }

    fn burn_approval(
        &mut self,
        session: Id,
        attempt: Digest,
        worker: Digest,
        request: Digest,
        action: Digest,
    ) -> Result<(), Error> {
        match self {
            Self::Legacy(s) => s.burn_approval(session, attempt, worker, request, action),
            Self::Budgeted(s) => s.burn_approval(session, attempt, worker, request, action),
        }
    }

    fn observe_drained(
        &mut self,
        session: Id,
        attempt: Digest,
        peers: &[Peer],
    ) -> Result<(), Error> {
        match self {
            Self::Legacy(s) => s.observe_drained(session, attempt, peers),
            Self::Budgeted(s) => s.observe_drained(session, attempt, peers),
        }
    }
}

pub struct GuardedWave {
    store: AdmissionStore,
    wave: HarnessWave,
    project: Id,
    session: Id,
    active: Option<Active>,
    stop_gate: Option<Arc<Mutex<bool>>>,
    // Drop the store and wave before releasing the cooperating owner lock.
    #[cfg(target_os = "linux")]
    _owner_lock: Option<std::sync::Arc<std::fs::File>>,
    #[cfg(target_os = "linux")]
    _scope_owner: Option<std::sync::Arc<()>>,
    #[cfg(target_os = "linux")]
    fixture_path: Option<crate::replay::budget_owner::FixturePath>,
}

/// Explicit injective mapping from existing 16-byte DB namespaces to
/// synthetic 32-byte transport scope. Not a hash or authentication scheme.
fn expand(prefix: &[u8; 16], id: Id) -> Digest {
    let mut result = [0; 32];
    result[..16].copy_from_slice(prefix);
    result[16..].copy_from_slice(&id);
    result
}

pub fn project_scope(id: Id) -> Digest {
    expand(b"JARVIS-PROJECT-1", id)
}

pub fn session_scope(id: Id) -> Digest {
    expand(b"JARVIS-SESSION-1", id)
}

impl GuardedWave {
    pub fn new(
        store: GuardedReplayStore,
        session: Session,
        project: Id,
        session_id: Id,
    ) -> Result<Self, AdmissionError> {
        Self::with_store(AdmissionStore::Legacy(store), session, project, session_id)
    }

    /// The durable budget is charged from the existing wave's exact
    /// reservation, never a separate caller-supplied accounting amount.
    pub fn new_budgeted(
        store: BudgetStore,
        session: Session,
        project: Id,
        session_id: Id,
    ) -> Result<Self, AdmissionError> {
        Self::with_store(
            AdmissionStore::Budgeted(store),
            session,
            project,
            session_id,
        )
    }

    fn with_store(
        store: AdmissionStore,
        session: Session,
        project: Id,
        session_id: Id,
    ) -> Result<Self, AdmissionError> {
        if project == [0; 16] || session_id == [0; 16] {
            return Err(AdmissionError::Invalid);
        }
        store
            .verify_scope(project, session_id)
            .map_err(AdmissionError::Storage)?;
        if store
            .unresolved(session_id)
            .map_err(AdmissionError::Storage)?
            .is_some()
        {
            return Err(AdmissionError::Busy);
        }
        let wave =
            HarnessWave::new_scoped(session, project_scope(project), session_scope(session_id))
                .map_err(AdmissionError::Wave)?;
        Ok(Self {
            store,
            wave,
            project,
            session: session_id,
            active: None,
            stop_gate: None,
            #[cfg(target_os = "linux")]
            _owner_lock: None,
            #[cfg(target_os = "linux")]
            _scope_owner: None,
            #[cfg(target_os = "linux")]
            fixture_path: None,
        })
    }

    #[cfg(target_os = "linux")]
    pub(crate) fn retain_lock(mut self, lock: std::fs::File) -> Self {
        self._owner_lock = Some(std::sync::Arc::new(lock));
        self
    }

    #[cfg(target_os = "linux")]
    pub(crate) fn retain_shared_lock(
        mut self,
        lock: std::sync::Arc<std::fs::File>,
        scope: std::sync::Arc<()>,
        stop_gate: Arc<Mutex<bool>>,
        fixture_path: crate::replay::budget_owner::FixturePath,
    ) -> Self {
        self._owner_lock = Some(lock);
        self._scope_owner = Some(scope);
        self.stop_gate = Some(stop_gate);
        self.fixture_path = Some(fixture_path);
        self
    }

    pub fn snapshot(&self) -> Snapshot {
        self.wave.snapshot()
    }

    // Metadata only. Trusted stable directory remains a fixture prerequisite.
    fn check_fixture_path(&self) -> Result<(), Error> {
        #[cfg(target_os = "linux")]
        if let Some(path) = &self.fixture_path {
            path.check(self._owner_lock.as_deref().ok_or(Error::Invalid)?)?;
        }
        Ok(())
    }

    pub fn durable_usage(&self) -> Result<Option<Usage>, AdmissionError> {
        self.check_fixture_path().map_err(AdmissionError::Storage)?;
        match &self.store {
            AdmissionStore::Legacy(_) => Ok(None),
            AdmissionStore::Budgeted(s) => s.usage().map(Some).map_err(AdmissionError::Storage),
        }
    }

    pub fn stopped(&self) -> bool {
        self.wave.stopped()
            || self
                .stop_gate
                .as_ref()
                .is_some_and(|gate| gate.lock().map(|stopped| *stopped).unwrap_or(true))
    }

    // The cooperating owner and all of its wrappers serialize effect
    // boundaries with the same gate. No OS effect is performed here.
    // Direct trusted fixture connections also recheck persisted stop.
    fn check_owner<'a>(
        &mut self,
        gate: &'a Option<Arc<Mutex<bool>>>,
    ) -> Result<Option<MutexGuard<'a, bool>>, AdmissionError> {
        let guard = match gate.as_ref().map(|g| g.lock()).transpose() {
            Ok(guard) => guard,
            Err(_) => {
                self.wave.stop();
                return Err(AdmissionError::OwnerStopped);
            }
        };
        if guard.as_ref().is_some_and(|stopped| **stopped) {
            self.wave.stop();
            return Err(AdmissionError::OwnerStopped);
        }
        if let Err(error) = self.check_fixture_path() {
            self.wave.stop();
            return Err(AdmissionError::Storage(error));
        }
        if let AdmissionStore::Budgeted(store) = &self.store {
            match store.stopped() {
                Ok(false) => {}
                Ok(true) => {
                    self.wave.stop();
                    return Err(AdmissionError::OwnerStopped);
                }
                Err(error) => {
                    self.wave.stop();
                    return Err(AdmissionError::Storage(error));
                }
            }
        }
        Ok(guard)
    }

    /// All workers in this fixture use preplanned transport identities.
    /// Reserve purely in memory, then commit durable admission before any
    /// dispatch key escapes. If commit fails, stop and void prepared rows.
    pub fn prepare(
        &mut self,
        label: &str,
        workers: Vec<Worker<'_>>,
        planned: BTreeMap<String, Identity>,
        now: u64,
    ) -> Result<Vec<WorkerKey>, AdmissionError> {
        let gate = self.stop_gate.clone();
        let _guard = self.check_owner(&gate)?;
        if self.active.is_some() {
            return Err(AdmissionError::Busy);
        }
        if workers.is_empty() || workers.len() != planned.len() || workers.len() > 10 {
            return Err(AdmissionError::Invalid);
        }
        let identities = workers
            .iter()
            .map(|worker| {
                planned
                    .get(&worker.demand.worker)
                    .copied()
                    .ok_or(AdmissionError::Invalid)
            })
            .collect::<Result<Vec<_>, _>>()?;
        let attempt = identities[0].attempt;
        let policy = workers[0].current.policy;
        let peers: Vec<_> = identities
            .iter()
            .map(|id| (id.worker, id.connection))
            .collect();
        let keys = self
            .wave
            .reserve_with_transport(label, workers, planned, now)
            .map_err(AdmissionError::Wave)?;
        let demand = self.wave.snapshot().reserved;
        if let Err(error) = self.store.claim_wave(
            self.project,
            self.session,
            label,
            attempt,
            &peers,
            demand,
            policy,
        ) {
            self.wave.stop();
            for (key, identity) in keys.iter().zip(identities) {
                self.wave
                    .void_transport_unstarted(key, identity)
                    .map_err(AdmissionError::Wave)?;
            }
            return Err(AdmissionError::Storage(error));
        }
        self.active = Some(Active {
            attempt,
            peers,
            review: None,
        });
        Ok(keys)
    }

    /// Initial coordination bridge for one reviewed local ACP root task.
    /// Durable admission uses the existing budget, replay and owner gate.
    /// No dependent task, effect permission or artifact acceptance here.
    pub fn prepare_coordination_root(
        &mut self,
        checked: &jarvis_core::artifact_contract::Checked,
        binding: jarvis_core::artifact_contract::LocalBinding<'_>,
        reviewed_pin: Digest,
        identity: Identity,
        now: u64,
    ) -> Result<Vec<WorkerKey>, AdmissionError> {
        if !matches!(&self.store, AdmissionStore::Budgeted(_))
            || self.stop_gate.is_none()
            || identity.project != project_scope(self.project)
            || identity.session != session_scope(self.session)
        {
            return Err(AdmissionError::Invalid);
        }
        let label = checked
            .local_acp_root_label(&binding, reviewed_pin)
            .map_err(|_| AdmissionError::Invalid)?;
        let planned = BTreeMap::from([(binding.worker.demand.worker.clone(), identity)]);
        self.prepare(&label, vec![binding.worker], planned, now)
    }

    /// The trusted owner explicitly predeclares the turn namespace.
    /// Existing plain prepare does not enable typed approval review.
    pub fn prepare_for_turn(
        &mut self,
        label: &str,
        turn: Digest,
        workers: Vec<Worker<'_>>,
        planned: BTreeMap<String, Identity>,
        now: u64,
    ) -> Result<Vec<WorkerKey>, AdmissionError> {
        if turn == [0; 32] {
            return Err(AdmissionError::Invalid);
        }
        let stamp = workers
            .first()
            .ok_or(AdmissionError::Invalid)?
            .current
            .policy;
        let broker = Broker::new(
            project_scope(self.project),
            session_scope(self.session),
            stamp,
            now,
        )
        .map_err(AdmissionError::Review)?;
        let keys = self.prepare(label, workers, planned, now)?;
        self.active.as_mut().ok_or(AdmissionError::Invalid)?.review = Some(Review {
            turn,
            broker,
            denied: BTreeSet::new(),
        });
        Ok(keys)
    }

    /// Only the exact approval-needed event's owner may record a denied
    /// typed request. Register/revoke via the existing Broker, then persist
    /// its denial history. Never issue an affirmative receipt or resume.
    pub fn record_denied_approval(
        &mut self,
        key: &WorkerKey,
        current: &Current<'_>,
        source: Identity,
        id: Digest,
        request: &Request,
        now: u64,
    ) -> Result<(), AdmissionError> {
        let gate = self.stop_gate.clone();
        let _guard = self.check_owner(&gate)?;
        self.wave
            .check_denied_review(key, current, source)
            .map_err(AdmissionError::Wave)?;
        let active = self.active.as_mut().ok_or(AdmissionError::Invalid)?;
        let review = active.review.as_mut().ok_or(AdmissionError::Invalid)?;
        let scope = request.scope;
        if scope.project != source.project
            || scope.session != source.session
            || scope.attempt != active.attempt
            || scope.attempt != source.attempt
            || scope.worker != source.worker
            || scope.turn != review.turn
            || &request.manifest != current.manifest
            || review.denied.contains(&source.worker)
        {
            return Err(AdmissionError::Invalid);
        }
        let observed = Observation {
            request,
            allowed: current.allowed,
            policy: current.policy,
        };
        let key = review
            .broker
            .register(id, request, &observed, now)
            .map_err(AdmissionError::Review)?;
        review.broker.revoke(&key).map_err(AdmissionError::Review)?;
        // Even a storage failure cannot retry or resurrect this review.
        review.denied.insert(source.worker);
        self.store
            .burn_approval(
                self.session,
                source.attempt,
                source.worker,
                id,
                request.binding.action,
            )
            .map_err(AdmissionError::Storage)
    }

    pub fn bind(
        &mut self,
        key: &WorkerKey,
        current: &Current<'_>,
        source: Identity,
        now: u64,
    ) -> Result<(), AdmissionError> {
        let gate = self.stop_gate.clone();
        let _guard = self.check_owner(&gate)?;
        self.wave
            .bind_transport(key, current, source, now)
            .map_err(AdmissionError::Wave)
    }

    /// Typed handshake must be ready before binding a durably admitted row.
    pub fn bind_acp_v1(
        &mut self,
        key: &WorkerKey,
        current: &Current<'_>,
        source: Identity,
        adapter: &Adapter,
        now: u64,
    ) -> Result<(), AdmissionError> {
        let gate = self.stop_gate.clone();
        let _guard = self.check_owner(&gate)?;
        if self.active.is_none() {
            return Err(AdmissionError::Invalid);
        }
        self.wave
            .bind_acp_v1(key, current, source, adapter, now)
            .map_err(AdmissionError::Wave)
    }

    pub fn record_acp_v1(
        &mut self,
        key: &WorkerKey,
        current: &Current<'_>,
        now: u64,
        adapter: &mut Adapter,
        ingress: Ingress<'_>,
    ) -> Result<(), AdmissionError> {
        let gate = self.stop_gate.clone();
        let _guard = self.check_owner(&gate)?;
        if self.active.is_none() {
            return Err(AdmissionError::Invalid);
        }
        self.wave
            .record_acp_v1(key, current, now, adapter, ingress)
            .map_err(AdmissionError::Wave)
    }

    pub fn cancel_acp_v1(
        &mut self,
        key: &WorkerKey,
        source: Identity,
        adapter: &mut Adapter,
    ) -> Result<CancelPlan, AdmissionError> {
        if self.active.is_none() {
            return Err(AdmissionError::Invalid);
        }
        self.wave
            .cancel_acp_v1(key, source, adapter)
            .map_err(AdmissionError::Wave)
    }

    pub fn cancel_pending_acp_permission(
        &mut self,
        key: &WorkerKey,
        source: Identity,
        adapter: &mut Adapter,
        session_id: &str,
        rpc_id: u64,
    ) -> Result<CancelPlan, AdmissionError> {
        if self.active.is_none() {
            return Err(AdmissionError::Invalid);
        }
        self.wave
            .cancel_pending_acp_permission(key, source, adapter, session_id, rpc_id)
            .map_err(AdmissionError::Wave)
    }

    pub fn observe_acp_cancellation(
        &mut self,
        key: &WorkerKey,
        adapter: &mut Adapter,
        ingress: Ingress<'_>,
    ) -> Result<CancelObservation, AdmissionError> {
        if self.active.is_none() {
            return Err(AdmissionError::Invalid);
        }
        self.wave
            .observe_acp_cancellation(key, adapter, ingress)
            .map_err(AdmissionError::Wave)
    }

    pub fn dispatch(
        &mut self,
        key: &WorkerKey,
        current: &Current<'_>,
        now: u64,
    ) -> Result<(), AdmissionError> {
        let gate = self.stop_gate.clone();
        let _guard = self.check_owner(&gate)?;
        if self.active.is_none() {
            return Err(AdmissionError::Invalid);
        }
        self.wave
            .dispatch(key, current, now)
            .map_err(AdmissionError::Wave)
    }

    pub fn dispatch_acp_v1(
        &mut self,
        key: &WorkerKey,
        current: &Current<'_>,
        source: Identity,
        adapter: &Adapter,
        now: u64,
    ) -> Result<(), AdmissionError> {
        let gate = self.stop_gate.clone();
        let _guard = self.check_owner(&gate)?;
        if self.active.is_none() {
            return Err(AdmissionError::Invalid);
        }
        self.wave
            .dispatch_acp_v1(key, current, source, adapter, now)
            .map_err(AdmissionError::Wave)
    }

    pub fn record_chunk(
        &mut self,
        key: &WorkerKey,
        current: &Current<'_>,
        now: u64,
        source: Identity,
        bytes: &[u8],
    ) -> Result<(), AdmissionError> {
        let gate = self.stop_gate.clone();
        let _guard = self.check_owner(&gate)?;
        self.wave
            .record_chunk(key, current, now, source, bytes)
            .map_err(AdmissionError::Wave)
    }

    pub fn tick(&mut self, now: u64, policy: PolicyStamp) -> Result<(), AdmissionError> {
        let gate = self.stop_gate.clone();
        let _guard = self.check_owner(&gate)?;
        self.wave.tick(now, policy).map_err(AdmissionError::Wave)
    }

    pub fn resize_memory(&mut self, ram: u64, vram: u64) -> Result<(), AdmissionError> {
        self.wave
            .resize_memory(ram, vram)
            .map_err(AdmissionError::Wave)
    }

    pub fn stop(&mut self) {
        self.wave.stop();
    }

    pub fn disconnect(&mut self, key: &WorkerKey, source: Identity) -> Result<(), AdmissionError> {
        self.wave
            .disconnect_transport(key, source)
            .map_err(AdmissionError::Wave)
    }

    pub fn settle(
        &mut self,
        key: &WorkerKey,
        current: &Current<'_>,
        now: u64,
        source: Identity,
        measured: Option<(u64, u64)>,
    ) -> Result<ResultState, AdmissionError> {
        let gate = self.stop_gate.clone();
        let _guard = self.check_owner(&gate).ok().flatten();
        self.wave
            .settle_transport(key, current, now, source, measured)
            .map_err(AdmissionError::Wave)
    }

    pub fn void_unstarted(
        &mut self,
        key: &WorkerKey,
        source: Identity,
    ) -> Result<(), AdmissionError> {
        self.wave
            .void_transport_unstarted(key, source)
            .map_err(AdmissionError::Wave)
    }

    /// All exact trusted terminal observations must have reached the
    /// existing wave before clearing the durable barrier. Drop never clears.
    pub fn finish(&mut self) -> Result<(), AdmissionError> {
        let active = self.active.as_ref().ok_or(AdmissionError::Invalid)?;
        if !self.wave.idle() {
            return Err(AdmissionError::Busy);
        }
        if let Err(error) = self.check_fixture_path() {
            self.wave.stop();
            return Err(AdmissionError::Storage(error));
        }
        if let Err(error) = self
            .store
            .observe_drained(self.session, active.attempt, &active.peers)
        {
            self.wave.stop();
            return Err(AdmissionError::Storage(error));
        }
        self.active = None;
        Ok(())
    }
}

/// Restricted, cooperating-owner synthetic pilot. The existing GuardedWave
/// is the only reservation and transport owner. Receipts are in memory;
/// reopening a plan with any durable history is deliberately refused.
pub struct CoordinationPilot {
    checked: jarvis_core::artifact_contract::Checked,
    wave: GuardedWave,
    policy: PolicyStamp,
    reviewed: BTreeMap<u16, Digest>,
    receipts: Vec<jarvis_core::artifact_contract::Receipt>,
    accepted: BTreeMap<u16, Digest>,
    active: Option<PilotAttempt>,
}

struct PilotAttempt {
    task: u16,
    identity: Identity,
    key: Option<WorkerKey>,
}

impl CoordinationPilot {
    #[cfg(target_os = "linux")]
    pub(crate) fn new(
        mut wave: GuardedWave,
        checked: jarvis_core::artifact_contract::Checked,
        policy: PolicyStamp,
        reviewed: BTreeMap<u16, Digest>,
    ) -> Result<Self, AdmissionError> {
        if policy.generation == 0
            || !policy.local_only
            || reviewed.is_empty()
            || reviewed.len() > 256
            || reviewed.values().any(|pin| *pin == [0; 32])
        {
            return Err(AdmissionError::Invalid);
        }
        let gate = wave.stop_gate.clone();
        {
            let _guard = wave.check_owner(&gate)?;
            let AdmissionStore::Budgeted(store) = &wave.store else {
                return Err(AdmissionError::Invalid);
            };
            if store.policy().map_err(AdmissionError::Storage)? != policy {
                return Err(AdmissionError::Invalid);
            }
            if store
                .has_coordination_history(wave.session, checked.revision())
                .map_err(AdmissionError::Storage)?
            {
                return Err(AdmissionError::Busy);
            }
        }
        Ok(Self {
            checked,
            wave,
            policy,
            reviewed,
            receipts: Vec::new(),
            accepted: BTreeMap::new(),
            active: None,
        })
    }

    pub fn snapshot(&self) -> Snapshot {
        self.wave.snapshot()
    }

    pub fn accepted_count(&self) -> usize {
        self.accepted.len()
    }

    pub fn stopped(&self) -> bool {
        self.wave.stopped()
    }

    pub fn stop(&mut self) {
        self.wave.stop();
    }

    pub fn tick(&mut self, now: u64, policy: PolicyStamp) -> Result<(), AdmissionError> {
        if policy != self.policy {
            self.stop();
            return Err(AdmissionError::Invalid);
        }
        self.wave.tick(now, policy)
    }

    pub fn prepare(
        &mut self,
        binding: jarvis_core::artifact_contract::LocalBinding<'_>,
        identity: Identity,
        now: u64,
    ) -> Result<(), AdmissionError> {
        if self.active.is_some() || self.stopped() {
            return Err(AdmissionError::Busy);
        }
        if identity.project != project_scope(self.wave.project)
            || identity.session != session_scope(self.wave.session)
            || binding.worker.current.policy != self.policy
        {
            return Err(AdmissionError::Invalid);
        }
        let task = binding.task;
        let pin = *self.reviewed.get(&task).ok_or(AdmissionError::Invalid)?;
        let label = self
            .checked
            .local_acp_ready_label(&binding, pin, &self.receipts, &self.accepted)
            .map_err(|_| AdmissionError::Invalid)?;
        let planned = BTreeMap::from([(binding.worker.demand.worker.clone(), identity)]);
        let mut keys = self
            .wave
            .prepare(&label, vec![binding.worker], planned, now)?;
        let key = keys.pop().expect("one worker prepared");
        self.active = Some(PilotAttempt {
            task,
            identity,
            key: Some(key),
        });
        Ok(())
    }

    pub fn bind(
        &mut self,
        current: &Current<'_>,
        source: Identity,
        adapter: &Adapter,
        now: u64,
    ) -> Result<(), AdmissionError> {
        let a = self.active.as_ref().ok_or(AdmissionError::Invalid)?;
        if a.identity != source {
            return Err(AdmissionError::Invalid);
        }
        let key = a.key.as_ref().ok_or(AdmissionError::Invalid)?;
        self.wave.bind_acp_v1(key, current, source, adapter, now)
    }

    pub fn dispatch(
        &mut self,
        current: &Current<'_>,
        source: Identity,
        adapter: &Adapter,
        now: u64,
    ) -> Result<(), AdmissionError> {
        let a = self.active.as_ref().ok_or(AdmissionError::Invalid)?;
        if a.identity != source {
            return Err(AdmissionError::Invalid);
        }
        let key = a.key.as_ref().ok_or(AdmissionError::Invalid)?;
        self.wave
            .dispatch_acp_v1(key, current, source, adapter, now)
    }

    pub fn record(
        &mut self,
        current: &Current<'_>,
        now: u64,
        adapter: &mut Adapter,
        ingress: Ingress<'_>,
    ) -> Result<(), AdmissionError> {
        let a = self.active.as_ref().ok_or(AdmissionError::Invalid)?;
        if a.identity != ingress.source {
            return Err(AdmissionError::Invalid);
        }
        let key = a.key.as_ref().ok_or(AdmissionError::Invalid)?;
        self.wave.record_acp_v1(key, current, now, adapter, ingress)
    }

    /// Caller supplies trusted synthetic exit and usage observations.
    /// A report and durable drain are necessary but not artifact acceptance.
    pub fn settle(
        &mut self,
        current: &Current<'_>,
        now: u64,
        source: Identity,
        measured: Option<(u64, u64)>,
    ) -> Result<ResultState, AdmissionError> {
        let a = self.active.as_mut().ok_or(AdmissionError::Invalid)?;
        if a.identity != source {
            return Err(AdmissionError::Invalid);
        }
        let key = a.key.as_ref().ok_or(AdmissionError::Invalid)?;
        let result = self.wave.settle(key, current, now, source, measured)?;
        a.key = None;
        if let Err(error) = self.wave.finish() {
            self.wave.stop();
            return Err(error);
        }
        if result != ResultState::MeasuredReport || self.wave.stopped() {
            self.wave.stop();
            self.active = None;
        }
        Ok(result)
    }

    /// Trusted caller supplies independently checked artifact evidence.
    /// No hashing of real files or durable acceptance in this pilot.
    pub fn accept(
        &mut self,
        receipt: jarvis_core::artifact_contract::Receipt,
        now: u64,
        policy: PolicyStamp,
    ) -> Result<(), AdmissionError> {
        let a = self.active.as_ref().ok_or(AdmissionError::Invalid)?;
        if a.key.is_some()
            || receipt.task != a.task
            || receipt.attempt != a.identity.attempt
            || receipt.inputs.len() > 64
            || receipt.outputs.len() > 64
        {
            return Err(AdmissionError::Invalid);
        }
        let task = a.task;
        let attempt = a.identity.attempt;
        self.tick(now, policy)?;
        let mut accepted = self.accepted.clone();
        if accepted.insert(task, attempt).is_some() {
            return Err(AdmissionError::Invalid);
        }
        let mut receipts = self.receipts.clone();
        receipts.push(receipt);
        self.checked
            .dependency_ready(&receipts, &accepted)
            .map_err(|_| AdmissionError::Invalid)?;
        self.accepted = accepted;
        self.receipts = receipts;
        self.active = None;
        Ok(())
    }

    /// Only after trusted never-started evidence; stop is sticky.
    pub fn void_unstarted(&mut self, source: Identity) -> Result<(), AdmissionError> {
        let a = self.active.as_ref().ok_or(AdmissionError::Invalid)?;
        if a.identity != source {
            return Err(AdmissionError::Invalid);
        }
        let key = a.key.as_ref().ok_or(AdmissionError::Invalid)?;
        self.wave.void_unstarted(key, source)?;
        self.wave.stop();
        self.wave.finish()?;
        self.active = None;
        Ok(())
    }
}
