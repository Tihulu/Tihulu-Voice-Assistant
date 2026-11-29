# Tihulu-Jarvis Coordination Architecture — execution quality, not agent count

Owner follow-up 2026-11-29. General conversation, voice and project work;
science is one domain. Rust-first, AGPL-3.0-only. Extend #539/#660,
AGENT_ORCHESTRATION.md, HYBRID_TEAM_BUILDER.md and HARNESS_UPSTREAM_ROADMAP.md.
Do not create another scheduler, approval broker or budget owner.

## 1. Product behavior

Chat stays compact: preset, coordinator, team badge, microphone, send/stop.
Default simple conversation does not spawn agents. For complex requests,
coordinator proposes a brief outcome-oriented plan and estimated budget;
Automatic / Manual / Locked routing choices belong to the saved preset.
Automatic chooses the minimum sufficient eligible team; Manual allows
member selection, Locked preserves owner-specified task routing.
Advanced drawer shows task board, actual model/host, waiting reason,
artifact/evidence, cost, approval and cancel state. Voice and text are
the same session; stopping TTS is not cancellation of jobs. No routine
confirmation for read-only planning within scope; exact effect and
disclosure approvals remain mandatory. User can revise goals or pause,
but changing plan/preset/host cannot inherit old grants.

## 2. One source of truth

Use existing modules: agent_team DAG, team_assignment routing, chat
selection/preset, harness/ACP transport, host_pool and budget, session,
approval broker, privacy projection and existing native SQLite owner.
Connect these, rather than stack competing frameworks.
Coordinator is a replaceable model, not the authority. It proposes.
Rust runtime validates/adopts exact revisions, queues eligible work,
reserves, dispatches approved effects and records trusted observations.
Only runtime owns canonical state; UI reads projections; other agents
cannot edit task status, budgets or grants. No second truth in tmux,
external harness memory, chat text or remote scheduler. Remote scheduler
observations are reconciled against local owned job identity.

## 3. Work package contract

For each task: immutable task ID + plan revision, user objective and
deliverable, primary member and optional reviewer, exact agent/model/
harness/connection revision, execution target, input artifact hashes and
schemas, writable output namespace, dependencies, acceptance checks,
allowed operations and scope, resource/time/cost ceiling, attempt limit.
Resolve role/skill compatibility against a trusted definition; role
names alone are not permissions. User-defined roles remain allowed.
Plan admission checks every task has exactly one primary, no duplicate
or cyclic dependencies, model route and target consistent, replica
limits, no missing dependencies, and explicit output ownership.
Current joined fixture checks exact task coverage, matching model route,
matching execution target (local target supplied by member), nonempty
placement for operation/compute and per-wave member replica count.
It conservatively refuses overbooked waves; production can split waves
under existing ledger. Role-definition digest/actual model binding,
reviewer capacity, artifact/effect conflict checking, exact cost and
durable lifecycle still require real integration. No readiness claim.

### Artifact contracts — C2 initial reference
The Rust artifact_contract module joins the DAG and assignment preflight
with exact role/work and primary/reviewer definition/model pins, unique
logical output slots, immutable external inputs and explicit producer
edges with matching schemas. Every task needs an acceptance digest and
at least one declared output (a report/receipt is a valid deliverable).
Dependency readiness requires trusted accepted receipts and separately
supplied exact owner attempt identities, matching plan revision,
acceptance, pins and input/output content hashes; no downstream release
on a bare completion claim. This is read-only and does not prove
filesystem isolation, real hashes, independent review, drain or grant.
Plan revision and acceptance digests are trusted opaque labels here,
not computed canonical manifests. Actual durable owner integration,
write leases, authenticated receipts and per-attempt reservation remain
open. Reviewer must have a distinct definition as a conservative
fixture rule; separate context/evidence and real identity still needed.

### Owner-state projection — C2 follow-up
The owner_view reference accepts a complete trusted task snapshot and
accepted receipts. It distinguishes pending, running, draining, unknown,
failed-drained, cancelled-drained, accepted and held. Unknown work retains
its logical exclusive namespace; stopped runs produce no new candidates.
Equal reviewed namespace identities are serialized in the read-only view;
namespace mismatch, duplicate live claims and stale attempts refuse.
Replicated tasks cannot be accepted using one aggregate task receipt;
per-shard ownership, input coverage, output aggregation and evidence
remain required before admission. Candidate is dependency/namespace
eligibility only, never a reservation, launch or approval. Terminal
phases require separately trusted drain evidence. Physical path aliasing,
root nesting, durable owner state, actual budgets and scheduler dispatch
remain open.

