// SPDX-License-Identifier: AGPL-3.0-only
//! Restricted ACP v1 typed lifecycle fixture, based on official initialization,
//! session setup and prompt-turn docs. NOT a JSON-RPC parser or live adapter.
//! No client fs/terminal/auth/MCP capability, session load, tools or IO.
use crate::harness::{self, Capability, Event, Manifest, Negotiated, Protocol};
use crate::harness_wave::{Current, PolicyStamp};
use crate::synthetic_transport::{Frame, Identity};
use std::collections::BTreeSet;
use std::sync::Arc;

pub const INITIALIZE_ID: u64 = 0;
pub const SESSION_NEW_ID: u64 = 1;
pub const PROMPT_ID: u64 = 2;
pub const MAX_SESSION_ID: usize = 256;
pub const MAX_UPDATE_BYTES: usize = 16_384;
pub const MAX_PERMISSION_REPLIES: usize = 32;
pub const MAX_CANCEL_UPDATES: usize = 64;
pub const MAX_CANCEL_BYTES: usize = 262_144;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Phase {
    Initializing,
    Initialized,
    Creating,
    Ready,
    Prompting,
    Held,
    Cancelling,
    Terminal,
    Closed,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error {
    Foreign,
    Phase,
    Version,
    Authentication,
    RpcId,
    Session,
    Unsupported,
    Limit,
    Policy,
    Harness(harness::Error),
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum StopReason {
    EndTurn,
    MaxTokens,
    MaxTurnRequests,
    Refusal,
    Cancelled,
    Unknown,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Update {
    Text { bytes: usize },
    Plan,
    ToolCall,
    ToolCallUpdate,
    Unsupported,
}

/// Already-decoded prompt observations for the trusted local adapter bridge.
/// These are not raw wire messages or authorization.
pub enum Observation<'a> {
    PromptSent,
    Update { session_id: &'a str, update: Update },
    Permission { session_id: &'a str },
    PermissionRequest { session_id: &'a str, rpc_id: u64 },
    Result { rpc_id: u64, reason: StopReason },
    Fault,
}

pub struct Ingress<'a> {
    pub source: Identity,
    pub observation: Observation<'a>,
}

/// Diagnostics only, never evidence of reaped processes or permission to publish.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum CancelObservation {
    DiscardedProgress,
    ReportedCancelled,
}

/// Outbound cancellation metadata only, no I/O or grant. The exact session
/// is already validated as a restricted ASCII token by session_created.
#[derive(Debug, Eq, PartialEq)]
pub struct CancelPlan {
    session_id: String,
    send_cancel: bool,
    permission_id: Option<u64>,
}

impl CancelPlan {
    pub fn session_id(&self) -> &str {
        &self.session_id
    }

    pub fn sends_cancel(&self) -> bool {
        self.send_cancel
    }

    pub fn cancelled_permission(&self) -> Option<u64> {
        self.permission_id
    }

    /// Consume this plan into bounded ACP JSON-RPC LF-delimited bytes.
    /// The session token is validated again before interpolation; IDs are
    /// unsigned integers. No generic serializer, user text or grant path.
    /// The caller must not retry a possibly delivered write. No I/O here.
    pub fn into_wire_lines(self) -> Result<Vec<Vec<u8>>, Error> {
        if self.session_id.is_empty()
            || self.session_id.len() > MAX_SESSION_ID
            || !self
                .session_id
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || b"_.-".contains(&b))
        {
            return Err(Error::Session);
        }
        let mut lines = Vec::with_capacity(2);
        if self.send_cancel {
            lines.push(
                format!(
                    "{{\"jsonrpc\":\"2.0\",\"method\":\"session/cancel\",\"params\":{{\"sessionId\":\"{}\"}}}}\n",
                    self.session_id
                )
                .into_bytes(),
            );
        }
        if let Some(id) = self.permission_id {
            lines.push(
                format!(
                    "{{\"jsonrpc\":\"2.0\",\"id\":{id},\"result\":{{\"outcome\":{{\"outcome\":\"cancelled\"}}}}}}\n"
                )
                .into_bytes(),
            );
        }
        Ok(lines)
    }
}

/// Already-decoded, bounded fixture observations. No raw content retained.
pub struct Adapter {
    identity: Identity,
    instance: Arc<()>,
    plan: Negotiated,
    policy: PolicyStamp,
    phase: Phase,
    session: Option<String>,
    sequence: u64,
    pending_permission: Option<u64>,
    replied: BTreeSet<u64>,
    cancel_updates: usize,
    cancel_bytes: usize,
}

impl Adapter {
    pub fn new(
        identity: Identity,
        reviewed: &Manifest,
        current: &Current<'_>,
        requested: &BTreeSet<Capability>,
    ) -> Result<Self, Error> {
        if !identity.valid() {
            return Err(Error::Foreign);
        }
        if reviewed.protocol != Protocol::AcpV1 {
            return Err(Error::Version);
        }
        if current.policy.generation == 0 {
            return Err(Error::Policy);
        }
        if !requested.contains(&Capability::Chat)
            || requested.iter().any(|c| {
                !matches!(
                    c,
                    Capability::Chat
                        | Capability::Stream
                        | Capability::Cancel
                        | Capability::Propose
                )
            })
        {
            return Err(Error::Unsupported);
        }
        let plan = harness::negotiate(
            reviewed,
            current.manifest,
            current.allowed,
            requested,
            current.policy.local_only,
        )
        .map_err(Error::Harness)?;
        Ok(Self {
            identity,
            instance: Arc::new(()),
            plan,
            policy: current.policy,
            phase: Phase::Initializing,
            session: None,
            sequence: 0,
            pending_permission: None,
            replied: BTreeSet::new(),
            cancel_updates: 0,
            cancel_bytes: 0,
        })
    }

    /// Pure readiness recheck at the trusted owner dispatch boundary.
    pub(crate) fn ready_for(&self, current: &Current<'_>) -> Result<(), Error> {
        if self.phase != Phase::Ready {
            return Err(Error::Phase);
        }
        if self.policy != current.policy {
            return Err(Error::Policy);
        }
        self.plan
            .recheck(current.manifest, current.allowed, current.policy.local_only)
            .map_err(Error::Harness)
    }

    pub(crate) fn instance(&self) -> Arc<()> {
        self.instance.clone()
    }

    pub(crate) fn source_matches(&self, source: Identity) -> bool {
        self.identity == source
    }

    pub(crate) fn plan_matches(&self, plan: &Negotiated) -> bool {
        self.plan == *plan
    }

    pub(crate) fn accept(
        &mut self,
        source: Identity,
        current: &Current<'_>,
        observation: Observation<'_>,
    ) -> Result<Frame, Error> {
        match observation {
            Observation::PromptSent => self.begin_prompt(source, current),
            Observation::Update { session_id, update } => {
                self.update(source, current, session_id, update)
            }
            Observation::Permission { session_id } => {
                self.permission_requested(source, current, session_id)
            }
            Observation::PermissionRequest { session_id, rpc_id } => {
                let frame = self.permission_requested(source, current, session_id)?;
                self.pending_permission = Some(rpc_id);
                Ok(frame)
            }
            Observation::Result { rpc_id, reason } => {
                self.prompt_result(source, current, rpc_id, reason)
            }
            Observation::Fault => {
                if source != self.identity {
                    return Err(Error::Foreign);
                }
                self.fail(Error::Unsupported)
            }
        }
    }

    pub fn phase(&self) -> Phase {
        self.phase
    }

    fn fail<T>(&mut self, error: Error) -> Result<T, Error> {
        self.phase = Phase::Closed;
        Err(error)
    }

    fn check(
        &mut self,
        source: Identity,
        current: &Current<'_>,
        expected: Phase,
    ) -> Result<(), Error> {
        // Foreign connection cannot mutate this adapter's state.
        if source != self.identity {
            return Err(Error::Foreign);
        }
        if self.phase != expected {
            return self.fail(Error::Phase);
        }
        if self.policy != current.policy {
            return self.fail(Error::Policy);
        }
        if let Err(error) =
            self.plan
                .recheck(current.manifest, current.allowed, current.policy.local_only)
        {
            return self.fail(Error::Harness(error));
        }
        Ok(())
    }

    /// The client offered v1 only and no optional client capabilities.
    /// Conservatively HOLD any authentication-method negotiation.
    pub fn initialized(
        &mut self,
        source: Identity,
        current: &Current<'_>,
        rpc_id: u64,
        protocol_version: u16,
        offers_authentication: bool,
    ) -> Result<(), Error> {
        self.check(source, current, Phase::Initializing)?;
        if rpc_id != INITIALIZE_ID {
            return self.fail(Error::RpcId);
        }
        if protocol_version != 1 {
            return self.fail(Error::Version);
        }
        if offers_authentication {
            return self.fail(Error::Authentication);
        }
        self.phase = Phase::Initialized;
        Ok(())
    }

    /// Owner has separately reviewed the working directory. No path or MCP
    /// descriptor is accepted here and no session/new message is transmitted.
    pub fn begin_session(&mut self, source: Identity, current: &Current<'_>) -> Result<(), Error> {
        self.check(source, current, Phase::Initialized)?;
        self.phase = Phase::Creating;
        Ok(())
    }

    pub fn session_created(
        &mut self,
        source: Identity,
        current: &Current<'_>,
        rpc_id: u64,
        session_id: &str,
    ) -> Result<(), Error> {
        self.check(source, current, Phase::Creating)?;
        if rpc_id != SESSION_NEW_ID {
            return self.fail(Error::RpcId);
        }
        // Deliberately restricted opaque ASCII subset; no paths or controls.
        if session_id.is_empty()
            || session_id.len() > MAX_SESSION_ID
            || !session_id
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || b"_.-".contains(&b))
        {
            return self.fail(Error::Session);
        }
        self.session = Some(session_id.to_owned());
        self.phase = Phase::Ready;
        Ok(())
    }

    fn frame(&mut self, event: Event) -> Result<Frame, Error> {
        let Some(next) = self.sequence.checked_add(1) else {
            return self.fail(Error::Limit);
        };
        self.sequence = next;
        Ok(Frame {
            protocol: Protocol::AcpV1,
            identity: self.identity,
            sequence: next,
            event,
        })
    }

    fn prompt_scope(
        &mut self,
        source: Identity,
        current: &Current<'_>,
        session_id: &str,
    ) -> Result<(), Error> {
        self.check(source, current, Phase::Prompting)?;
        if self.session.as_deref() != Some(session_id) {
            return self.fail(Error::Session);
        }
        Ok(())
    }

    /// Trusted owner observation of prompt dispatch, not a dispatch ticket.
    pub fn begin_prompt(
        &mut self,
        source: Identity,
        current: &Current<'_>,
    ) -> Result<Frame, Error> {
        self.check(source, current, Phase::Ready)?;
        self.phase = Phase::Prompting;
        self.frame(Event::Started)
    }

    pub fn update(
        &mut self,
        source: Identity,
        current: &Current<'_>,
        session_id: &str,
        update: Update,
    ) -> Result<Frame, Error> {
        self.prompt_scope(source, current, session_id)?;
        match update {
            Update::Text { bytes } if bytes > MAX_UPDATE_BYTES => self.fail(Error::Limit),
            Update::Text { .. } if self.plan.requests(Capability::Stream) => {
                self.frame(Event::Progress)
            }
            Update::Plan if self.plan.requests(Capability::Propose) => self.frame(Event::Progress),
            Update::Text { .. } | Update::Plan => self.fail(Error::Unsupported),
            // No tool execution is supported in this restricted pilot.
            Update::ToolCall | Update::ToolCallUpdate | Update::Unsupported => {
                self.fail(Error::Unsupported)
            }
        }
    }

    /// ACP permission request is a hold, never a grant. Caller must cancel
    /// the actual RPC separately in a future reviewed wire adapter.
    pub fn permission_requested(
        &mut self,
        source: Identity,
        current: &Current<'_>,
        session_id: &str,
    ) -> Result<Frame, Error> {
        self.prompt_scope(source, current, session_id)?;
        self.phase = Phase::Held;
        self.frame(Event::ApprovalNeeded)
    }

    /// A prompt result is not a process-exit observation.
    pub fn prompt_result(
        &mut self,
        source: Identity,
        current: &Current<'_>,
        rpc_id: u64,
        reason: StopReason,
    ) -> Result<Frame, Error> {
        self.check(source, current, Phase::Prompting)?;
        if rpc_id != PROMPT_ID {
            return self.fail(Error::RpcId);
        }
        self.phase = Phase::Terminal;
        self.frame(if reason == StopReason::EndTurn {
            Event::ReportedDone
        } else {
            Event::ReportedFailure
        })
    }

    // These methods are reachable through the exact bound wave only.
    // Stopping must remain possible even after policy revocation.
    pub(crate) fn cancellation(&mut self) -> Result<CancelPlan, Error> {
        if self.phase == Phase::Cancelling {
            return Ok(CancelPlan {
                session_id: self.session.clone().ok_or(Error::Session)?,
                send_cancel: false,
                permission_id: None,
            });
        }
        if !matches!(self.phase, Phase::Prompting | Phase::Held) {
            return Err(Error::Phase);
        }
        let session_id = self.session.clone().ok_or(Error::Session)?;
        let permission_id = self.pending_permission.take();
        if let Some(id) = permission_id {
            self.replied.insert(id);
        }
        self.phase = Phase::Cancelling;
        Ok(CancelPlan {
            session_id,
            send_cancel: true,
            permission_id,
        })
    }

    pub(crate) fn pending_cancellation(
        &mut self,
        session_id: &str,
        rpc_id: u64,
    ) -> Result<CancelPlan, Error> {
        if self.phase != Phase::Cancelling {
            return Err(Error::Phase);
        }
        if self.session.as_deref() != Some(session_id) {
            return self.fail(Error::Session);
        }
        if self.replied.contains(&rpc_id) || self.replied.len() >= MAX_PERMISSION_REPLIES {
            return self.fail(Error::Limit);
        }
        self.replied.insert(rpc_id);
        Ok(CancelPlan {
            session_id: session_id.to_owned(),
            send_cancel: false,
            permission_id: Some(rpc_id),
        })
    }

    pub(crate) fn observe_cancellation(
        &mut self,
        observation: Observation<'_>,
    ) -> Result<CancelObservation, Error> {
        if self.phase != Phase::Cancelling {
            return Err(Error::Phase);
        }
        match observation {
            Observation::Update {
                session_id,
                update: Update::Text { bytes },
            } => {
                if self.session.as_deref() != Some(session_id) {
                    return self.fail(Error::Session);
                }
                if bytes > MAX_UPDATE_BYTES
                    || self.cancel_updates >= MAX_CANCEL_UPDATES
                    || bytes > MAX_CANCEL_BYTES - self.cancel_bytes
                {
                    return self.fail(Error::Limit);
                }
                self.cancel_updates += 1;
                self.cancel_bytes += bytes;
                Ok(CancelObservation::DiscardedProgress)
            }
            Observation::Result { rpc_id, reason } => {
                if rpc_id != PROMPT_ID {
                    return self.fail(Error::RpcId);
                }
                if reason != StopReason::Cancelled {
                    return self.fail(Error::Phase);
                }
                self.phase = Phase::Terminal;
                Ok(CancelObservation::ReportedCancelled)
            }
            _ => self.fail(Error::Unsupported),
        }
    }

    pub fn close(&mut self) {
        self.phase = Phase::Closed;
    }
}
