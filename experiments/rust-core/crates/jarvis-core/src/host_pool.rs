// SPDX-License-Identifier: AGPL-3.0-only
//! Synthetic single-owner budget partitions across sessions. No OS, durable
//! owner, actual resource measurement or process-exit proof. The existing
//! ledger owns all partitions, and each private wave owns its worker leases.
use crate::acp_v1::{Adapter, CancelObservation, CancelPlan, Ingress};
use crate::budget::{self, Amount, Demand, Lease, Ledger, Snapshot, MAX_WAVE};
use crate::harness::{Event, Protocol};
use crate::harness_wave::{
    self, Current, HarnessWave, PolicyStamp, ResultState, Worker, WorkerKey,
};
use crate::session::{self, Session};
use crate::synthetic_transport::Identity;
use std::collections::{BTreeMap, BTreeSet};
use std::sync::Arc;

pub const MAX_SESSIONS: usize = 10;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Limits {
    pub sessions: usize,
    pub workers: usize,
}

impl Default for Limits {
    fn default() -> Self {
        Self {
            sessions: MAX_SESSIONS,
            workers: MAX_WAVE,
        }
    }
}

impl Limits {
    fn valid(self) -> bool {
        (1..=MAX_SESSIONS).contains(&self.sessions) && (1..=MAX_WAVE).contains(&self.workers)
    }
}

/// Synthetic accounting, not host telemetry. Partitions include their
/// children's spent token amounts; do not add charged to allocated.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Usage {
    pub capacity: Amount,
    pub allocated: Amount,
    pub worker_reserved: Amount,
    pub charged: Amount,
    pub retired_charges: Amount,
    pub sessions: usize,
    pub workers: usize,
    pub limits: Limits,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error {
    Budget(budget::Error),
    Session(session::Error),
    Wave(harness_wave::Error),
    Foreign,
    Busy,
    Duplicate,
    Limit,
    Closed,
    Unsupported,
    PolicyDrift,
    ClockRegression,
    InvalidLimits,
}

#[derive(Debug)]
pub struct SessionKey {
    name: String,
    identity: Arc<()>,
}

pub struct Spec {
    pub name: String,
    pub project: [u8; 32],
    pub session: [u8; 32],
    pub capacity: Amount,
    pub now: u64,
    pub total_ns: u64,
    pub worker_ns: u64,
}

struct Row {
    identity: Arc<()>,
    lease: Lease,
    wave: HarnessWave,
}

pub struct Pool {
    ledger: Ledger,
    rows: BTreeMap<String, Row>,
    seen_scopes: BTreeSet<([u8; 32], [u8; 32])>,
    stopped: bool,
    policy: Option<PolicyStamp>,
    last_observation: Option<u64>,
    limits: Limits,
}

impl Pool {
    pub fn new(capacity: Amount) -> Result<Self, Error> {
        Self::with_limits(capacity, Limits::default())
    }

    pub fn with_limits(capacity: Amount, limits: Limits) -> Result<Self, Error> {
        if !limits.valid() {
            return Err(Error::InvalidLimits);
        }
        Ok(Self {
            ledger: Ledger::new(capacity).map_err(Error::Budget)?,
            rows: BTreeMap::new(),
            seen_scopes: BTreeSet::new(),
            stopped: false,
            policy: None,
            last_observation: None,
            limits,
        })
    }

    pub fn snapshot(&self) -> Snapshot {
        self.ledger.snapshot()
    }

    pub fn usage(&self) -> Result<Usage, Error> {
        let parent = self.snapshot();
        let mut worker_reserved = Amount::default();
        let mut charged = parent.spent;
        for row in self.rows.values() {
            let child = row.wave.snapshot();
            worker_reserved = worker_reserved
                .add(child.reserved)
                .ok_or(Error::Budget(budget::Error::Invalid))?;
            charged = charged
                .add(child.spent)
                .ok_or(Error::Budget(budget::Error::Invalid))?;
        }
        Ok(Usage {
            capacity: parent.capacity,
            allocated: parent.reserved,
            worker_reserved,
            charged,
            retired_charges: parent.spent,
            sessions: self.rows.len(),
            workers: self.worker_count(),
            limits: self.limits,
        })
    }

    /// Lowering a limit below live usage stops all children, retaining their
    /// exact reservations. Invalid settings have no side effects.
    pub fn set_limits(&mut self, limits: Limits) -> Result<(), Error> {
        if !limits.valid() {
            return Err(Error::InvalidLimits);
        }
        if self.stopped {
            return Err(Error::Closed);
        }
        self.limits = limits;
        if self.rows.len() > limits.sessions || self.worker_count() > limits.workers {
            self.stop();
        }
        Ok(())
    }

