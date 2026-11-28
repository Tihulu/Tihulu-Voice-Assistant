// SPDX-License-Identifier: AGPL-3.0-only
//! Linux integration test only. Exact known fixture messages, NOT a JSON
//! parser or general process runner. No external provider or descendants.
#![cfg(target_os = "linux")]
use jarvis_core::acp_framing::Decoder;
use jarvis_core::acp_json_guard::guard;
use jarvis_core::acp_v1::{Adapter, CancelObservation, Ingress, Observation, StopReason, Update};
use jarvis_core::budget::{Amount, Demand};
use jarvis_core::harness::{self, Capability, Kind, Manifest, Protocol, Route};
use jarvis_core::harness_wave::{
    Current, HarnessWave, PolicyStamp, ResultState, Worker, WorkerKey,
};
use jarvis_core::session::Session;
use jarvis_core::synthetic_transport::Identity;
use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::io::{Read, Write};
use std::os::unix::fs::DirBuilderExt;
use std::path::PathBuf;
use std::process::{Child, ChildStdin, Command, ExitStatus, Stdio};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::mpsc::{self, Receiver, SyncSender};
use std::thread;
use std::time::{Duration, Instant};

const PEER: &str = include_str!("../../../protocol-reference/stdio_peer_fixture.py");
const INIT: &str = r#"{"jsonrpc":"2.0","id":0,"result":{"protocolVersion":1}}"#;
const READY: &str = r#"{"jsonrpc":"2.0","id":1,"result":{"sessionId":"fixture_1"}}"#;
const TEXT: &str = r#"{"jsonrpc":"2.0","method":"session/update","params":{"sessionId":"fixture_1","update":{"sessionUpdate":"agent_message_chunk","content":{"type":"text","text":"fixture"}}}}"#;
const PERMISSION: &str = r#"{"jsonrpc":"2.0","id":7,"method":"session/request_permission","params":{"sessionId":"fixture_1","toolCall":{"toolCallId":"fixture_call"},"options":[{"optionId":"allow","name":"Allow","kind":"allow_once"}]}}"#;
const DONE: &str = r#"{"jsonrpc":"2.0","id":2,"result":{"stopReason":"end_turn"}}"#;
const CANCELLED: &str = r#"{"jsonrpc":"2.0","id":2,"result":{"stopReason":"cancelled"}}"#;
static NEXT: AtomicU64 = AtomicU64::new(1);

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
enum Fault {
    Io,
    Timeout,
    EarlyEof,
    Framing,
    Wire,
    Limit,
    State,
    Nonzero,
    InvalidMode,
    CancelLimit,
}