### C3 first-wave admission bridge
A restricted Rust fixture joins Checked::owner_view to the existing
HarnessWave/Session reservation path. Only a fresh scoped wave owner,
all-pending task snapshot, local-only policy, exact task primary pin,
reviewed native harness pin, NativeJanQwen/NativeV1 and Chat capability
are admitted. Shell, isolated-work and terminal-observer requests, SSH,
cloud, replicated tasks and unresolved dependencies are excluded.
Existing budget, dispatch, event, deadline, cancellation and settlement
remain authoritative. A measured harness report is not an accepted
artifact. This one-shot bridge deliberately refuses reuse of the same
owner; it is not a durable multi-wave scheduler or authentication of the
model/manifest/scope labels. Actual owner binding and persistence, review,
artifact acceptance, subsequent waves, remote work and live adapters
remain pending. No change to existing generic harness callers.

### C3 local sequential pilot
LocalSequence consumes the checked plan and the existing fresh scoped
HarnessWave. It supports one owned native local chat/proposal task at a
time with no cloud, SSH, shell, publish, compute, replicas or reviewer
workflows. It retains one budget ledger for the whole sequence. Exact
attempt IDs bind dispatch, events, settlement, receipt acceptance and
never-started cleanup; no automatic retry. Prepared and AwaitingReceipt
are distinct views. A measured report releases the worker reservation
but does not unlock dependent tasks until a separately supplied trusted
receipt matches the task, attempt, schema, input/output hashes and
acceptance labels. Stop, unknown measured usage and observed policy drift
block progress. Three regression methods include a two-task sequence,
cumulative token accounting, stale events, cancellation and policy drift.
This is a bounded in-memory synthetic pilot, not durable ownership,
model identity authentication, actual artifact verification or process
exit evidence. Receipt and manifest labels come from a trusted fixture
caller. Real process supervision, policy updates, physical locks,
independent reviewers, shard accounting, parallel admission and restart
recovery remain required. Existing generic harness callers unchanged.

### C3 sequence heartbeat and receipt bounds
The LocalSequence pilot exposes a trusted owner heartbeat using the same
HarnessWave deadline and policy check, including while a worker emits no
events and while artifact receipt review is pending. A deadline, clock or
policy failure stops the sequence. Prepared and dispatched reservations
remain until separately trusted never-started or drained observations.
Receipt acceptance shares the heartbeat and rejects oversized port maps
before staging the candidate snapshot. Four new tests cover quiet worker
expiry, total session deadline during receipt review, prepared-worker
revocation and oversized receipts. The heartbeat is cooperative; the
caller must actually invoke it with a trusted clock and current policy.
No timer thread, live supervisor, persistent owner, actual credential or
process evidence is implemented. Exact #669 rustfmt diagnostics corrected;
new CI required. No generic policy or production changes.

### C3 durable recovery inspection
The existing native v7 BudgetStore now reads capacity, lifetime token
charges, unresolved memory/worker reservations, current policy and
persisted stop in one SQLite transaction. RecoveryView cross-checks
pending claims against the totals and current epoch. The cooperating
BudgetOwner exposes that view under its existing path checks and stop
gate, distinguishing an effective in-memory stop from a persisted stop.
A failed stop write is NOT proof of restart-safe cancellation. Pending
attempt and peer identities survive reopen; a new wrapper cannot adopt
an unresolved session. Observed drain releases memory/workers, never
refunds the lifetime admitted token ceiling. Three native tests cover
reopen and exact cleanup, failed stop persistence and sidecar rejection.
No schema migration or new ledger; no new authority or automatic replay.
This is diagnostic owner-only inspection, not yet durable task/artifact
ownership, authenticated process evidence or integration with LocalSequence.
Real task-to-attempt linkage, owner-approved receipt persistence, restart
reconciliation, and physical isolation remain open.

### C3 exact durable attempt correlation
The shared coordination_label helper encodes a nonzero trusted plan
revision and task number as a bounded ASCII replay label. LocalSequence
uses it instead of a task-only label. The existing native v7 BudgetOwner
can inspect the exact project/session/plan/task/attempt in immutable
replay history, including drained claims, their original policy, peer
identities and charged ceilings. Scope, label or attempt disagreement
is rejected; unresolved records must match the current policy epoch.
A missing record is not permission to launch; a drained record is not
accepted artifact evidence. Existing immutable label replay protection
remains in force. The native tests use the existing synthetic ACP
GuardedWave admission path with a trusted caller-supplied label.
The native Jan/Qwen LocalSequence is NOT yet wired to this durable
transport path. The revision is an opaque reviewed digest, not a
canonical plan manifest or authentication; a caller can construct a
label. Actual durable plan/task/receipt admission, owner authentication,
process cleanup, retries and live model execution remain open.
No migration, additional database or privilege expansion.

