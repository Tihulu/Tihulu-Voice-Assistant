// SPDX-License-Identifier: AGPL-3.0-only
//! Cooperating Linux owner for one private v7 fixture database. One advisory
//! file lock survives until the last owned wave drops. Not a host-wide lock,
//! hostile-filesystem sandbox, authorization or process-exit proof.
use super::guarded::budgeted::{
    Budget, BudgetStore, CoordinationAttempt, Pending, RecoveryView, Usage,
};
use super::guarded::{GuardedReplayStore, Peer};
use super::{Digest, ReplayStore};
use crate::admission::{AdmissionError, GuardedWave};
use crate::exclusive::{check_fixture_sidecars, open_fixture_db, open_locked};
use crate::{Error, Id, Store};
use jarvis_core::harness_wave::PolicyStamp;
use jarvis_core::session::Session;
use std::collections::{BTreeMap, BTreeSet};
use std::fs::{self, File};
use std::os::unix::fs::MetadataExt;
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex, Weak};

/// Owner-only diagnostic facts, never a resume or dispatch permit.
#[derive(Debug, Eq, PartialEq)]
pub struct OwnerRecovery {
    pub effective_stopped: bool,
    pub durable: RecoveryView,
}

pub struct BudgetOwner {
    store: BudgetStore,
    path: FixturePath,
    lock: Arc<File>,
    live_scopes: BTreeMap<Id, Weak<()>>,
    stop_gate: Arc<Mutex<bool>>,
}

// Sequential replacement detection only; the trusted-directory contract
// still excludes concurrent path mutation and hostile same-UID writers.
fn private_identity(path: &Path) -> Result<(u64, u64), Error> {
    let meta = fs::symlink_metadata(path).map_err(|_| Error::Database)?;
    if !meta.is_file() || meta.nlink() != 1 || meta.mode() & 0o077 != 0 {
        return Err(Error::Invalid);
    }
    Ok((meta.dev(), meta.ino()))
}

#[derive(Clone)]
pub(crate) struct FixturePath {
    directory: PathBuf,
    database_identity: (u64, u64),
}

impl FixturePath {
    fn new(directory: PathBuf) -> Result<Self, Error> {
        let database_identity = private_identity(&directory.join("fixture.sqlite"))?;
        Ok(Self {
            directory,
            database_identity,
        })
    }

    pub(crate) fn check(&self, lock: &File) -> Result<(), Error> {
        check_fixture_sidecars(&self.directory)?;
        let lock_meta = lock.metadata().map_err(|_| Error::Database)?;
        if private_identity(&self.directory.join("owner.lock"))?
            != (lock_meta.dev(), lock_meta.ino())
            || private_identity(&self.directory.join("fixture.sqlite"))? != self.database_identity
        {
            return Err(Error::Invalid);
        }
        Ok(())
    }
}

impl BudgetOwner {
    /// Create a fresh disposable fixture with 1–10 explicit session scopes.
    /// Never overwrite an existing database or migrate production data.
    pub fn initialize(
        directory: &Path,
        capacity: Budget,
        scopes: &[(Id, Id)],
    ) -> Result<Self, Error> {
        if !capacity.valid() || scopes.is_empty() || scopes.len() > 10 {
            return Err(Error::Invalid);
        }
        let mut sessions = BTreeSet::new();
        if scopes
            .iter()
            .any(|(p, s)| *p == [0; 16] || *s == [0; 16] || !sessions.insert(*s))
        {
            return Err(Error::Invalid);
        }
        let (db, directory, lock) = open_locked(directory, true)?;
        let v1 = Store::initialize(db)?;
        let mut projects = BTreeSet::new();
        for &(project, session) in scopes {
            if projects.insert(project) {
                v1.project(project, "Fixture")?;
            }
            v1.session(session, Some(project))?;
        }
        let v2 = ReplayStore::upgrade_fixture(v1.db)?;
        let v3 = GuardedReplayStore::upgrade_fixture(v2.db)?;
        let v4 = GuardedReplayStore::upgrade_serial_fixture(v3.store.db)?;
        let store = BudgetStore::upgrade_fixture(v4.store.db, capacity)?;
        Ok(Self {
            store,
            path: FixturePath::new(directory)?,
            lock: Arc::new(lock),
            live_scopes: BTreeMap::new(),
            stop_gate: Arc::new(Mutex::new(false)),
        })
    }

    pub fn reopen(directory: &Path) -> Result<Self, Error> {
        let (db, directory, lock) = open_locked(directory, false)?;
        let store = BudgetStore::reopen(db)?;
        let stopped = store.stopped()?;
        Ok(Self {
            store,
            path: FixturePath::new(directory)?,
            lock: Arc::new(lock),
            live_scopes: BTreeMap::new(),
            stop_gate: Arc::new(Mutex::new(stopped)),
        })
    }

    pub fn usage(&self) -> Result<Usage, Error> {
        self.check_path_identity()?;
        self.store.usage()
    }

    /// One-way stop for this disposable database. A failed durable write
    /// leaves the current owner gate closed, but is NOT restart proof.
    pub fn stop_all(&mut self) -> Result<(), Error> {
        let mut stopped = self.stop_gate.lock().map_err(|_| Error::Conflict)?;
        *stopped = true;
        self.check_path_identity()?;
        self.store.stop_all()
    }