    pub fn stopped(&self) -> bool {
        self.stopped
    }

    pub fn worker_count(&self) -> usize {
        self.rows.values().map(|row| row.wave.worker_count()).sum()
    }

    /// Trusted owner observes a single global policy and heartbeat.
    /// Any incompatible change with live workers stops all children.
    /// A child timeout is isolated; its partition remains held.
    pub fn tick(&mut self, now: u64, stamp: PolicyStamp) -> Result<(), Error> {
        if self.stopped {
            return Err(Error::Closed);
        }
        if self.last_observation.is_some_and(|last| now < last) {
            self.stop();
            return Err(Error::ClockRegression);
        }
        self.last_observation = Some(now);
        if stamp.generation == 0
            || self.policy.is_some_and(|old| {
                stamp.generation < old.generation
                    || (stamp.generation == old.generation && stamp != old)
                    || (self.worker_count() != 0 && stamp != old)
            })
        {
            self.stop();
            return Err(Error::PolicyDrift);
        }
        self.policy = Some(stamp);
        let mut first_error = None;
        for row in self.rows.values_mut() {
            if !row.wave.stopped() {
                if let Err(error) = row.wave.tick(now, stamp) {
                    first_error.get_or_insert(Error::Wave(error));
                }
            }
        }
        first_error.map_or(Ok(()), Err)
    }

    /// One monotonic timeline for successful owner operations across all
    /// children. Refuse stale operation timestamps without touching state;
    /// cleanup can retry with a fresh clock. Foreign/failed operations
    /// must not advance the common watermark.
    fn require_time(&self, now: u64) -> Result<(), Error> {
        if self.last_observation.is_some_and(|last| now < last) {
            return Err(Error::ClockRegression);
        }
        Ok(())
    }

    fn require_policy(&self, stamp: PolicyStamp) -> Result<(), Error> {
        if self.stopped {
            return Err(Error::Closed);
        }
        if self.policy != Some(stamp) {
            return Err(Error::PolicyDrift);
        }
        Ok(())
    }

    /// Partition the full per-session ceiling, not just current usage.
    /// The parent ledger's spent tokens survive retirement of child waves.
    pub fn admit(&mut self, spec: Spec) -> Result<SessionKey, Error> {
        if self.stopped {
            return Err(Error::Closed);
        }
        self.require_time(spec.now)?;
        if self.rows.len() >= self.limits.sessions {
            return Err(Error::Limit);
        }
        let scope = (spec.project, spec.session);
        if self.seen_scopes.contains(&scope) || self.rows.contains_key(&spec.name) {
            return Err(Error::Duplicate);
        }
        let runtime = Session::new(spec.capacity, spec.now, spec.total_ns, spec.worker_ns)
            .map_err(Error::Session)?;
        let wave =
            HarnessWave::new_scoped(runtime, spec.project, spec.session).map_err(Error::Wave)?;
        let mut leases = self
            .ledger
            .reserve_wave(
                &spec.name,
                &[Demand {
                    worker: spec.name.clone(),
                    amount: spec.capacity,
                }],
            )
            .map_err(Error::Budget)?;
        let lease = leases.pop().ok_or(Error::Budget(budget::Error::Invalid))?;
        // Dispatch here marks the partition in the accounting ledger, not
        // an actual agent. Only the child wave can dispatch worker leases.
        if let Err(error) = self.ledger.dispatch(&lease) {
            self.stop();
            self.ledger.void_unstarted(&lease).map_err(Error::Budget)?;
            return Err(Error::Budget(error));
        }
        let identity = Arc::new(());
        self.seen_scopes.insert(scope);
        self.rows.insert(
            spec.name.clone(),
            Row {
                identity: identity.clone(),
                lease,
                wave,
            },
        );
        self.last_observation = Some(spec.now);
        Ok(SessionKey {
            name: spec.name,
            identity,
        })
    }

    fn row(&self, key: &SessionKey) -> Result<&Row, Error> {
        let row = self.rows.get(&key.name).ok_or(Error::Foreign)?;
        if !Arc::ptr_eq(&row.identity, &key.identity) {
            return Err(Error::Foreign);
        }
        Ok(row)
    }

    fn row_mut(&mut self, key: &SessionKey) -> Result<&mut Row, Error> {
        self.row(key)?;
        self.rows.get_mut(&key.name).ok_or(Error::Foreign)
    }

    pub fn session_snapshot(&self, key: &SessionKey) -> Result<Snapshot, Error> {
        Ok(self.row(key)?.wave.snapshot())
    }

