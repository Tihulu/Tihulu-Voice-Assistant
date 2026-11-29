# Hybrid Team Builder — general-purpose agent assignments

Owner extension 2026-11-29. General chat, voice and projects, not
science-only. Reuse #539/#660, Privacy, Connections, Compute, Market and
the single Rust runtime/budget/approval broker. This is a design and
pure assignment fixture, not a working GUI or agent executor.

## Definitions, reused rather than copied

Connections: exact model/provider/account/credential reference and route;
remote host alias, verified host key, account, approved SSH configuration.
Compute: target identity, scheduler/allocation (if HPC), resource and
concurrency limits, storage, workspace and site policy.
Agent Workshop > Agents: named role definition with revision, model,
harness, tool capabilities, eligible work types, default target,
workspace/root scope, constraints, replica limit, expected outputs.
Agent Workshop > Teams: primary coordinator, named members, per-member
override of reviewed definition, task-routing table, optional reviewer,
approved fallback, escalation and max active/queued worker budgets.
Preset Builder: links exact team/agent/compute/privacy revisions,
Auto 1 rules only if selected, voice mode independent.
Chat: compact preset/coordinator/team indicator; optional advanced drawer
for run-specific overrides and approval summary. No full configuration
required on every turn. Voice uses same coordinator and team, not a
privileged second runtime. User can ask by name or role; coordinator
suggests a team when useful, otherwise ordinary single-agent chat.

## Team editor and assignments

Simple mode: choose ready template or create named team, select coordinator,
add roles from library, choose each role's model and execution target,
set worker counts, review effective permissions and save. Advanced mode:
per-task routing, explicit member names and fallback, artifact contracts,
scope/roots, resource/deadline/cost limits, acceptance criteria, review
requirements and escalation. Show errors inline before saving or running.
Role name and instructions do not confer any tool permission. Show actual
effective decision and why; cloud planning and local shell are separate.
Team templates are suggestions, not automatic defaults or grants.

Example coding team: cloud coordinator/planner (no shell); eligible local
developer (approved project root); SSH test worker (approved server and
workspace, replica pool); independent reviewer (read-only scope).
Example science team: local coordinator, public literature agent, local
analysis worker, SSH/Slurm simulation workers, independent numerical
reviewer. Other templates: research, documents, supervised system repair.
No hard-coded profession limitation. User can set automatic/manual/locked
routing, pin particular tasks to agents, exclude roles, create custom
roles, assign one model to several distinct agents, change target only
after review. A fallback cannot widen authority or cost without approval.

Routing flow: coordinator creates bounded DAG; tasks have unique ID,
one accountable primary, required work, inputs, outputs, acceptance,
dependencies, budget and reviewer where needed. Eligible agents matched
against exact reviewed definitions and available resources. No eligible
worker -> visible HOLD, not silent model or host fallback. Replicas split
independent parameter ranges/test shards, each with exact job/attempt,
exclusive writable workspace or immutable inputs and separate outputs;
aggregation waits for required evidence. Shared mutable files, duplicate
task claims, uncontrolled loops and conflicting writes refused. Never
treat agent chatter as completion. Independent reviewer gets evidence,
not automatic permission; distinct member alone is not proof of
independence. Retry bounded and only after reconciliation; no blind
resubmit after unknown remote submission. Human approval for publish,
privileged or sensitive actions remains mandatory. Stop, cancel/drain,
hold reservations, recover via existing ledger. User can inspect task
board, role, actual model/host, stage, budget, output and review evidence.

Fixture team_assignment.rs validates bounded member definitions, replica
count, exact target membership, rejects cloud shell placement, checks
one primary per listed task, work eligibility and distinct reviewer
for operate/publish. It does NOT prove complete DAG coverage, independent
reviewer identities, SSH/OS permission, actual resource capacity, artifact
contracts or dispatch. Those require integration with agent_team, exact
session and policy, host_pool and durable task ownership. Current 10 live
local worker cap retained; 1024 proposed items is not simultaneous capacity.
No model selection, access grant, shell, SSH or network effect here.

## Joined plan and routing preflight
See [Coordination architecture](COORDINATION_ARCHITECTURE.md). The new
check_plan joins the existing DAG and assignments to require full task
coverage, consistent model route and target, and per-wave replica bounds.
This is a pure check, not runtime admission or evidence of independent
review, actual capacity or artifact ownership.

## Artifact ownership preflight
The C2 artifact contract reference rejects duplicate logical output slots,
external input overwrite, missing producer edges, wrong schema and stale
accepted receipts. See [Coordination architecture](COORDINATION_ARCHITECTURE.md).
Real filesystem leases and trusted runtime evidence remain open.

## Owner task view
Show waiting dependency, waiting namespace, replica evidence required,
running, draining, reconcile, held, failed, cancelled and accepted from
trusted runtime state. Candidate means preflight eligibility, not execution.
See [Coordination architecture](COORDINATION_ARCHITECTURE.md).

## Anti-slop acceptance

Start with useful templates and editable table, not a mandatory node
graph; optional DAG view derives from actual task state. No giant chat
dashboard, no decorative status/percentages. One owner for every task,
explicit deliverable, evidence, test and failure path; independent review
for risky work. Never multiply agents merely because available. Prefer
one worker for small tasks; parallelize independent work only where
useful. Cost/time/resource ceilings, max delegation depth, termination
and duplicate-work prevention. Actual integrations tested on disposable
workspaces, with malformed events, cancellation, scope drift, wrong
host, data leakage, conflicting writes and partial failure. Validate
TR/EN/DE, keyboard access and voice interrupt vs task cancel.

## Additional upstream research (references only)

- CrewAI https://github.com/crewAIInc/crewAI : role/task separation,
  hierarchical manager, explicit assignment and output criteria; adopt
  concepts, not Python runtime or share_crew telemetry.
- OpenAI Agents SDK https://github.com/openai/openai-agents-python :
  manager-as-tool vs handoff patterns, per-tool review, run lifecycle;
  built-in tracing may export data and guardrails do not cover all tools.
  Never rely on SDK guards as local broker or enable external tracing.
- AutoGen https://github.com/microsoft/autogen : selector group chat,
  explicit termination and cancellation; reference only, verify lifecycle
  and maintenance before any integration. No unbounded roundtable.
- Temporal Rust SDK https://github.com/temporalio/sdk-rust : durable
  event history and workflow/activity separation; optional server-side
  candidate only, not mandatory daemon or replacement for existing ledger.
- Existing Agent Orchestration Setup, CLI-Anything, ACP Rust SDK, MCP
  Rust SDK, OpenHands and others remain in HARNESS_UPSTREAM_ROADMAP.md.
  Prefer ACP stable v1 structured transport, optional CLI-Anything
  application adapters, Workshop UX and exact task/pane lifecycle.
  LangGraph checkpoint patterns remain reference, not duplicate runtime.

New sources reviewed at public documentation level; no installed
dependency or copied upstream code. Exact versions, licenses, maintenance,
telemetry defaults, security and compatibility audit before adoption.
