// SPDX-License-Identifier: AGPL-3.0-only
//! Pure preflight and accepted-artifact projection; no scheduler or authority.
//! All observations must come from the existing trusted owner. Hash labels
//! alone do not prove content, process drain, isolation or reviewer identity.

use crate::agent_team::{Role, Task};
use crate::paper_studio;
use crate::team_assignment::{check_plan, Assignment, Member, Work};
use std::collections::{BTreeMap, BTreeSet};

pub type Digest = [u8; 32];

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Pin {
    pub member: u16,
    pub definition: Digest,
    pub model: Digest,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Artifact {
    pub schema: Digest,
    pub content: Digest,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Port {
    pub slot: Digest,
    pub schema: Digest,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Input {
    pub port: Port,
    // None identifies an immutable artifact from the approved input inventory.
    pub producer: Option<u16>,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Contract {
    pub task: u16,
    pub role: Role,
    pub work: Work,
    pub primary: Pin,
    pub reviewer: Option<Pin>,
    pub acceptance: Digest,
    // Reviewed logical exclusive namespace, not a filesystem path or grant.
    pub write_namespace: Option<Digest>,
    pub inputs: Vec<Input>,
    pub outputs: Vec<Port>,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Receipt {
    pub revision: Digest,
    pub task: u16,
    pub attempt: Digest,
    pub primary: Pin,
    pub reviewer: Option<Pin>,
    pub acceptance: Digest,
    pub inputs: BTreeMap<Digest, Artifact>,
    pub outputs: BTreeMap<Digest, Artifact>,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error {
    Plan,
    Contract,
    Pin,
    Artifact,
    Receipt,
}

#[derive(Debug)]
pub struct Checked {
    revision: Digest,
    waves: Vec<Vec<u16>>,
    dependencies: BTreeMap<u16, Vec<u16>>,
    replicas: BTreeMap<u16, u16>,
    local_tasks: BTreeSet<u16>,
    contracts: BTreeMap<u16, Contract>,
    external: BTreeMap<Digest, Artifact>,
}

fn nonzero(value: Digest) -> bool {
    value != [0; 32]
}

/// Stable replay label for a trusted plan revision and one task. This is
/// a correlation key, not a canonical plan hash or admission capability.
pub fn coordination_label(revision: Digest, task: u16) -> Option<String> {
    use std::fmt::Write;
    if !nonzero(revision) || task == 0 {
        return None;
    }
    let mut label = String::from("coord-v1-");
    for byte in revision {
        write!(&mut label, "{byte:02x}").ok()?;
    }
    write!(&mut label, "-{task}").ok()?;
    Some(label)
}

fn valid_artifact(artifact: &Artifact) -> bool {
    nonzero(artifact.schema) && nonzero(artifact.content)
}

fn pin_matches(pin: Pin, member: &Member) -> bool {
    pin.member == member.id && pin.definition == member.definition && pin.model == member.model
}

pub struct Proposal<'a> {
    pub revision: Digest,
    pub tasks: &'a [Task],
    pub members: &'a [Member],
    pub assignments: &'a [Assignment],
    pub contracts: &'a [Contract],
    pub external: &'a BTreeMap<Digest, Artifact>,
    pub max_items: u16,
    pub targets: &'a BTreeSet<Digest>,
}

/// Contract slots are logical identities, not filesystem paths. Exclusive
/// filesystem ownership and proof of actual artifact hashes remain separate.
pub fn validate(p: Proposal<'_>) -> Result<Checked, Error> {
    let waves = check_plan(p.tasks, p.members, p.assignments, p.max_items, p.targets)
        .map_err(|_| Error::Plan)?;
    if !nonzero(p.revision)
        || p.contracts.len() != p.tasks.len()
        || p.external.len() > 1024
        || p.external
            .iter()
            .any(|(slot, artifact)| !nonzero(*slot) || !valid_artifact(artifact))
    {
        return Err(Error::Contract);
    }
    let tasks: BTreeMap<_, _> = p.tasks.iter().map(|t| (t.id, t)).collect();
    let members: BTreeMap<_, _> = p.members.iter().map(|m| (m.id, m)).collect();
    let routing: BTreeMap<_, _> = p.assignments.iter().map(|a| (a.task, a)).collect();
    let mut contracts = BTreeMap::new();
    let mut slots = BTreeMap::new();

    for c in p.contracts {
        let t = tasks.get(&c.task).ok_or(Error::Contract)?;
        let a = routing.get(&c.task).ok_or(Error::Contract)?;
        if contracts.contains_key(&c.task)
            || c.role != t.role
            || c.work != a.work
            || !nonzero(c.acceptance)
            || c.write_namespace == Some([0; 32])
            || c.inputs.len() > 64
            || c.outputs.is_empty()
            || c.outputs.len() > 64
        {
            return Err(Error::Contract);
        }
        let primary = members.get(&a.primary).ok_or(Error::Pin)?;
        if !pin_matches(c.primary, primary) {
            return Err(Error::Pin);
        }
        match (a.reviewer, c.reviewer) {
            (None, None) => {}
            (Some(id), Some(pin)) => {
                let reviewer = members.get(&id).ok_or(Error::Pin)?;
                if !pin_matches(pin, reviewer) || pin.definition == c.primary.definition {
                    return Err(Error::Pin);
                }
            }
            _ => return Err(Error::Pin),
        }
        contracts.insert(c.task, c.clone());
        for port in &c.outputs {
            if !nonzero(port.slot)
                || !nonzero(port.schema)
                || p.external.contains_key(&port.slot)
                || slots.insert(port.slot, (c.task, port.schema)).is_some()
            {
                return Err(Error::Artifact);
            }
        }
    }

    for c in contracts.values() {
        let t = tasks.get(&c.task).ok_or(Error::Contract)?;
        let mut seen = BTreeSet::new();
        for input in &c.inputs {
            let port = input.port;
            if !nonzero(port.slot) || !nonzero(port.schema) || !seen.insert(port.slot) {
                return Err(Error::Artifact);
            }
            match input.producer {
                None => {
                    let external = p.external.get(&port.slot).ok_or(Error::Artifact)?;
                    if external.schema != port.schema {
                        return Err(Error::Artifact);
                    }
                }
                Some(id) => {
                    if !t.dependencies.contains(&id)
                        || slots.get(&port.slot) != Some(&(id, port.schema))
                    {
                        return Err(Error::Artifact);
                    }
                }
            }
        }
    }
    Ok(Checked {
        revision: p.revision,
        waves,
        dependencies: p
            .tasks
            .iter()
            .map(|t| (t.id, t.dependencies.clone()))
            .collect(),
        replicas: p.tasks.iter().map(|t| (t.id, t.replicas)).collect(),
        local_tasks: p
            .tasks
            .iter()
            .filter(|t| {
                t.model == crate::auto_preset::ModelRoute::Local
                    && !matches!(t.compute, crate::agent_team::Compute::Ssh(_))
            })
            .map(|t| t.id)
            .collect(),
        contracts,
        external: p.external.clone(),
    })
}

impl Checked {
    /// Project dependency readiness from trusted accepted receipts and exact
    /// owner attempt records only. This is not
    /// dispatch: runtime still checks attempts, drains, grants and budgets.
    /// Unknown or inconsistent evidence refuses the whole projection.
    pub fn dependency_ready(
        &self,
        receipts: &[Receipt],
        accepted_attempts: &BTreeMap<u16, Digest>,
    ) -> Result<Vec<u16>, Error> {
        if receipts.len() > self.contracts.len() || accepted_attempts.len() != receipts.len() {
            return Err(Error::Receipt);
        }
        let mut by_task = BTreeMap::new();
        let mut attempts = BTreeSet::new();
        for r in receipts {
            if r.revision != self.revision
                || !self.contracts.contains_key(&r.task)
                || self.replicas.get(&r.task) != Some(&1)
                || !nonzero(r.attempt)
                || accepted_attempts.get(&r.task) != Some(&r.attempt)
                || !attempts.insert(r.attempt)
                || by_task.insert(r.task, r).is_some()
                || r.inputs.len() > 64
                || r.outputs.len() > 64
            {
                return Err(Error::Receipt);
            }
        }
        let mut accepted = BTreeSet::new();
        let mut artifacts = self.external.clone();
        let mut ready = Vec::new();
        for wave in &self.waves {
            for id in wave {
                let c = self.contracts.get(id).ok_or(Error::Contract)?;
                let deps = self.dependencies.get(id).ok_or(Error::Contract)?;
                let dependencies_ready = deps.iter().all(|d| accepted.contains(d));
                let Some(r) = by_task.get(id) else {
                    if dependencies_ready {
                        ready.push(*id);
                    }
                    continue;
                };
                if !dependencies_ready
                    || r.primary != c.primary
                    || r.reviewer != c.reviewer
                    || r.acceptance != c.acceptance
                    || r.inputs.len() != c.inputs.len()
                    || r.outputs.len() != c.outputs.len()
                {
                    return Err(Error::Receipt);
                }
                for input in &c.inputs {
                    let slot = input.port.slot;
                    if r.inputs.get(&slot) != artifacts.get(&slot) || !r.inputs.contains_key(&slot)
                    {
                        return Err(Error::Receipt);
                    }
                }
                for port in &c.outputs {
                    let artifact = r.outputs.get(&port.slot).ok_or(Error::Receipt)?;
                    if !valid_artifact(artifact) || artifact.schema != port.schema {
                        return Err(Error::Receipt);
                    }
                    artifacts.insert(port.slot, *artifact);
                }
                accepted.insert(*id);
            }
        }
        Ok(ready)
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum OwnerPhase {
    Pending,
    Held,
    Running(Digest),
    Draining(Digest),
    Unknown(Digest),
    // Terminal phases are trusted owner observations only after drain.
    FailedDrained(Digest),
    CancelledDrained(Digest),
    Accepted(Digest),
}

impl OwnerPhase {
    fn attempt(self) -> Option<Digest> {
        match self {
            Self::Pending | Self::Held => None,
            Self::Running(id)
            | Self::Draining(id)
            | Self::Unknown(id)
            | Self::FailedDrained(id)
            | Self::CancelledDrained(id)
            | Self::Accepted(id) => Some(id),
        }
    }

    fn owns_namespace(self) -> bool {
        matches!(
            self,
            Self::Running(_) | Self::Draining(_) | Self::Unknown(_)
        )
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct OwnerRow {
    pub task: u16,
    pub phase: OwnerPhase,
    pub namespace: Option<Digest>,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum TaskView {
    Candidate,
    Prepared,
    AwaitingReceipt,
    WaitingDependency,
    WaitingNamespace,
    NeedsReplicaEvidence,
    Stopped,
    Held,
    Running,
    Draining,
    NeedsReconcile,
    Failed,
    Cancelled,
    Accepted,
}

impl Checked {
    /// Project owner state without creating a second scheduler or granting
    /// effects. Namespace IDs must already be resolved by the trusted owner.
    /// Equality only: physical aliases, nested roots and path races still
    /// require OS isolation and real leases. Candidates are not reservations.
    pub fn owner_view(
        &self,
        revision: Digest,
        stopped: bool,
        rows: &[OwnerRow],
        receipts: &[Receipt],
    ) -> Result<BTreeMap<u16, TaskView>, Error> {
        if revision != self.revision || rows.len() != self.contracts.len() {
            return Err(Error::Receipt);
        }
        let mut state = BTreeMap::new();
        let mut attempts = BTreeSet::new();
        let mut accepted = BTreeMap::new();
        let mut occupied = BTreeSet::new();
        for row in rows {
            let contract = self.contracts.get(&row.task).ok_or(Error::Contract)?;
            if row.namespace != contract.write_namespace
                || state.insert(row.task, row.phase).is_some()
            {
                return Err(Error::Contract);
            }
            if let Some(attempt) = row.phase.attempt() {
                if !nonzero(attempt) || !attempts.insert(attempt) {
                    return Err(Error::Receipt);
                }
            }
            if let OwnerPhase::Accepted(attempt) = row.phase {
                accepted.insert(row.task, attempt);
            }
            if row.phase.owns_namespace() {
                if let Some(namespace) = row.namespace {
                    if !occupied.insert(namespace) {
                        return Err(Error::Contract);
                    }
                }
            }
        }
        let ready: BTreeSet<_> = self
            .dependency_ready(receipts, &accepted)?
            .into_iter()
            .collect();
        let mut result = BTreeMap::new();
        for (task, phase) in state {
            let contract = self.contracts.get(&task).ok_or(Error::Contract)?;
            if phase.owns_namespace() && !ready.contains(&task) {
                return Err(Error::Receipt);
            }
            let view = match phase {
                OwnerPhase::Pending if stopped => TaskView::Stopped,
                OwnerPhase::Pending if !ready.contains(&task) => TaskView::WaitingDependency,
                OwnerPhase::Pending if self.replicas.get(&task) != Some(&1) => {
                    TaskView::NeedsReplicaEvidence
                }
                OwnerPhase::Pending => {
                    if let Some(namespace) = contract.write_namespace {
                        if !occupied.insert(namespace) {
                            result.insert(task, TaskView::WaitingNamespace);
                            continue;
                        }
                    }
                    TaskView::Candidate
                }
                OwnerPhase::Held => TaskView::Held,
                OwnerPhase::Running(_) => TaskView::Running,
                OwnerPhase::Draining(_) => TaskView::Draining,
                OwnerPhase::Unknown(_) => TaskView::NeedsReconcile,
                OwnerPhase::FailedDrained(_) => TaskView::Failed,
                OwnerPhase::CancelledDrained(_) => TaskView::Cancelled,
                OwnerPhase::Accepted(_) => TaskView::Accepted,
            };
            result.insert(task, view);
        }
        Ok(result)
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum AdmissionError {
    Preflight,
    Runtime(crate::harness_wave::Error),
}

pub struct LocalBinding<'a> {
    pub task: u16,
    pub pin: Pin,
    pub worker: crate::harness_wave::Worker<'a>,
}

pub struct FirstWave<'a> {
    pub revision: Digest,
    pub project: Digest,
    pub session: Digest,
    pub policy: crate::harness_wave::PolicyStamp,
    pub rows: &'a [OwnerRow],
    pub reviewed_harnesses: &'a BTreeMap<u16, Digest>,
    pub attempt: &'a str,
    pub now: u64,
}

impl Checked {
    /// One-shot local synthetic admission through the existing wave owner.
    /// No dispatch, publication, SSH or cloud. Trusted owner supplies scope,
    /// model and harness observations; this is not model authentication.
    /// A fresh owner is required: subsequent waves need durable binding.
    pub fn reserve_first_local_wave(
        &self,
        wave: &mut crate::harness_wave::HarnessWave,
        request: FirstWave<'_>,
        bindings: Vec<LocalBinding<'_>>,
    ) -> Result<Vec<crate::harness_wave::WorkerKey>, AdmissionError> {
        let invalid = AdmissionError::Preflight;
        if request.revision != self.revision
            || !wave.fresh_scoped(request.project, request.session)
            || request.policy.generation == 0
            || !request.policy.local_only
            || bindings.is_empty()
            || bindings.len() > crate::budget::MAX_WAVE
            || request.reviewed_harnesses.len() != bindings.len()
            || request.rows.iter().any(|r| r.phase != OwnerPhase::Pending)
        {
            return Err(invalid);
        }
        let views = self
            .owner_view(request.revision, false, request.rows, &[])
            .map_err(|_| invalid)?;
        let mut seen = BTreeSet::new();
        let mut workers = Vec::with_capacity(bindings.len());
        for b in bindings {
            if !seen.insert(b.task)
                || views.get(&b.task) != Some(&TaskView::Candidate)
                || !self.local_binding_valid(&b, request.policy, request.reviewed_harnesses)
            {
                return Err(invalid);
            }
            workers.push(b.worker);
        }
        wave.reserve(request.attempt, workers, request.now)
            .map_err(AdmissionError::Runtime)
    }

    pub fn revision(&self) -> Digest {
        self.revision
    }

    pub(crate) fn contract(&self, task: u16) -> Option<&Contract> {
        self.contracts.get(&task)
    }

    /// Restricted root-task preflight for the existing durable ACP owner.
    /// Trusted labels and manifests only; not authentication or a grant.
    pub fn local_acp_root_label(
        &self,
        binding: &LocalBinding<'_>,
        reviewed_pin: Digest,
    ) -> Result<String, Error> {
        self.local_acp_ready_label(binding, reviewed_pin, &[], &BTreeMap::new())
    }

    /// Pure dependency and capability preflight; supplied receipts must
    /// originate from a trusted owner, not model text or persisted drain.
    pub fn local_acp_ready_label(
        &self,
        binding: &LocalBinding<'_>,
        reviewed_pin: Digest,
        receipts: &[Receipt],
        attempts: &BTreeMap<u16, Digest>,
    ) -> Result<String, Error> {
        use crate::harness::{Capability, Kind, Protocol, Route};
        let task = binding.task;
        let c = self.contracts.get(&task).ok_or(Error::Contract)?;
        let worker = &binding.worker;
        let manifest = worker.current.manifest;
        let safe = |cap: &Capability| {
            matches!(
                cap,
                Capability::Chat | Capability::Stream | Capability::Cancel | Capability::Propose
            )
        };
        if !self.local_tasks.contains(&task)
            || self.replicas.get(&task) != Some(&1)
            || !self.dependency_ready(receipts, attempts)?.contains(&task)
            || c.reviewer.is_some()
            || matches!(c.work, Work::Operate | Work::Compute | Work::Publish)
            || binding.pin != c.primary
            || !nonzero(reviewed_pin)
            || reviewed_pin != manifest.pin
            || manifest.kind != Kind::OpenCode
            || manifest.protocol != Protocol::AcpV1
            || manifest.route != Route::Local
            || worker.current.policy.generation == 0
            || !worker.current.policy.local_only
            || worker.demand.worker != format!("task-{task}")
            || !manifest.supported.iter().all(safe)
            || !worker.current.allowed.iter().all(safe)
            || !worker.plan.requests(Capability::Chat)
        {
            return Err(Error::Pin);
        }
        worker
            .plan
            .recheck(manifest, worker.current.allowed, true)
            .map_err(|_| Error::Pin)?;
        coordination_label(self.revision, task).ok_or(Error::Contract)
    }

    fn local_binding_valid(
        &self,
        b: &LocalBinding<'_>,
        policy: crate::harness_wave::PolicyStamp,
        reviewed: &BTreeMap<u16, Digest>,
    ) -> bool {
        use crate::harness::{Capability, Kind, Protocol, Route};
        let Some(c) = self.contracts.get(&b.task) else {
            return false;
        };
        let manifest = b.worker.current.manifest;
        self.local_tasks.contains(&b.task)
            && b.pin == c.primary
            && b.worker.current.policy == policy
            && reviewed.get(&b.task) == Some(&manifest.pin)
            && nonzero(manifest.pin)
            && manifest.kind == Kind::NativeJanQwen
            && manifest.protocol == Protocol::NativeV1
            && manifest.route == Route::Local
            && b.worker.demand.worker == format!("task-{}", b.task)
            && b.worker.plan.requests(Capability::Chat)
            && !b.worker.plan.requests(Capability::HostShell)
            && !b.worker.plan.requests(Capability::IsolatedWork)
            && !b.worker.plan.requests(Capability::ObserveTerminal)
    }
}

/// Bounded in-memory pilot. The same HarnessWave owns all resource effects.
/// No live processes, persistent state, actual artifact verification or grants.
pub struct LocalSequence {
    checked: Checked,
    wave: crate::harness_wave::HarnessWave,
    policy: crate::harness_wave::PolicyStamp,
    reviewed: BTreeMap<u16, Digest>,
    rows: BTreeMap<u16, OwnerRow>,
    receipts: Vec<Receipt>,
    attempts: BTreeSet<Digest>,
    active: Option<ActiveLocal>,
}

struct ActiveLocal {
    task: u16,
    attempt: Digest,
    key: Option<crate::harness_wave::WorkerKey>,
    dispatched: bool,
}

impl LocalSequence {
    pub fn new(
        checked: Checked,
        wave: crate::harness_wave::HarnessWave,
        project: Digest,
        session: Digest,
        policy: crate::harness_wave::PolicyStamp,
        reviewed: BTreeMap<u16, Digest>,
    ) -> Result<Self, AdmissionError> {
        if !wave.fresh_scoped(project, session)
            || policy.generation == 0
            || !policy.local_only
            || reviewed.len() != checked.contracts.len()
            || checked.contracts.values().any(|c| {
                !checked.local_tasks.contains(&c.task)
                    || checked.replicas.get(&c.task) != Some(&1)
                    || c.reviewer.is_some()
                    || !reviewed.get(&c.task).is_some_and(|d| nonzero(*d))
                    || matches!(c.work, Work::Operate | Work::Compute | Work::Publish)
            })
        {
            return Err(AdmissionError::Preflight);
        }
        let rows = checked
            .contracts
            .values()
            .map(|c| {
                (
                    c.task,
                    OwnerRow {
                        task: c.task,
                        phase: OwnerPhase::Pending,
                        namespace: c.write_namespace,
                    },
                )
            })
            .collect();
        Ok(Self {
            checked,
            wave,
            policy,
            reviewed,
            rows,
            receipts: Vec::new(),
            attempts: BTreeSet::new(),
            active: None,
        })
    }

    pub fn snapshot(&self) -> crate::budget::Snapshot {
        self.wave.snapshot()
    }

    pub fn stopped(&self) -> bool {
        self.wave.stopped()
    }

    /// Trusted owner heartbeat while workers are quiet or receipt review
    /// is pending. Stop retains outstanding reservations until cleanup.
    pub fn tick(
        &mut self,
        now: u64,
        policy: crate::harness_wave::PolicyStamp,
    ) -> Result<(), AdmissionError> {
        if policy != self.policy {
            self.stop();
            return Err(AdmissionError::Preflight);
        }
        if let Err(error) = self.wave.tick(now, policy) {
            self.stop();
            return Err(AdmissionError::Runtime(error));
        }
        Ok(())
    }

    /// Preview from this owner's accepted receipts. On every open or refresh,
    /// the trusted owner supplies its monotonic clock, current policy, current
    /// manuscript, and independently displayable review. The heartbeat enforces
    /// the sequence's pinned Local Only policy and deadlines. These observations
    /// must not come from the UI or the proposed edit.
    pub fn preview_paper_edit(
        &mut self,
        reviewed: &paper_studio::EvidenceEdit,
        displayable: Option<&paper_studio::EvidenceEdit>,
        current: &paper_studio::Manuscript,
        policy: crate::harness_wave::PolicyStamp,
        now: u64,
    ) -> Result<paper_studio::Manuscript, paper_studio::Error> {
        self.tick(now, policy)
            .map_err(|_| paper_studio::Error::Held)?;
        if !self.wave.matches_scope(current.project, reviewed.session)
            || policy.generation != reviewed.policy_generation
        {
            return Err(paper_studio::Error::Held);
        }
        let rows: Vec<_> = self.rows.values().copied().collect();
        paper_studio::preview_evidence(
            reviewed,
            displayable,
            current,
            &self.checked,
            &rows,
            &self.receipts,
        )
    }

    pub fn view(&self) -> Result<BTreeMap<u16, TaskView>, Error> {
        let rows: Vec<_> = self.rows.values().copied().collect();
        let mut view = self.checked.owner_view(
            self.checked.revision,
            self.wave.stopped(),
            &rows,
            &self.receipts,
        )?;
        // Only one owned attempt is supported in this pilot. The dependency
        // view alone must not advertise another immediately admissible task.
        if let Some(a) = &self.active {
            for state in view.values_mut() {
                if *state == TaskView::Candidate {
                    *state = TaskView::Held;
                }
            }
            if !self.wave.stopped() {
                if a.key.is_none() {
                    view.insert(a.task, TaskView::AwaitingReceipt);
                } else if !a.dispatched {
                    view.insert(a.task, TaskView::Prepared);
                }
            }
        }
        Ok(view)
    }

    pub fn reserve(
        &mut self,
        attempt: Digest,
        binding: LocalBinding<'_>,
        now: u64,
    ) -> Result<(), AdmissionError> {
        let invalid = AdmissionError::Preflight;
        if self.active.is_some()
            || !self.wave.idle()
            || self.wave.stopped()
            || !nonzero(attempt)
            || self.attempts.contains(&attempt)
            || self.view().map_err(|_| invalid)?.get(&binding.task) != Some(&TaskView::Candidate)
            || !self
                .checked
                .local_binding_valid(&binding, self.policy, &self.reviewed)
        {
            return Err(invalid);
        }
        let task = binding.task;
        let label = coordination_label(self.checked.revision, task).ok_or(invalid)?;
        let mut keys = self
            .wave
            .reserve(&label, vec![binding.worker], now)
            .map_err(AdmissionError::Runtime)?;
        let key = keys.pop().expect("one worker reserved");
        self.attempts.insert(attempt);
        self.rows.get_mut(&task).expect("checked task").phase = OwnerPhase::Running(attempt);
        self.active = Some(ActiveLocal {
            task,
            attempt,
            key: Some(key),
            dispatched: false,
        });
        Ok(())
    }

    pub fn dispatch(
        &mut self,
        attempt: Digest,
        current: &crate::harness_wave::Current<'_>,
        now: u64,
    ) -> Result<(), AdmissionError> {
        let invalid = AdmissionError::Preflight;
        let a = self.active.as_mut().ok_or(invalid)?;
        if a.attempt != attempt || a.dispatched {
            return Err(invalid);
        }
        if current.policy != self.policy {
            self.wave.stop();
            return Err(invalid);
        }
        let key = a.key.as_ref().ok_or(invalid)?;
        self.wave
            .dispatch(key, current, now)
            .map_err(AdmissionError::Runtime)?;
        a.dispatched = true;
        Ok(())
    }

    pub fn record(
        &mut self,
        attempt: Digest,
        current: &crate::harness_wave::Current<'_>,
        now: u64,
        sequence: u64,
        event: crate::harness::Event,
    ) -> Result<(), AdmissionError> {
        let invalid = AdmissionError::Preflight;
        let a = self.active.as_ref().ok_or(invalid)?;
        if a.attempt != attempt || !a.dispatched {
            return Err(invalid);
        }
        let key = a.key.as_ref().ok_or(invalid)?;
        let result = self.wave.record(key, current, now, sequence, event);
        if self.wave.stopped()
            || (result.is_ok()
                && matches!(
                    event,
                    crate::harness::Event::ReportedDone
                        | crate::harness::Event::ReportedFailure
                        | crate::harness::Event::ApprovalNeeded
                ))
        {
            self.rows.get_mut(&a.task).expect("checked task").phase =
                OwnerPhase::Draining(a.attempt);
        }
        result.map_err(AdmissionError::Runtime)
    }

    /// Trusted synthetic process-drain observation. A measured report only
    /// opens the separate receipt review step, not the downstream task.
    pub fn settle(
        &mut self,
        attempt: Digest,
        current: &crate::harness_wave::Current<'_>,
        now: u64,
        measured: Option<(u64, u64)>,
    ) -> Result<crate::harness_wave::ResultState, AdmissionError> {
        use crate::harness_wave::ResultState;
        let invalid = AdmissionError::Preflight;
        let a = self.active.as_mut().ok_or(invalid)?;
        if a.attempt != attempt || !a.dispatched {
            return Err(invalid);
        }
        let key = a.key.as_ref().ok_or(invalid)?;
        let outcome = self
            .wave
            .settle(key, current, now, measured)
            .map_err(AdmissionError::Runtime)?;
        a.key = None;
        let row = self.rows.get_mut(&a.task).expect("checked task");
        if outcome == ResultState::MeasuredReport {
            row.phase = OwnerPhase::Draining(a.attempt);
        } else {
            row.phase = OwnerPhase::FailedDrained(a.attempt);
            self.active = None;
        }
        Ok(outcome)
    }

    /// Receipt must be supplied by the trusted owner after independent
    /// artifact verification. This fixture checks bindings, not actual bytes.
    pub fn accept(
        &mut self,
        receipt: Receipt,
        policy: crate::harness_wave::PolicyStamp,
        now: u64,
    ) -> Result<(), AdmissionError> {
        let invalid = AdmissionError::Preflight;
        let a = self.active.as_ref().ok_or(invalid)?;
        if a.key.is_some()
            || !self.wave.idle()
            || self.wave.stopped()
            || receipt.task != a.task
            || receipt.attempt != a.attempt
        {
            return Err(invalid);
        }
        let task = a.task;
        let attempt = a.attempt;
        self.tick(now, policy)?;
        if receipt.inputs.len() > 64 || receipt.outputs.len() > 64 {
            return Err(invalid);
        }
        let mut rows = self.rows.clone();
        rows.get_mut(&task).expect("checked task").phase = OwnerPhase::Accepted(attempt);
        let snapshot: Vec<_> = rows.values().copied().collect();
        let mut receipts = self.receipts.clone();
        receipts.push(receipt);
        self.checked
            .owner_view(self.checked.revision, false, &snapshot, &receipts)
            .map_err(|_| invalid)?;
        self.rows = rows;
        self.receipts = receipts;
        self.active = None;
        Ok(())
    }

    pub fn stop(&mut self) {
        self.wave.stop();
        if let Some(a) = &self.active {
            if a.key.is_none() {
                self.rows.get_mut(&a.task).expect("checked task").phase =
                    OwnerPhase::CancelledDrained(a.attempt);
                self.active = None;
            } else if a.dispatched {
                self.rows.get_mut(&a.task).expect("checked task").phase =
                    OwnerPhase::Draining(a.attempt);
            }
        }
    }

    /// Only after trusted never-started evidence, not merely a stop request.
    pub fn void_unstarted(&mut self, attempt: Digest) -> Result<(), AdmissionError> {
        let invalid = AdmissionError::Preflight;
        let a = self.active.as_ref().ok_or(invalid)?;
        if a.attempt != attempt || a.dispatched {
            return Err(invalid);
        }
        let key = a.key.as_ref().ok_or(invalid)?;
        self.wave
            .void_unstarted(key)
            .map_err(AdmissionError::Runtime)?;
        self.rows.get_mut(&a.task).expect("checked task").phase =
            OwnerPhase::CancelledDrained(a.attempt);
        self.active = None;
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::agent_team::Compute;
    use crate::auto_preset::ModelRoute;
    use crate::team_assignment::Placement;

    fn d(n: u8) -> Digest {
        [n; 32]
    }

    struct Fixture {
        tasks: Vec<Task>,
        members: Vec<Member>,
        assignments: Vec<Assignment>,
        contracts: Vec<Contract>,
        external: BTreeMap<Digest, Artifact>,
        targets: BTreeSet<Digest>,
    }

    impl Fixture {
        fn new() -> Self {
            let tasks = (1..=2)
                .map(|id| Task {
                    id,
                    role: Role::SoftwareEngineer,
                    model: ModelRoute::Local,
                    compute: Compute::Local,
                    replicas: 1,
                    dependencies: if id == 1 { vec![] } else { vec![1] },
                })
                .collect();
            let member = Member {
                id: 1,
                definition: d(1),
                model: d(2),
                route: ModelRoute::Local,
                placement: Placement::Local(d(3)),
                allowed: BTreeSet::from([Work::Code]),
                replicas: 1,
            };
            let primary = Pin {
                member: 1,
                definition: d(1),
                model: d(2),
            };
            let assignments = (1..=2)
                .map(|task| Assignment {
                    task,
                    work: Work::Code,
                    primary: 1,
                    reviewer: None,
                })
                .collect();
            let contracts = (1..=2)
                .map(|task| Contract {
                    task,
                    role: Role::SoftwareEngineer,
                    work: Work::Code,
                    primary,
                    reviewer: None,
                    acceptance: d(9),
                    write_namespace: Some(d(8)),
                    inputs: vec![Input {
                        port: Port {
                            slot: d(10 + task as u8 - 1),
                            schema: d(4),
                        },
                        producer: if task == 1 { None } else { Some(1) },
                    }],
                    outputs: vec![Port {
                        slot: d(10 + task as u8),
                        schema: d(4),
                    }],
                })
                .collect();
            Self {
                tasks,
                members: vec![member],
                assignments,
                contracts,
                external: BTreeMap::from([(
                    d(10),
                    Artifact {
                        schema: d(4),
                        content: d(20),
                    },
                )]),
                targets: BTreeSet::from([d(3)]),
            }
        }

        fn check(&self) -> Result<Checked, Error> {
            self.check_limit(2)
        }

        fn check_limit(&self, max_items: u16) -> Result<Checked, Error> {
            validate(Proposal {
                revision: d(30),
                tasks: &self.tasks,
                members: &self.members,
                assignments: &self.assignments,
                contracts: &self.contracts,
                external: &self.external,
                max_items,
                targets: &self.targets,
            })
        }

        fn receipt(&self, task: u16) -> Receipt {
            let c = &self.contracts[usize::from(task - 1)];
            Receipt {
                revision: d(30),
                task,
                attempt: d(40 + task as u8),
                primary: c.primary,
                reviewer: c.reviewer,
                acceptance: c.acceptance,
                inputs: BTreeMap::from([(
                    c.inputs[0].port.slot,
                    Artifact {
                        schema: d(4),
                        content: d(20 + task as u8 - 1),
                    },
                )]),
                outputs: BTreeMap::from([(
                    c.outputs[0].slot,
                    Artifact {
                        schema: d(4),
                        content: d(20 + task as u8),
                    },
                )]),
            }
        }
    }

    fn project(checked: &Checked, receipts: &[Receipt]) -> Result<Vec<u16>, Error> {
        // Independent synthetic owner records, not derived from receipt attempts.
        let expected = receipts
            .iter()
            .map(|r| (r.task, d(40 + r.task as u8)))
            .collect();
        checked.dependency_ready(receipts, &expected)
    }

    mod paper_handoff;

    #[test]
    fn exact_accepted_artifact_unlocks_only_dependent_task() {
        let f = Fixture::new();
        let checked = f.check().unwrap();
        assert_eq!(project(&checked, &[]), Ok(vec![1]));
        assert_eq!(project(&checked, &[f.receipt(1)]), Ok(vec![2]));
        assert_eq!(project(&checked, &[f.receipt(2), f.receipt(1)]), Ok(vec![]));
        assert_eq!(project(&checked, &[f.receipt(2)]), Err(Error::Receipt));
    }

    #[test]
    fn duplicate_output_and_external_overwrite_refused() {
        let mut f = Fixture::new();
        f.contracts[1].outputs[0].slot = d(11);
        assert_eq!(f.check().unwrap_err(), Error::Artifact);
        f.contracts[1].outputs[0].slot = d(10);
        assert_eq!(f.check().unwrap_err(), Error::Artifact);
    }

    #[test]
    fn missing_producer_wrong_schema_and_model_drift_refused() {
        let mut f = Fixture::new();
        f.contracts[1].inputs[0].producer = None;
        assert_eq!(f.check().unwrap_err(), Error::Artifact);
        f.contracts[1].inputs[0].producer = Some(1);
        f.contracts[1].inputs[0].port.schema = d(5);
        assert_eq!(f.check().unwrap_err(), Error::Artifact);
        f.contracts[1].inputs[0].port.schema = d(4);
        f.contracts[1].primary.model = d(8);
        assert_eq!(f.check().unwrap_err(), Error::Pin);
    }

    #[test]
    fn stale_wrong_input_and_duplicate_attempt_receipts_refused() {
        let f = Fixture::new();
        let checked = f.check().unwrap();
        let mut r = f.receipt(1);
        r.revision = d(31);
        assert_eq!(project(&checked, &[r]), Err(Error::Receipt));
        let mut r = f.receipt(2);
        r.inputs.get_mut(&d(11)).unwrap().content = d(90);
        assert_eq!(project(&checked, &[f.receipt(1), r]), Err(Error::Receipt));
        let mut r = f.receipt(2);
        r.attempt = d(99);
        assert_eq!(project(&checked, &[f.receipt(1), r]), Err(Error::Receipt));
        let mut r = f.receipt(2);
        r.attempt = f.receipt(1).attempt;
        assert_eq!(project(&checked, &[f.receipt(1), r]), Err(Error::Receipt));
    }

    #[test]
    fn receipt_schema_acceptance_and_pin_drift_are_refused() {
        let f = Fixture::new();
        let checked = f.check().unwrap();
        let mut r = f.receipt(1);
        r.outputs.get_mut(&d(11)).unwrap().schema = d(5);
        assert_eq!(project(&checked, &[r]), Err(Error::Receipt));
        let mut r = f.receipt(1);
        r.acceptance = d(7);
        assert_eq!(project(&checked, &[r]), Err(Error::Receipt));
        let mut r = f.receipt(1);
        r.primary.definition = d(7);
        assert_eq!(project(&checked, &[r]), Err(Error::Receipt));
    }

    #[test]
    fn role_work_and_duplicate_contract_drift_are_refused() {
        let mut f = Fixture::new();
        f.contracts[1].role = Role::Tester;
        assert_eq!(f.check().unwrap_err(), Error::Contract);
        f.contracts[1].role = Role::SoftwareEngineer;
        f.contracts[1].work = Work::Test;
        assert_eq!(f.check().unwrap_err(), Error::Contract);
        f.contracts[1] = f.contracts[0].clone();
        assert_eq!(f.check().unwrap_err(), Error::Contract);
    }

    fn owner_rows(a: OwnerPhase, b: OwnerPhase) -> [OwnerRow; 2] {
        [
            OwnerRow {
                task: 1,
                phase: a,
                namespace: Some(d(8)),
            },
            OwnerRow {
                task: 2,
                phase: b,
                namespace: Some(d(8)),
            },
        ]
    }

    #[test]
    fn owner_view_does_not_resubmit_running_or_unknown_work() {
        let f = Fixture::new();
        let checked = f.check().unwrap();
        for (phase, expected) in [
            (OwnerPhase::Running(d(41)), TaskView::Running),
            (OwnerPhase::Draining(d(41)), TaskView::Draining),
            (OwnerPhase::Unknown(d(41)), TaskView::NeedsReconcile),
            (OwnerPhase::FailedDrained(d(41)), TaskView::Failed),
        ] {
            let rows = owner_rows(phase, OwnerPhase::Pending);
            let view = checked.owner_view(d(30), false, &rows, &[]).unwrap();
            assert_eq!(view[&1], expected);
            assert_eq!(view[&2], TaskView::WaitingDependency);
        }
    }

    #[test]
    fn owner_view_accepts_only_bound_receipts_and_stops_new_work() {
        let f = Fixture::new();
        let checked = f.check().unwrap();
        let rows = owner_rows(OwnerPhase::Accepted(d(41)), OwnerPhase::Pending);
        assert_eq!(
            checked.owner_view(d(30), false, &rows, &[]),
            Err(Error::Receipt)
        );
        let receipt = [f.receipt(1)];
        let view = checked.owner_view(d(30), false, &rows, &receipt).unwrap();
        assert_eq!(view[&1], TaskView::Accepted);
        assert_eq!(view[&2], TaskView::Candidate);
        let view = checked.owner_view(d(30), true, &rows, &receipt).unwrap();
        assert_eq!(view[&2], TaskView::Stopped);
        assert_eq!(
            checked.owner_view(d(31), false, &rows, &receipt),
            Err(Error::Receipt)
        );
    }

    #[test]
    fn owner_view_serializes_equal_namespaces_and_holds_unknown_claim() {
        let mut f = Fixture::new();
        f.tasks[1].dependencies.clear();
        f.contracts[1].inputs.clear();
        f.members[0].replicas = 2;
        let checked = f.check().unwrap();
        let rows = owner_rows(OwnerPhase::Pending, OwnerPhase::Pending);
        let view = checked.owner_view(d(30), false, &rows, &[]).unwrap();
        assert_eq!(view[&1], TaskView::Candidate);
        assert_eq!(view[&2], TaskView::WaitingNamespace);
        let rows = owner_rows(OwnerPhase::Unknown(d(41)), OwnerPhase::Pending);
        let view = checked.owner_view(d(30), false, &rows, &[]).unwrap();
        assert_eq!(view[&2], TaskView::WaitingNamespace);
        let rows = owner_rows(OwnerPhase::Unknown(d(41)), OwnerPhase::Running(d(42)));
        assert_eq!(
            checked.owner_view(d(30), false, &rows, &[]),
            Err(Error::Contract)
        );
    }

    #[test]
    fn owner_view_rejects_namespace_and_attempt_drift() {
        let f = Fixture::new();
        let checked = f.check().unwrap();
        let mut rows = owner_rows(OwnerPhase::Pending, OwnerPhase::Pending);
        rows[1].namespace = Some(d(7));
        assert_eq!(
            checked.owner_view(d(30), false, &rows, &[]),
            Err(Error::Contract)
        );
        let rows = owner_rows(
            OwnerPhase::FailedDrained(d(41)),
            OwnerPhase::CancelledDrained(d(41)),
        );
        assert_eq!(
            checked.owner_view(d(30), false, &rows, &[]),
            Err(Error::Receipt)
        );
        let rows = owner_rows(OwnerPhase::Pending, OwnerPhase::Running(d(42)));
        assert_eq!(
            checked.owner_view(d(30), false, &rows, &[]),
            Err(Error::Receipt)
        );
    }

    #[test]
    fn single_receipt_never_proves_replicated_shard_coverage() {
        let mut f = Fixture::new();
        f.tasks[0].replicas = 2;
        f.members[0].replicas = 2;
        let checked = validate(Proposal {
            revision: d(30),
            tasks: &f.tasks,
            members: &f.members,
            assignments: &f.assignments,
            contracts: &f.contracts,
            external: &f.external,
            max_items: 3,
            targets: &f.targets,
        })
        .unwrap();
        let rows = owner_rows(OwnerPhase::Pending, OwnerPhase::Pending);
        let view = checked.owner_view(d(30), false, &rows, &[]).unwrap();
        assert_eq!(view[&1], TaskView::NeedsReplicaEvidence);
        assert_eq!(view[&2], TaskView::WaitingDependency);
        let rows = owner_rows(OwnerPhase::Accepted(d(41)), OwnerPhase::Pending);
        assert_eq!(
            checked.owner_view(d(30), false, &rows, &[f.receipt(1)]),
            Err(Error::Receipt)
        );
        assert_eq!(project(&checked, &[f.receipt(1)]), Err(Error::Receipt));
    }

    fn local_manifest() -> crate::harness::Manifest {
        use crate::harness::{Capability, Kind, Manifest, Protocol, Route};
        Manifest {
            kind: Kind::NativeJanQwen,
            protocol: Protocol::NativeV1,
            pin: d(60),
            supported: BTreeSet::from([Capability::Chat, Capability::Propose]),
            route: Route::Local,
        }
    }

    fn local_binding<'a>(
        f: &Fixture,
        task: u16,
        manifest: &'a crate::harness::Manifest,
    ) -> LocalBinding<'a> {
        use crate::budget::{Amount, Demand};
        use crate::harness_wave::{Current, PolicyStamp, Worker};
        LocalBinding {
            task,
            pin: f.contracts[usize::from(task - 1)].primary,
            worker: Worker {
                demand: Demand {
                    worker: format!("task-{task}"),
                    amount: Amount {
                        ram: 16,
                        vram: 8,
                        generated: 16,
                        prompt: 112,
                    },
                },
                plan: crate::harness::negotiate(
                    manifest,
                    manifest,
                    &manifest.supported,
                    &manifest.supported,
                    true,
                )
                .unwrap(),
                current: Current {
                    manifest,
                    allowed: &manifest.supported,
                    policy: PolicyStamp {
                        generation: 1,
                        local_only: true,
                    },
                },
            },
        }
    }

    fn scoped_wave(ram: u64) -> crate::harness_wave::HarnessWave {
        use crate::budget::Amount;
        use crate::harness_wave::HarnessWave;
        use crate::session::Session;
        let capacity = Amount {
            ram,
            vram: 16,
            generated: 64,
            prompt: 448,
        };
        HarnessWave::new_scoped(Session::new(capacity, 100, 100, 20).unwrap(), d(61), d(62))
            .unwrap()
    }

    fn first_wave<'a>(
        rows: &'a [OwnerRow],
        reviewed_harnesses: &'a BTreeMap<u16, Digest>,
    ) -> FirstWave<'a> {
        FirstWave {
            revision: d(30),
            project: d(61),
            session: d(62),
            policy: crate::harness_wave::PolicyStamp {
                generation: 1,
                local_only: true,
            },
            rows,
            reviewed_harnesses,
            attempt: "first",
            now: 100,
        }
    }

    #[test]
    fn coordinated_first_wave_reserves_and_settles_in_existing_ledger() {
        use crate::budget::Amount;
        use crate::harness::Event;
        use crate::harness_wave::ResultState;
        let f = Fixture::new();
        let checked = f.check().unwrap();
        let m = local_manifest();
        let rows = owner_rows(OwnerPhase::Pending, OwnerPhase::Pending);
        let pins = BTreeMap::from([(1, m.pin)]);
        let mut wave = scoped_wave(32);
        let keys = checked
            .reserve_first_local_wave(
                &mut wave,
                first_wave(&rows, &pins),
                vec![local_binding(&f, 1, &m)],
            )
            .unwrap();
        assert_eq!(wave.snapshot().reserved.ram, 16);
        let current = local_binding(&f, 1, &m).worker.current;
        wave.dispatch(&keys[0], &current, 100).unwrap();
        wave.record(&keys[0], &current, 101, 1, Event::Started)
            .unwrap();
        wave.record(&keys[0], &current, 102, 2, Event::ReportedDone)
            .unwrap();
        assert_eq!(wave.snapshot().reserved.ram, 16);
        assert_eq!(
            wave.settle(&keys[0], &current, 103, Some((2, 3))),
            Ok(ResultState::MeasuredReport)
        );
        assert_eq!(wave.snapshot().reserved, Amount::default());
        assert_eq!(wave.snapshot().spent.generated, 2);
        assert!(matches!(
            checked.reserve_first_local_wave(
                &mut wave,
                first_wave(&rows, &pins),
                vec![local_binding(&f, 1, &m)]
            ),
            Err(AdmissionError::Preflight)
        ));
        // A harness report is not an accepted artifact receipt.
        assert_eq!(project(&checked, &[]), Ok(vec![1]));
    }

    #[test]
    fn coordinated_first_wave_rejects_wrong_dependency_and_scope() {
        let f = Fixture::new();
        let checked = f.check().unwrap();
        let m = local_manifest();
        let rows = owner_rows(OwnerPhase::Pending, OwnerPhase::Pending);
        let mut wave = scoped_wave(32);
        let pins = BTreeMap::from([(2, m.pin)]);
        assert!(matches!(
            checked.reserve_first_local_wave(
                &mut wave,
                first_wave(&rows, &pins),
                vec![local_binding(&f, 2, &m)]
            ),
            Err(AdmissionError::Preflight)
        ));
        let pins = BTreeMap::from([(1, m.pin)]);
        let mut request = first_wave(&rows, &pins);
        request.session = d(63);
        assert!(matches!(
            checked.reserve_first_local_wave(&mut wave, request, vec![local_binding(&f, 1, &m)]),
            Err(AdmissionError::Preflight)
        ));
        assert!(wave.idle());
    }

    #[test]
    fn coordinated_first_wave_does_not_bypass_budget_or_manifest_pin() {
        let f = Fixture::new();
        let checked = f.check().unwrap();
        let m = local_manifest();
        let rows = owner_rows(OwnerPhase::Pending, OwnerPhase::Pending);
        let mut wave = scoped_wave(8);
        let wrong = BTreeMap::from([(1, d(63))]);
        assert!(matches!(
            checked.reserve_first_local_wave(
                &mut wave,
                first_wave(&rows, &wrong),
                vec![local_binding(&f, 1, &m)]
            ),
            Err(AdmissionError::Preflight)
        ));
        assert!(!wave.stopped());
        let pins = BTreeMap::from([(1, m.pin)]);
        assert!(matches!(
            checked.reserve_first_local_wave(
                &mut wave,
                first_wave(&rows, &pins),
                vec![local_binding(&f, 1, &m)]
            ),
            Err(AdmissionError::Runtime(_))
        ));
        assert!(wave.stopped());
        assert!(wave.idle());
    }

    fn local_sequence(f: &Fixture, ram: u64) -> LocalSequence {
        LocalSequence::new(
            f.check().unwrap(),
            scoped_wave(ram),
            d(61),
            d(62),
            crate::harness_wave::PolicyStamp {
                generation: 1,
                local_only: true,
            },
            BTreeMap::from([(1, d(60)), (2, d(60))]),
        )
        .unwrap()
    }

    fn report(
        seq: &mut LocalSequence,
        attempt: Digest,
        current: &crate::harness_wave::Current<'_>,
        now: u64,
    ) {
        use crate::harness::Event;
        seq.dispatch(attempt, current, now).unwrap();
        seq.record(attempt, current, now + 1, 1, Event::Started)
            .unwrap();
        seq.record(attempt, current, now + 2, 2, Event::ReportedDone)
            .unwrap();
    }

    #[test]
    fn sequence_two_tasks_share_ledger_and_wait_for_accepted_artifact() {
        use crate::harness_wave::ResultState;
        let f = Fixture::new();
        let m = local_manifest();
        let current = local_binding(&f, 1, &m).worker.current;
        let mut seq = local_sequence(&f, 32);
        seq.reserve(d(41), local_binding(&f, 1, &m), 100).unwrap();
        assert_eq!(seq.view().unwrap()[&1], TaskView::Prepared);
        report(&mut seq, d(41), &current, 100);
        assert_eq!(seq.snapshot().reserved.ram, 16);
        assert_eq!(
            seq.settle(d(41), &current, 103, Some((2, 3))),
            Ok(ResultState::MeasuredReport)
        );
        assert_eq!(seq.snapshot().reserved.ram, 0);
        assert_eq!(seq.view().unwrap()[&1], TaskView::AwaitingReceipt);
        assert_eq!(seq.view().unwrap()[&2], TaskView::WaitingDependency);
        assert_eq!(
            seq.reserve(d(42), local_binding(&f, 2, &m), 104),
            Err(AdmissionError::Preflight)
        );
        let mut wrong = f.receipt(1);
        wrong.attempt = d(99);
        assert_eq!(
            seq.accept(wrong, current.policy, 104),
            Err(AdmissionError::Preflight)
        );
        seq.accept(f.receipt(1), current.policy, 104).unwrap();
        assert_eq!(seq.view().unwrap()[&2], TaskView::Candidate);
        seq.reserve(d(42), local_binding(&f, 2, &m), 105).unwrap();
        assert_eq!(
            seq.dispatch(d(41), &current, 106),
            Err(AdmissionError::Preflight)
        );
        report(&mut seq, d(42), &current, 106);
        assert_eq!(
            seq.record(d(41), &current, 109, 3, crate::harness::Event::Progress),
            Err(AdmissionError::Preflight)
        );
        assert_eq!(
            seq.settle(d(41), &current, 109, Some((2, 3))),
            Err(AdmissionError::Preflight)
        );
        assert_eq!(
            seq.settle(d(42), &current, 109, Some((4, 5))),
            Ok(ResultState::MeasuredReport)
        );
        seq.accept(f.receipt(2), current.policy, 110).unwrap();
        assert_eq!(seq.view().unwrap()[&2], TaskView::Accepted);
        assert_eq!(seq.snapshot().spent.generated, 6);
        assert_eq!(seq.snapshot().spent.prompt, 8);
        assert_eq!(seq.snapshot().reserved.ram, 0);
    }

    #[test]
    fn sequence_stop_and_unknown_usage_never_unlock_successor() {
        use crate::harness_wave::ResultState;
        let f = Fixture::new();
        let m = local_manifest();
        let current = local_binding(&f, 1, &m).worker.current;
        let mut seq = local_sequence(&f, 32);
        seq.reserve(d(41), local_binding(&f, 1, &m), 100).unwrap();
        report(&mut seq, d(41), &current, 100);
        assert_eq!(
            seq.settle(d(41), &current, 103, None),
            Ok(ResultState::NoPublication)
        );
        assert!(seq.stopped());
        assert_eq!(
            seq.accept(f.receipt(1), current.policy, 104),
            Err(AdmissionError::Preflight)
        );
        assert_eq!(seq.view().unwrap()[&2], TaskView::Stopped);
        let mut seq = local_sequence(&f, 32);
        seq.reserve(d(41), local_binding(&f, 1, &m), 100).unwrap();
        seq.stop();
        assert_eq!(seq.snapshot().reserved.ram, 16);
        assert_eq!(seq.void_unstarted(d(99)), Err(AdmissionError::Preflight));
        seq.void_unstarted(d(41)).unwrap();
        assert_eq!(seq.snapshot().reserved.ram, 0);
        assert_eq!(seq.view().unwrap()[&1], TaskView::Cancelled);
    }

    #[test]
    fn sequence_policy_drift_after_settlement_blocks_acceptance() {
        let f = Fixture::new();
        let m = local_manifest();
        let current = local_binding(&f, 1, &m).worker.current;
        let mut seq = local_sequence(&f, 32);
        seq.reserve(d(41), local_binding(&f, 1, &m), 100).unwrap();
        report(&mut seq, d(41), &current, 100);
        seq.settle(d(41), &current, 103, Some((2, 3))).unwrap();
        let changed = crate::harness_wave::PolicyStamp {
            generation: 2,
            ..current.policy
        };
        assert_eq!(
            seq.accept(f.receipt(1), changed, 104),
            Err(AdmissionError::Preflight)
        );
        assert!(seq.stopped());
        assert_eq!(seq.view().unwrap()[&2], TaskView::Stopped);
    }

    #[test]
    fn sequence_heartbeat_stops_quiet_worker_but_retains_reservation() {
        let f = Fixture::new();
        let m = local_manifest();
        let current = local_binding(&f, 1, &m).worker.current;
        let mut seq = local_sequence(&f, 32);
        seq.reserve(d(41), local_binding(&f, 1, &m), 100).unwrap();
        seq.dispatch(d(41), &current, 100).unwrap();
        seq.tick(119, current.policy).unwrap();
        assert!(matches!(
            seq.tick(120, current.policy),
            Err(AdmissionError::Runtime(_))
        ));
        assert!(seq.stopped());
        assert_eq!(seq.view().unwrap()[&1], TaskView::Draining);
        assert_eq!(seq.view().unwrap()[&2], TaskView::Stopped);
        assert_eq!(seq.snapshot().reserved.ram, 16);
        assert_eq!(
            seq.settle(d(41), &current, 121, Some((2, 3))),
            Ok(crate::harness_wave::ResultState::NoPublication)
        );
        assert_eq!(seq.snapshot().reserved.ram, 0);
    }

    #[test]
    fn sequence_heartbeat_checks_deadline_during_receipt_review() {
        let f = Fixture::new();
        let m = local_manifest();
        let current = local_binding(&f, 1, &m).worker.current;
        let mut seq = local_sequence(&f, 32);
        seq.reserve(d(41), local_binding(&f, 1, &m), 100).unwrap();
        report(&mut seq, d(41), &current, 100);
        seq.settle(d(41), &current, 103, Some((2, 3))).unwrap();
        seq.tick(199, current.policy).unwrap();
        assert!(matches!(
            seq.tick(200, current.policy),
            Err(AdmissionError::Runtime(_))
        ));
        assert_eq!(seq.view().unwrap()[&1], TaskView::Cancelled);
        assert_eq!(seq.view().unwrap()[&2], TaskView::Stopped);
        assert_eq!(
            seq.accept(f.receipt(1), current.policy, 200),
            Err(AdmissionError::Preflight)
        );
        assert_eq!(seq.snapshot().spent.generated, 2);
    }

    #[test]
    fn sequence_heartbeat_revocation_while_prepared_requires_cleanup() {
        let f = Fixture::new();
        let m = local_manifest();
        let current = local_binding(&f, 1, &m).worker.current;
        let mut seq = local_sequence(&f, 32);
        seq.reserve(d(41), local_binding(&f, 1, &m), 100).unwrap();
        let changed = crate::harness_wave::PolicyStamp {
            generation: 2,
            ..current.policy
        };
        assert_eq!(seq.tick(101, changed), Err(AdmissionError::Preflight));
        assert!(seq.stopped());
        assert_eq!(seq.snapshot().reserved.ram, 16);
        assert!(seq.dispatch(d(41), &current, 102).is_err());
        seq.void_unstarted(d(41)).unwrap();
        assert_eq!(seq.snapshot().reserved.ram, 0);
        assert_eq!(seq.view().unwrap()[&1], TaskView::Cancelled);
    }

    #[test]
    fn sequence_rejects_oversized_receipt_without_accepting_task() {
        let f = Fixture::new();
        let m = local_manifest();
        let current = local_binding(&f, 1, &m).worker.current;
        let mut seq = local_sequence(&f, 32);
        seq.reserve(d(41), local_binding(&f, 1, &m), 100).unwrap();
        report(&mut seq, d(41), &current, 100);
        seq.settle(d(41), &current, 103, Some((2, 3))).unwrap();
        let mut receipt = f.receipt(1);
        let artifact = receipt.outputs[&d(11)];
        for n in 50..=115 {
            receipt.outputs.insert(d(n), artifact);
        }
        assert_eq!(
            seq.accept(receipt, current.policy, 104),
            Err(AdmissionError::Preflight)
        );
        assert_eq!(seq.view().unwrap()[&1], TaskView::AwaitingReceipt);
        assert_eq!(seq.view().unwrap()[&2], TaskView::WaitingDependency);
        seq.accept(f.receipt(1), current.policy, 105).unwrap();
        assert_eq!(seq.view().unwrap()[&2], TaskView::Candidate);
    }

    #[test]
    fn coordination_labels_separate_plan_revisions_and_tasks() {
        let label = coordination_label(d(30), 1).unwrap();
        assert_eq!(label, format!("coord-v1-{}-1", "1e".repeat(32)));
        assert_ne!(coordination_label(d(31), 1), Some(label.clone()));
        assert_ne!(coordination_label(d(30), 2), Some(label));
        assert_eq!(coordination_label(d(0), 1), None);
        assert_eq!(coordination_label(d(30), 0), None);
    }
}