struct Directory(PathBuf);
impl Directory {
    fn new() -> Self {
        let path = PathBuf::from(format!(
            "/tmp/jarvis-native-stdio-{}-{}",
            std::process::id(),
            NEXT.fetch_add(1, Ordering::Relaxed)
        ));
        fs::DirBuilder::new().mode(0o700).create(&path).unwrap();
        Self(path)
    }
}
impl Drop for Directory {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

struct Owned(Child);
impl Drop for Owned {
    fn drop(&mut self) {
        if !matches!(self.0.try_wait(), Ok(Some(_))) {
            let _ = self.0.kill();
        }
        let _ = self.0.wait();
    }
}

enum Pipe {
    Bytes(bool, Vec<u8>),
    Eof(bool),
    Error,
}

fn read_pipe(mut reader: impl Read, stdout: bool, tx: SyncSender<Pipe>) {
    let mut buf = [0; 1024];
    loop {
        let event = match reader.read(&mut buf) {
            Ok(0) => Pipe::Eof(stdout),
            Ok(n) => Pipe::Bytes(stdout, buf[..n].to_vec()),
            Err(e) if e.kind() == std::io::ErrorKind::Interrupted => continue,
            Err(_) => Pipe::Error,
        };
        let end = matches!(event, Pipe::Eof(_) | Pipe::Error);
        if tx.send(event).is_err() || end {
            return;
        }
    }
}

struct Reader {
    rx: Receiver<Pipe>,
    framing: Decoder,
    queued: std::collections::VecDeque<String>,
    deadline: Instant,
    out: usize,
    err: usize,
    messages: usize,
    eof_out: bool,
    eof_err: bool,
}

impl Reader {
    fn next(&mut self) -> Result<Option<String>, Fault> {
        loop {
            let remaining = self.deadline.saturating_duration_since(Instant::now());
            if remaining.is_zero() {
                return Err(Fault::Timeout);
            }
            if let Some(line) = self.queued.pop_front() {
                return Ok(Some(line));
            }
            if self.eof_out && self.eof_err {
                return Ok(None);
            }
            let event = self.rx.recv_timeout(remaining).map_err(|e| match e {
                mpsc::RecvTimeoutError::Timeout => Fault::Timeout,
                mpsc::RecvTimeoutError::Disconnected => Fault::Io,
            })?;
            match event {
                Pipe::Bytes(true, data) => {
                    self.out += data.len();
                    if self.out > 512 * 1024 {
                        return Err(Fault::Limit);
                    }
                    let lines = self.framing.push(&data).map_err(|_| Fault::Framing)?;
                    self.messages += lines.len();
                    if self.messages > 128 {
                        return Err(Fault::Limit);
                    }
                    self.queued.extend(lines);
                }
                Pipe::Bytes(false, data) => {
                    self.err += data.len();
                    if self.err > 16 * 1024 {
                        return Err(Fault::Limit);
                    }
                }
                Pipe::Eof(true) => {
                    self.framing.finish().map_err(|_| Fault::Framing)?;
                    self.eof_out = true;
                }
                Pipe::Eof(false) => self.eof_err = true,
                Pipe::Error => return Err(Fault::Io),
            }
        }
    }

    fn expected(&mut self, expected: &str) -> Result<(), Fault> {
        let line = self.next()?.ok_or(Fault::EarlyEof)?;
        guard(line.as_bytes()).map_err(|_| Fault::Wire)?;
        if line != expected {
            return Err(Fault::Wire);
        }
        Ok(())
    }
}

fn write_fixed(
    stdin: &mut impl Write,
    data: &[u8],
    sent: &mut usize,
    deadline: Instant,
) -> Result<(), Fault> {
    if Instant::now() >= deadline {
        return Err(Fault::Timeout);
    }
    // All requests combined fit within the Linux minimum PIPE_BUF. This
    // test never streams arbitrary input or retries an uncertain write.
    if data.len() > 1024 || *sent + data.len() > 2048 {
        return Err(Fault::Limit);
    }
    *sent += data.len();
    stdin.write_all(data).map_err(|_| Fault::Io)?;
    if Instant::now() >= deadline {
        return Err(Fault::Timeout);
    }
    Ok(())
}

fn identity() -> Identity {
    Identity {
        project: [1; 32],
        session: [2; 32],
        attempt: [3; 32],
        worker: [4; 32],
        connection: [5; 32],
    }
}

fn amount() -> Amount {
    Amount {
        ram: 16,
        vram: 8,
        generated: 16,
        prompt: 112,
    }
}

struct Runtime {
    manifest: Manifest,
    wave: HarnessWave,
    key: Option<WorkerKey>,
    dispatched: bool,
    adapter: Adapter,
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

impl Runtime {
    fn new(capacity: Amount) -> Self {
        let manifest = Manifest {
            kind: Kind::OpenCode,
            protocol: Protocol::AcpV1,
            pin: [1; 32],
            supported: BTreeSet::from([Capability::Chat, Capability::Stream, Capability::Cancel]),
            route: Route::Local,
        };
        let adapter = Adapter::new(
            identity(),
            &manifest,
            &current(&manifest),
            &manifest.supported,
        )
        .unwrap();
        let wave = HarnessWave::new_scoped(
            Session::new(capacity, 100, 100, 20).unwrap(),
            identity().project,
            identity().session,
        )
        .unwrap();
        Self {
            manifest,
            wave,
            key: None,
            dispatched: false,
            adapter,
        }
    }