### C3 checked ACP root admission
A restricted bridge validates a checked single-replica local root task
against its primary member/model labels and reviewed OpenCode ACP v1
manifest pin. Only Chat, Stream, Cancel and Propose are permitted in
the manifest and current allowlist; no dependent task, reviewer,
shell, history, isolated work, compute/operate/publish or cloud path.
The existing BudgetOwner/GuardedWave path generates the shared replay
label from the checked revision/task and commits its existing SQLite
budget, policy and transport claim before returning synthetic keys.
The existing generic admission API remains available to its trusted
fixture callers; this bridge is not an independent security boundary.
Two native tests exercise admission, reopen, duplicate refusal and
negative preflight cases. No actual ACP process or model, artifact
receipt, durable task dependency release, authenticated plan identity,
OS confinement or automatic restart is implemented. No schema change
or new scheduler. Fresh CI required.

### C3 sequential durable ACP pilot
CoordinationPilot owns one existing GuardedWave and immutable checked plan,
with reviewed per-task pins, one active synthetic ACP v1 attempt, and
in-memory accepted receipts. It reuses the existing durable budget owner,
typed ACP handshake/events, exact identity settlement and finish. A
successor requires a measured report, durable drain and separate receipt
validation against the checked dependency graph and original inputs.
Stop, policy drift, wrong identity, missing dependency and invalid
receipt do not unlock the next task. Admission still restricts work to
single-replica local OpenCode ACP v1 chat/proposal tasks without reviewers,
shell, remote or cloud. Fresh pilots refuse any prior coordination label
for that revision/session, including drained history. This is a
conservative HOLD, not resume or durable receipt restoration.
Three native regression methods exercise two dependent typed ACP tasks,
exact input matching, cumulative measured versus lifetime charged tokens,
reopen hold, owner stop and never-started cleanup. No live process, real
file verification, persistent receipt or OS isolation is supplied.
Generic trusted fixture entry points remain unchanged; the pilot is not
an independent security boundary. Fresh CI required.

## 4. Execution and completion

Proposed -> validated -> waiting dependency/approval/resource -> ready
-> owned attempt -> running -> reported outcome -> draining/reconcile
-> evidence validation/review -> accepted or failed/held/cancelled.
UI may group states, never imply success from text or terminal exit alone.
Exact attempts and monotonic event sequence; stale/duplicate events cannot
mutate a new attempt. Bind evidence to plan revision, input and output
hash, tool/engine version, test result and trusted process/job evidence.
A downstream task needs verified accepted artifacts, not a dependency
agent's claim. For software: isolated branch/worktree, disjoint write
leases, exact diff and tests, no automatic merge. For documents: schema,
content checks and rendered output; for science: units, provenance,
uncertainty, conservation/convergence/reference checks as appropriate.
For system operations: preflight, bounded approved command, observation
and reversible plan when feasible. User approves publication, privilege
and disclosure separately. Review member distinct from primary is
necessary but not proof of independence; reviewers must not simply
rubber-stamp a primary's summary. Verify with artifacts and separate
checks; human review for high-impact actions.

## 5. Quality-aware routing and useful parallelism

Select based on exact available capability, permission, input locality,
validated task-quality history, measured latency/memory and estimated
cost. Do not route using model prestige, self-reported confidence or
invented benchmarks. Treat unknown evidence as unknown. Prefer local
for sensitive or simple tasks; cloud only when approved and useful.
Model location independent of execution location. Auto 1's six-path
shell matrix and minimization unchanged and opt-in only; never raw
terminal egress or cloud shell. Other presets unaffected.
Use specialist only for verifiable advantage; independent tasks can
run concurrently, use serial work for shared mutable state. Reuse
completed verified artifacts if full relevant input/config/tool identity
matches; no unsafe result cache of side effects or across privacy scopes.
Replicas mean different shards/parameters or explicitly justified
independent review, not duplicate entire task. Each replica has unique
input slice, attempt, output namespace and resource reservation;
aggregate according to declared coverage/partial-result policy.
No arbitrary agent-to-agent spawn cascade. Existing 10 concurrent local
worker ceiling stays; proposed 1024 items not live worker capacity.
Remote host and Slurm allocation enforce independent caps. Queue when
capacity insufficient, never silently buy more tokens/nodes.
Measure actual usage against run budget including retries, reviewers,
summaries and cloud responses; stop or ask before exceeding. Reserve
before execution; unknown job still holds relevant resources.