    pub fn reserve(
        &mut self,
        key: &SessionKey,
        attempt: &str,
        workers: Vec<Worker<'_>>,
        now: u64,
    ) -> Result<Vec<WorkerKey>, Error> {
        self.reserve_with_transport(key, attempt, workers, BTreeMap::new(), now)
    }

    /// Only the reviewed typed ACP v1 path is supported by this pool.
    /// Do not expose the synthetic raw transport binding or frame ingress.
    pub fn reserve_with_transport(
        &mut self,
        key: &SessionKey,
        attempt: &str,
        workers: Vec<Worker<'_>>,
        planned: BTreeMap<String, Identity>,
        now: u64,
    ) -> Result<Vec<WorkerKey>, Error> {
        self.row(key)?;
        if self.stopped {
            return Err(Error::Closed);
        }
        if workers.len() > self.limits.workers
            || self.worker_count() + workers.len() > self.limits.workers
        {
            return Err(Error::Limit);
        }
        if workers.iter().any(|w| w.plan.protocol() == Protocol::AcpV2) {
            return Err(Error::Unsupported);
        }
        self.require_time(now)?;
        let candidate = workers.first().map(|first| first.current.policy);
        if let Some(stamp) = candidate {
            if stamp.generation == 0
                || workers.iter().any(|w| w.current.policy != stamp)
                || self.policy.is_some_and(|old| old != stamp)
            {
                return Err(Error::PolicyDrift);
            }
        }
        let keys = self
            .row_mut(key)?
            .wave
            .reserve_with_transport(attempt, workers, planned, now)
            .map_err(Error::Wave)?;
        // A failed child admission must not establish the global policy.
        if self.policy.is_none() {
            self.policy = candidate;
        }
        self.last_observation = Some(now);
        Ok(keys)
    }

    pub fn bind_acp_v1(
        &mut self,
        key: &SessionKey,
        worker: &WorkerKey,
        current: &Current<'_>,
        source: Identity,
        adapter: &Adapter,
        now: u64,
    ) -> Result<(), Error> {
        self.row(key)?;
        self.require_policy(current.policy)?;
        self.require_time(now)?;
        self.row_mut(key)?
            .wave
            .bind_acp_v1(worker, current, source, adapter, now)
            .map_err(Error::Wave)?;
        self.last_observation = Some(now);
        Ok(())
    }

    pub fn dispatch_acp_v1(
        &mut self,
        key: &SessionKey,
        worker: &WorkerKey,
        current: &Current<'_>,
        source: Identity,
        adapter: &Adapter,
        now: u64,
    ) -> Result<(), Error> {
        self.row(key)?;
        self.require_policy(current.policy)?;
        self.require_time(now)?;
        self.row_mut(key)?
            .wave
            .dispatch_acp_v1(worker, current, source, adapter, now)
            .map_err(Error::Wave)?;
        self.last_observation = Some(now);
        Ok(())
    }

    pub fn record_acp_v1(
        &mut self,
        key: &SessionKey,
        worker: &WorkerKey,
        current: &Current<'_>,
        now: u64,
        adapter: &mut Adapter,
        ingress: Ingress<'_>,
    ) -> Result<(), Error> {
        self.row(key)?;
        self.require_policy(current.policy)?;
        self.require_time(now)?;
        self.row_mut(key)?
            .wave
            .record_acp_v1(worker, current, now, adapter, ingress)
            .map_err(Error::Wave)?;
        self.last_observation = Some(now);
        Ok(())
    }

    pub fn cancel_acp_v1(
        &mut self,
        key: &SessionKey,
        worker: &WorkerKey,
        source: Identity,
        adapter: &mut Adapter,
    ) -> Result<CancelPlan, Error> {
        self.row_mut(key)?
            .wave
            .cancel_acp_v1(worker, source, adapter)
            .map_err(Error::Wave)
    }

    pub fn cancel_pending_acp_permission(
        &mut self,
        key: &SessionKey,
        worker: &WorkerKey,
        source: Identity,
        adapter: &mut Adapter,
        session_id: &str,
        rpc_id: u64,
    ) -> Result<CancelPlan, Error> {
        self.row_mut(key)?
            .wave
            .cancel_pending_acp_permission(worker, source, adapter, session_id, rpc_id)
            .map_err(Error::Wave)
    }

    pub fn observe_acp_cancellation(
        &mut self,
        key: &SessionKey,
        worker: &WorkerKey,
        adapter: &mut Adapter,
        ingress: Ingress<'_>,
    ) -> Result<CancelObservation, Error> {
        self.row_mut(key)?
            .wave
            .observe_acp_cancellation(worker, adapter, ingress)
            .map_err(Error::Wave)
    }