    // Reserve the exact synthetic worker before creating the OS child.
    // A reservation is not OS process authority or measured resource usage.
    fn reserve(&mut self) -> Result<(), Fault> {
        let m = &self.manifest;
        let worker = Worker {
            demand: Demand {
                worker: "a".into(),
                amount: amount(),
            },
            plan: harness::negotiate(m, m, &m.supported, &m.supported, true).unwrap(),
            current: current(m),
        };
        let mut keys = self
            .wave
            .reserve_with_transport(
                "one",
                vec![worker],
                BTreeMap::from([("a".into(), identity())]),
                100,
            )
            .map_err(|_| Fault::State)?;
        self.key = Some(keys.pop().ok_or(Fault::State)?);
        Ok(())
    }

    fn start(&mut self) -> Result<(), Fault> {
        let m = &self.manifest;
        self.adapter
            .session_created(identity(), &current(m), 1, "fixture_1")
            .map_err(|_| Fault::State)?;
        let key = self.key.as_ref().ok_or(Fault::State)?;
        self.wave
            .bind_acp_v1(key, &current(m), identity(), &self.adapter, 100)
            .map_err(|_| Fault::State)?;
        self.wave
            .dispatch_acp_v1(key, &current(m), identity(), &self.adapter, 100)
            .map_err(|_| Fault::State)?;
        self.dispatched = true;
        self.record(Observation::PromptSent)
    }

    // Only called after exact direct child wait, or a failed spawn.
    // Never dispatched refers to the synthetic prompt, not the handshake
    // process. The fixture makes no claim about handshake resource usage.
    fn finish_after_exit(&mut self) {
        let key = self.key.take().expect("reserved before spawn");
        assert_eq!(self.wave.snapshot().reserved, amount());
        if self.dispatched {
            assert_eq!(
                self.wave
                    .settle_transport(&key, &current(&self.manifest), 102, identity(), None),
                Ok(ResultState::NoPublication)
            );
        } else {
            self.wave.stop();
            self.wave
                .void_transport_unstarted(&key, identity())
                .unwrap();
        }
        assert_eq!(self.wave.snapshot().reserved, Amount::default());
    }

    fn record(&mut self, observation: Observation<'_>) -> Result<(), Fault> {
        self.wave
            .record_acp_v1(
                self.key.as_ref().ok_or(Fault::State)?,
                &current(&self.manifest),
                101,
                &mut self.adapter,
                Ingress {
                    source: identity(),
                    observation,
                },
            )
            .map_err(|_| Fault::State)
    }

    fn cancel(&mut self) -> Result<Vec<Vec<u8>>, Fault> {
        self.record(Observation::PermissionRequest {
            session_id: "fixture_1",
            rpc_id: 7,
        })?;
        self.wave
            .cancel_acp_v1(
                self.key.as_ref().ok_or(Fault::State)?,
                identity(),
                &mut self.adapter,
            )
            .map_err(|_| Fault::State)?
            .into_wire_lines()
            .map_err(|_| Fault::State)
    }

    fn discard_cancel_update(&mut self, bytes: usize) -> Result<(), Fault> {
        let result = self
            .wave
            .observe_acp_cancellation(
                self.key.as_ref().ok_or(Fault::State)?,
                &mut self.adapter,
                Ingress {
                    source: identity(),
                    observation: Observation::Update {
                        session_id: "fixture_1",
                        update: Update::Text { bytes },
                    },
                },
            )
            .map_err(|error| match error {
                jarvis_core::harness_wave::Error::Acp(jarvis_core::acp_v1::Error::Limit) => {
                    Fault::CancelLimit
                }
                _ => Fault::State,
            })?;
        if result != CancelObservation::DiscardedProgress {
            return Err(Fault::State);
        }
        assert_eq!(self.wave.snapshot().reserved, amount());
        Ok(())
    }