## 6. Failure and recovery

Classify transient transport, invalid plan, denied approval, missing
capability, failed validation, resource exhaustion and unknown effect.
Retry only bounded, known safe/idempotent operations within remaining
budget; unknown submit or external effect must reconcile, never replay.
Cancellation stops new dispatch, revokes grants, drains owned processes/
remote jobs and retains reservation until verified; terminal report is
not drain proof. A failed task blocks only descendants where safe;
independent jobs can finish within scope. Recovery reconstructs exact
durable owned attempts and artifacts, not replay model messages.
Checkpoint plan, verified task state, event cursor and artifact manifest
through existing storage owner; no hidden chain-of-thought. On disk
disconnect, policy drift, changed host key or missing provider, hold,
do not silently redirect. Coordinator failure preserves verified work;
new coordinator only on reviewed compatible revision. Fallback cannot
widen privileges, transfer, cost or host scope.

## 7. Quality/economy benchmark and anti-slop release gates

Compare the same user task, inputs, tools, model budget and acceptance
criteria against single-agent baseline, repeated trials; report uncertainty
and failures, not cherry-picked demos. Metrics: accepted task fraction,
defects/rework, elapsed, total tokens/cost, peak RAM/VRAM, measured energy
where available, duplicate work, user approval interruptions, privacy
violations, recovery, time to first useful result. Do not assert multi-agent
advantage without results; no arbitrary invented percentage. Prefer single
agent if team overhead exceeds value. Require hard safety invariants with
zero known violations in reviewed test corpus; this is not proof of
absence of all flaws. Benchmark thresholds approved before measurement.

Scenarios:
A normal voice/text question: no worker, minimal latency.
B local coding: two independent patches/tests, conflict detection and
exact evidence, reviewer catches seeded defect.
C cloud coordinator + local repair: Auto 1 shell Ask and sanitized
typed context, no raw IP/USB/secret leakage; decline path tested.
D SSH/HPC ensemble: disjoint shards, bounded budget, partial failure,
lost submit response, disconnect/reconnect, cancel and reconcile.
E document/research: source provenance, contradictory evidence, no
duplicate work; output validation and minimal specialist use.
F restart, disk full/unplug, policy revocation, stale response and
malformed adapter events: fail closed and durable recovery.
G user experience: narrow window, keyboard and voice flow, one-time
team definition reused, readable errors, no giant permanent dashboard.
H compare single vs team on representative small/medium/large workloads;
reject unnecessary orchestration when not measurably helpful.

## 8. Build order (separate from original 35 gates)

C0 review contracts and known gaps; C1 connect existing DAG and assignment
checks (initial pure check_plan); C2 bind exact role/capability and artifact
contracts, effect/conflict leases and durable owner; C3 deterministic
dispatch/attempt/approval and budget integration with synthetic adapters;
C4 real disposable local Jan/Qwen + one structured ACP adapter, cancellation
and evidence; C5 verified Auto 1 alias vault and cloud egress, then approved
SSH/Slurm isolated pilot, failure reconciliation; C6 native compact chat,
Team Builder and voice, test actual owner workflows; C7 measured quality/
cost benchmarks, independent adversarial/physical acceptance and optional
release promotion. Gate order may parallelize independent tests, not
bypass prerequisites. No new feature waves until current end-to-end slice
proves useful; do not grow a catalog to simulate implementation progress.

Harness choices already recorded: Agent Orchestration Setup for Workshop
UX/session patterns; ACP stable v1/Rust SDK structured transport first;
CLI-Anything optional app adapter; OpenCode and native local path; MCP
tools separate; Pi, Codex, Claude, OpenHands optional after review;
CrewAI, LangGraph, Temporal and Agents SDK conceptual references, not
additional schedulers. No new external code used in this checkpoint.

## Agent client full-snapshot reference (A2 initial)
Rust agent_ui_view consumes existing TaskView map, not a second runtime owner. Exact scope/audience/policy and sequence, full snapshot only, bounded task count; revoke/disconnect clears visible data and reconnect requires newer snapshot. No client mutation or tool approval. Actual authenticated transport, AG-UI mapping and native GUI remain HOLD; see AGENT_PLATFORM_COLIBRI_STUDY.md.

Client snapshot replay floor: `ClientView::with_owner_floor` restores a trusted exact-scope floor and `watermark` exposes the monotonic value to the owner. New instances refuse snapshots at or below that floor, including exhausted u64 sequences. Persistent/authenticated owner storage and scope revocation across recreation not implemented; no execution authority.