    pub fn settle_transport(
        &mut self,
        key: &SessionKey,
        worker: &WorkerKey,
        current: &Current<'_>,
        now: u64,
        source: Identity,
        measured: Option<(u64, u64)>,
    ) -> Result<ResultState, Error> {
        self.row(key)?;
        self.require_time(now)?;
        let result = self
            .row_mut(key)?
            .wave
            .settle_transport(worker, current, now, source, measured)
            .map_err(Error::Wave)?;
        self.last_observation = Some(now);
        Ok(result)
    }

    pub fn void_transport_unstarted(
        &mut self,
        key: &SessionKey,
        worker: &WorkerKey,
        source: Identity,
    ) -> Result<(), Error> {
        self.row_mut(key)?
            .wave
            .void_transport_unstarted(worker, source)
            .map_err(Error::Wave)
    }

    pub fn disconnect_transport(
        &mut self,
        key: &SessionKey,
        worker: &WorkerKey,
        source: Identity,
    ) -> Result<(), Error> {
        self.row_mut(key)?
            .wave
            .disconnect_transport(worker, source)
            .map_err(Error::Wave)
    }

    pub fn dispatch(
        &mut self,
        key: &SessionKey,
        worker: &WorkerKey,
        current: &Current<'_>,
        now: u64,
    ) -> Result<(), Error> {
        self.row(key)?;
        self.require_policy(current.policy)?;
        self.require_time(now)?;
        self.row_mut(key)?
            .wave
            .dispatch(worker, current, now)
            .map_err(Error::Wave)?;
        self.last_observation = Some(now);
        Ok(())
    }

    pub fn record(
        &mut self,
        key: &SessionKey,
        worker: &WorkerKey,
        current: &Current<'_>,
        now: u64,
        sequence: u64,
        event: Event,
    ) -> Result<(), Error> {
        self.row(key)?;
        self.require_policy(current.policy)?;
        self.require_time(now)?;
        self.row_mut(key)?
            .wave
            .record(worker, current, now, sequence, event)
            .map_err(Error::Wave)?;
        self.last_observation = Some(now);
        Ok(())
    }

    pub fn settle(
        &mut self,
        key: &SessionKey,
        worker: &WorkerKey,
        current: &Current<'_>,
        now: u64,
        measured: Option<(u64, u64)>,
    ) -> Result<ResultState, Error> {
        self.row(key)?;
        self.require_time(now)?;
        let result = self
            .row_mut(key)?
            .wave
            .settle(worker, current, now, measured)
            .map_err(Error::Wave)?;
        self.last_observation = Some(now);
        Ok(result)
    }

    pub fn stop_session(&mut self, key: &SessionKey) -> Result<(), Error> {
        self.row_mut(key)?.wave.stop();
        Ok(())
    }

    pub fn void_unstarted(&mut self, key: &SessionKey, worker: &WorkerKey) -> Result<(), Error> {
        self.row_mut(key)?
            .wave
            .void_unstarted(worker)
            .map_err(Error::Wave)
    }

    /// Only a completely idle child can release its partition. Terminal
    /// observations are trusted fixtures, not proof of actual OS drain.
    pub fn retire(&mut self, key: &SessionKey) -> Result<(), Error> {
        let row = self.row(key)?;
        if !row.wave.idle() {
            return Err(Error::Busy);
        }
        let spent = row.wave.snapshot().spent;
        // No mutable wave escapes; spent is bounded by its fixed partition.
        let row = self.rows.get(&key.name).ok_or(Error::Foreign)?;
        self.ledger
            .settle_reaped(&row.lease, Some((spent.generated, spent.prompt)))
            .map_err(Error::Budget)?;
        self.rows.remove(&key.name);
        Ok(())
    }

    pub fn stop(&mut self) {
        self.stopped = true;
        self.ledger.close();
        for row in self.rows.values_mut() {
            row.wave.stop();
        }
    }

    /// Conservative shrink: stop all children if their fixed partitions
    /// no longer fit. Never release a partition from a capacity observation.
    pub fn resize_memory(&mut self, ram: u64, vram: u64) -> Result<(), Error> {
        self.ledger
            .resize_memory(ram, vram)
            .map_err(Error::Budget)?;
        let snapshot = self.snapshot();
        if snapshot.reserved.ram > ram || snapshot.reserved.vram > vram {
            self.stop();
        }
        Ok(())
    }
}