    fn cancelled(&mut self, reason: StopReason) -> Result<(), Fault> {
        let result = self
            .wave
            .observe_acp_cancellation(
                self.key.as_ref().ok_or(Fault::State)?,
                &mut self.adapter,
                Ingress {
                    source: identity(),
                    observation: Observation::Result { rpc_id: 2, reason },
                },
            )
            .map_err(|_| Fault::State)?;
        if result != CancelObservation::ReportedCancelled {
            return Err(Fault::State);
        }
        Ok(())
    }
}

fn exchange(
    reader: &mut Reader,
    mut stdin: ChildStdin,
    directory: &Directory,
    runtime: &mut Runtime,
    mode: &str,
) -> Result<(), Fault> {
    let mut sent = 0;
    write_fixed(
        &mut stdin,
        b"{\"jsonrpc\":\"2.0\",\"id\":0,\"method\":\"initialize\",\"params\":{\"protocolVersion\":1,\"clientCapabilities\":{}}}\n",
        &mut sent,
        reader.deadline,
    )?;
    reader.expected(INIT)?;
    let m = &runtime.manifest;
    runtime
        .adapter
        .initialized(identity(), &current(m), 0, 1, false)
        .map_err(|_| Fault::State)?;
    runtime
        .adapter
        .begin_session(identity(), &current(m))
        .map_err(|_| Fault::State)?;
    let path = directory.0.to_str().unwrap();
    let new = format!(
        "{{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"session/new\",\"params\":{{\"cwd\":\"{path}\",\"mcpServers\":[]}}}}\n"
    );
    write_fixed(&mut stdin, new.as_bytes(), &mut sent, reader.deadline)?;
    reader.expected(READY)?;
    runtime.start()?;
    write_fixed(
        &mut stdin,
        b"{\"jsonrpc\":\"2.0\",\"id\":2,\"method\":\"session/prompt\",\"params\":{\"sessionId\":\"fixture_1\",\"prompt\":[{\"type\":\"text\",\"text\":\"fixture\"}]}}\n",
        &mut sent,
        reader.deadline,
    )?;
    // Only two fixed fixture messages are accepted here, not general JSON.
    // Let the existing cumulative reader caps reject otherwise valid updates.
    if matches!(mode, "message_flood" | "total_flood") {
        let bytes = if mode == "message_flood" { 0 } else { 16_384 };
        let expected = TEXT.replace(
            "\"text\":\"fixture\"",
            &format!("\"text\":\"{}\"", "x".repeat(bytes)),
        );
        loop {
            reader.expected(&expected)?;
            runtime.record(Observation::Update {
                session_id: "fixture_1",
                update: Update::Text { bytes },
            })?;
        }
    }
    let first = reader.next()?.ok_or(Fault::EarlyEof)?;
    guard(first.as_bytes()).map_err(|_| Fault::Wire)?;
    match first.as_str() {
        TEXT => {
            runtime.record(Observation::Update {
                session_id: "fixture_1",
                update: Update::Text { bytes: 7 },
            })?;
            reader.expected(DONE)?;
            runtime.record(Observation::Result {
                rpc_id: 2,
                reason: StopReason::EndTurn,
            })?;
        }
        PERMISSION => {
            for reply in runtime.cancel()? {
                write_fixed(&mut stdin, &reply, &mut sent, reader.deadline)?;
            }
            // The only extra wire messages accepted are fixed fixture updates.
            // Keep these below transport caps to exercise the typed cancel cap.
            let (bytes, updates) = match mode {
                "cancel_count_exact" => (0, 64),
                "cancel_count_excess" => (0, 65),
                "cancel_bytes_exact" => (16_384, 16),
                "cancel_bytes_excess" => (16_384, 17),
                _ => (0, 0),
            };
            let expected = TEXT.replace(
                "\"text\":\"fixture\"",
                &format!("\"text\":\"{}\"", "x".repeat(bytes)),
            );
            for _ in 0..updates {
                reader.expected(&expected)?;
                runtime.discard_cancel_update(bytes)?;
            }
            let terminal = reader.next()?.ok_or(Fault::EarlyEof)?;
            guard(terminal.as_bytes()).map_err(|_| Fault::Wire)?;
            let reason = match terminal.as_str() {
                CANCELLED => StopReason::Cancelled,
                DONE => StopReason::EndTurn,
                _ => return Err(Fault::Wire),
            };
            runtime.cancelled(reason)?;
        }
        _ => return Err(Fault::Wire),
    }
    drop(stdin);
    if reader.next()?.is_some() {
        return Err(Fault::Wire);
    }
    Ok(())
}

fn wait_until(child: &mut Child, deadline: Instant) -> Result<ExitStatus, Fault> {
    loop {
        if Instant::now() >= deadline {
            return Err(Fault::Timeout);
        }
        if let Some(status) = child.try_wait().map_err(|_| Fault::Io)? {
            if Instant::now() >= deadline {
                return Err(Fault::Timeout);
            }
            return Ok(status);
        }
        thread::sleep(Duration::from_millis(5));
    }
}

fn run(mode: &'static str, timeout: Duration) -> Result<(), Fault> {
    run_with_capacity(mode, timeout, amount())
}

fn run_with_capacity(mode: &'static str, timeout: Duration, capacity: Amount) -> Result<(), Fault> {
    if !matches!(
        mode,
        "normal"
            | "fragment"
            | "permission"
            | "bad_cancel"
            | "partial"
            | "trailing"
            | "nonzero"
            | "flood"
            | "stderr_flood"
            | "timeout"
            | "eof_alive"
            | "terminal_alive"
            | "early_eof"
            | "bad_init"
            | "init_alive"
            | "bad_session"
            | "session_alive"
            | "missing_executable"
            | "message_flood"
            | "total_flood"
            | "cancel_count_exact"
            | "cancel_count_excess"
            | "cancel_bytes_exact"
            | "cancel_bytes_excess"
    ) {
        return Err(Fault::InvalidMode);
    }
    if timeout.is_zero() {
        return Err(Fault::Timeout);
    }
    let deadline = Instant::now() + timeout;
    let mut runtime = Runtime::new(capacity);
    runtime.reserve()?;
    let directory = Directory::new();
    // The sole alternate executable is a known-absent path inside the
    // fresh fixture directory, used only to test failed spawn cleanup.
    let executable = if mode == "missing_executable" {
        directory.0.join("absent-fixture")
    } else {
        PathBuf::from("/usr/bin/python3")
    };
    if Instant::now() >= deadline {
        runtime.finish_after_exit();
        return Err(Fault::Timeout);
    }
    let child = Command::new(executable)
        .args(["-I", "-S", "-u", "-c", PEER, mode])
        .current_dir(&directory.0)
        .env_clear()
        .env("LC_ALL", "C")
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn();
    let mut owned = match child {
        Ok(child) => Owned(child),
        Err(_) => {
            runtime.finish_after_exit();
            return Err(Fault::Io);
        }
    };
    let stdin = owned.0.stdin.take().unwrap();
    let stdout = owned.0.stdout.take().unwrap();
    let stderr = owned.0.stderr.take().unwrap();
    let (tx, rx) = mpsc::sync_channel(8);
    let copy = tx.clone();
    let out_thread = thread::spawn(move || read_pipe(stdout, true, copy));
    let err_thread = thread::spawn(move || read_pipe(stderr, false, tx));
    let mut reader = Reader {
        rx,
        framing: Decoder::default(),
        queued: Default::default(),
        deadline,
        out: 0,
        err: 0,
        messages: 0,
        eof_out: false,
        eof_err: false,
    };
    let result = exchange(&mut reader, stdin, &directory, &mut runtime, mode).and_then(|()| {
        let status = wait_until(&mut owned.0, deadline)?;
        if status.success() {
            Ok(())
        } else {
            Err(Fault::Nonzero)
        }
    });
    if result.is_err() {
        runtime.wave.stop();
        runtime.adapter.close();
    }
    // Release only after exact direct child wait. The fixture cannot spawn
    // descendants. Unknown token usage is always charged conservatively.
    if owned.0.try_wait().unwrap().is_none() {
        owned.0.kill().unwrap();
    }
    let _status = owned.0.wait().unwrap();
    drop(reader);
    out_thread.join().unwrap();
    err_thread.join().unwrap();
    runtime.finish_after_exit();
    result
}

#[test]
fn actual_native_pipes_typed_lifecycle_and_cancel_reply() {
    for mode in ["normal", "fragment", "permission"] {
        assert_eq!(run(mode, Duration::from_secs(5)), Ok(()), "{mode}");
    }
}

#[test]
fn actual_native_pipes_fail_closed_on_invalid_terminal_or_partial() {
    for (mode, expected) in [
        ("bad_cancel", Fault::State),
        ("partial", Fault::Framing),
        ("trailing", Fault::Wire),
        ("nonzero", Fault::Nonzero),
        ("flood", Fault::Framing),
        ("stderr_flood", Fault::Limit),
    ] {
        assert_eq!(run(mode, Duration::from_secs(5)), Err(expected), "{mode}");
    }
}

#[test]
fn actual_native_pipes_do_not_treat_eof_or_terminal_as_exit() {
    for mode in ["timeout", "eof_alive", "terminal_alive"] {
        assert_eq!(
            run(mode, Duration::from_secs(1)),
            Err(Fault::Timeout),
            "{mode}"
        );
    }
}

#[test]
fn native_preflight_refuses_unknown_mode_and_insufficient_capacity() {
    assert_eq!(
        run("unrecognized", Duration::from_secs(5)),
        Err(Fault::InvalidMode)
    );
    let mut capacity = amount();
    capacity.ram -= 1;
    assert_eq!(
        run_with_capacity("normal", Duration::from_secs(5), capacity),
        Err(Fault::State)
    );
}

#[test]
fn native_pre_prompt_failure_drains_child_and_voids_reservation() {
    for (mode, expected) in [
        ("early_eof", Fault::EarlyEof),
        ("bad_init", Fault::Wire),
        ("bad_session", Fault::Wire),
        ("missing_executable", Fault::Io),
    ] {
        assert_eq!(run(mode, Duration::from_secs(5)), Err(expected), "{mode}");
    }
}

#[test]
fn native_pre_prompt_live_child_is_reaped_on_handshake_failure() {
    for mode in ["init_alive", "session_alive"] {
        assert_eq!(
            run(mode, Duration::from_secs(1)),
            Err(Fault::Timeout),
            "{mode}"
        );
    }
}

#[test]
fn native_valid_update_floods_reach_cumulative_reader_caps() {
    for mode in ["message_flood", "total_flood"] {
        assert_eq!(
            run(mode, Duration::from_secs(5)),
            Err(Fault::Limit),
            "{mode}"
        );
    }
}

#[test]
fn native_expired_deadline_cannot_become_success() {
    assert_eq!(run("normal", Duration::ZERO), Err(Fault::Timeout));
    let directory = Directory::new();
    let mut child = Owned(
        Command::new("/usr/bin/python3")
            .args(["-I", "-S", "-u", "-c", PEER, "normal"])
            .current_dir(&directory.0)
            .env_clear()
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()
            .unwrap(),
    );
    child.0.wait().unwrap();
    assert_eq!(
        wait_until(&mut child.0, Instant::now()),
        Err(Fault::Timeout)
    );
}

#[test]
fn native_cancel_progress_exact_boundaries_and_overflow() {
    for mode in ["cancel_count_exact", "cancel_bytes_exact"] {
        assert_eq!(run(mode, Duration::from_secs(5)), Ok(()), "{mode}");
    }
    for mode in ["cancel_count_excess", "cancel_bytes_excess"] {
        assert_eq!(
            run(mode, Duration::from_secs(5)),
            Err(Fault::CancelLimit),
            "{mode}"
        );
    }
}

#[test]
fn expired_fixed_write_cannot_emit_bytes_or_consume_budget() {
    let mut bytes = Vec::new();
    let mut sent = 0;
    assert_eq!(
        write_fixed(&mut bytes, b"fixture", &mut sent, Instant::now()),
        Err(Fault::Timeout)
    );
    assert!(bytes.is_empty());
    assert_eq!(sent, 0);
}