    pub fn stopped(&self) -> Result<bool, Error> {
        let stopped = self.stop_gate.lock().map_err(|_| Error::Conflict)?;
        if *stopped {
            return Ok(true);
        }
        self.check_path_identity()?;
        self.store.stopped()
    }

    pub fn policy(&self) -> Result<PolicyStamp, Error> {
        self.check_path_identity()?;
        self.store.policy()
    }

    /// Only between fully drained waves and after all wrappers are dropped.
    /// This never grants an effect or replaces immediate runtime stop.
    pub fn advance_policy(&mut self, stamp: PolicyStamp) -> Result<(), Error> {
        let stopped = self.stop_gate.lock().map_err(|_| Error::Conflict)?;
        if *stopped {
            return Err(Error::Conflict);
        }
        if Arc::strong_count(&self.lock) != 1 {
            return Err(Error::Busy);
        }
        self.check_path_identity()?;
        self.store.advance_policy(stamp)
    }

    pub fn pending(&self) -> Result<Vec<Pending>, Error> {
        self.check_path_identity()?;
        self.store.pending()
    }

    /// One durable read plus the cooperating owner's in-memory stop gate.
    /// The latter can be closed even if the stop write failed.
    pub fn recovery_view(&self) -> Result<OwnerRecovery, Error> {
        let stopped = self.stop_gate.lock().map_err(|_| Error::Conflict)?;
        self.check_path_identity()?;
        let durable = self.store.recovery_view()?;
        Ok(OwnerRecovery {
            effective_stopped: *stopped || durable.durable_stopped,
            durable,
        })
    }

    /// Inspect an exact task/plan/attempt correlation under the existing
    /// exclusive owner. No receipt, reservation or resume permission.
    pub fn coordination_attempt(
        &self,
        project: Id,
        session: Id,
        revision: Digest,
        task: u16,
        attempt: Digest,
    ) -> Result<Option<CoordinationAttempt>, Error> {
        let _stopped = self.stop_gate.lock().map_err(|_| Error::Conflict)?;
        self.check_path_identity()?;
        self.store
            .coordination_attempt(project, session, revision, task, attempt)
    }

    fn check_path_identity(&self) -> Result<(), Error> {
        self.path.check(&self.lock)
    }

    /// Open another private wave connection under the SAME lock. SQLite
    /// admits the actual work atomically under one global database budget.
    /// Idle wrappers are bounded too, and no raw connection escapes.
    pub fn wave(
        &mut self,
        runtime: Session,
        project: Id,
        session: Id,
    ) -> Result<GuardedWave, AdmissionError> {
        // Do not query SQLite before rechecking the private path: a
        // substituted sidecar may otherwise be touched by the stop read.
        if *self
            .stop_gate
            .lock()
            .map_err(|_| AdmissionError::OwnerStopped)?
        {
            return Err(AdmissionError::OwnerStopped);
        }
        self.live_scopes
            .retain(|_, scope| scope.strong_count() != 0);
        if self.live_scopes.len() >= 10 || self.live_scopes.contains_key(&session) {
            return Err(AdmissionError::Busy);
        }
        self.check_path_identity()
            .map_err(AdmissionError::Storage)?;
        let db = open_fixture_db(&self.path.directory, false).map_err(AdmissionError::Storage)?;
        let store = BudgetStore::reopen(db).map_err(AdmissionError::Storage)?;
        if store.stopped().map_err(AdmissionError::Storage)? {
            return Err(AdmissionError::OwnerStopped);
        }
        let wave = GuardedWave::new_budgeted(store, runtime, project, session)?;
        let scope = Arc::new(());
        self.live_scopes.insert(session, Arc::downgrade(&scope));
        Ok(wave.retain_shared_lock(
            self.lock.clone(),
            scope,
            self.stop_gate.clone(),
            self.path.clone(),
        ))
    }

    /// Fresh synthetic ACP plan only. Existing plan history needs explicit
    /// reconciliation; an in-memory receipt cannot be recovered on reopen.
    pub fn coordination_pilot(
        &mut self,
        runtime: Session,
        project: Id,
        session: Id,
        checked: jarvis_core::artifact_contract::Checked,
        policy: PolicyStamp,
        reviewed: BTreeMap<u16, Digest>,
    ) -> Result<crate::admission::CoordinationPilot, AdmissionError> {
        let wave = self.wave(runtime, project, session)?;
        crate::admission::CoordinationPilot::new(wave, checked, policy, reviewed)
    }

    /// Recovery cannot release live owned waves behind their back.
    /// Once every wrapper is gone the trusted owner must independently
    /// establish exact process cleanup before supplying this observation.
    pub fn observe_drained(
        &mut self,
        session: Id,
        attempt: Digest,
        peers: &[Peer],
    ) -> Result<(), Error> {
        if Arc::strong_count(&self.lock) != 1 {
            return Err(Error::Busy);
        }
        self.check_path_identity()?;
        self.store.observe_drained(session, attempt, peers)
    }
}
