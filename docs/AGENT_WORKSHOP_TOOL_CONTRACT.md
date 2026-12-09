# Agent Workshop tool contract (layer 12) — discovery grants nothing

Status: **first contract unit landed** (`mcp_registry` + 11 tests). The
registry lists the fixed operations of each tool with their input/output
schemas and their scope. Seeing an operation is discovery and grants nothing:
a call is authorized only by a live owner grant for that operation's scope,
recorded, bounded and revocable. The registry does not call tools and does
not broker grants; its public surface is checked for the absence of
call/invoke/run/execute/connect/grant/approve verbs.

## The tools this build fixes

| Tool | Transport | Operations (scope) |
|---|---|---|
| `catalog-search` | local | `search_catalog` (read), `describe_source` (read) |
| `manuscript-preview` | local | `preview_measurement` (read), `preview_orbit` (read) |
| `chat-receipts` | local | `list_receipts` (read) |
| `yardmaster` | remote | 16 operations, all `read` except `kill_port` (`process`) |

### The yardmaster entry (measured, 9 December 2026)

The owner offered `erkamyaman/yardmaster-erkam`, a fork of
`bartan34/yardmaster` — "mission control for the AI coding agents on your
machine": a Rust tray app, a `--json` CLI and a 16-tool MCP server, MIT
licensed, local-only, no telemetry. The pinned clone is
`77d603269a0c00348175cdb11e7c9093cc0ef783`; the registry's `source()`
accessor records upstream, license and pin, and refuses a tool whose record
is missing — the acceptance rule enforced by code.

The 16 operations were read from `crates/mcp/src/lib.rs` `#[tool(name = ...)]`
blocks, not from the README: `list_ports`, `whois`, `get_free_port`,
`wait_for_port`, `my_footprint`, `get_usage`, `get_limits`, `get_config`,
`audit_session`, `check_secrets`, `check_rules`, `check_skills`, `doctor`,
`disk_footprint`, `search_history` (read) and `kill_port` (process).

`kill_port` carries the new `process` scope — a stop action is not a read and
not a shell command, so it has its own live grant. Its own safety engine
(protected processes, identity re-check, SIGTERM then verify) stays in the
upstream tool; our contract only records that the grant is per-operation.

Transport is not an authorization shortcut: a local tool's read scope is
granted, bounded and revocable like any other — never implied by locality,
by discovery, or by the tool being part of this build.

## Rules the registry enforces (all tested)

1. Tools appear by an explicit entry in the registry, never by import
   scanning or discovery.
2. An unknown tool or operation is refused by name
   (`mcp_unknown_tool` / `mcp_unknown_operation`).
3. `authorized(...)` requires (a) the operation's scope in the granted set,
   (b) a live approval string. An empty approval is refused, not assumed
   (`mcp_approval_required`); an unheld scope is refused
   (`mcp_scope_not_granted`).
4. The grant set itself is validated: an unknown scope or a malformed set is
   refused (`mcp_unknown_scope` / `mcp_grant_set_required`).
5. Each tool carries a SHA-256 digest over its fixed operation table; adding,
   removing or re-scoping an operation moves the digest.

## How this connects to what exists

- The scopes match the operating model the product already separates: model
  placement, computer control, and what may leave for a cloud provider are
  three different settings; a tool's `read` scope is still an explicit grant.
- `catalog-search` operations are the `catalog_sources` contract the
  Observatory plan already uses; `manuscript-preview` operations are the
  read-only Paper Studio proposals.
- A future remote tool (ACP/MCP server, deepseek harness, an HPC job runner)
  registers here with its own operations and scopes before any adapter is
  written; the adapter then authorizes per operation, never per connection.

## Where yardmaster plugs into this product

- **Layer 12 (workshop):** the "Now" view it already renders — live agent
  sessions, project, worktree, processes and ports — is exactly what the
  workshop needs before it assigns a task to an agent team.
- **Resources and budgets:** `get_usage` / `get_limits` are a truth source for
  per-project token budgets and plan limits, complementing this process's own
  `usage` measurement.
- **Privacy and hygiene:** `check_secrets` (masked findings, value never
  leaves the scanner) fits the chat-attachment and transcript paths, where the
  project already forbids copying credentials.
- **History:** `search_history` covers sessions across agents (Claude Code,
  Codex, OpenCode, Gemini CLI…) — the task record and the local search can
  cite it without owning another storage format.
- **Reclaim semantics:** its Trash-not-delete, dry-run-first discipline is the
  same lifecycle rule the Market's file management already implements.

## Deliberately not in this unit

- No MCP/ACP transport code, no agent runtime, no team builder. The Workshop
  UX, the harness lifecycle and the multi-agent coordination attach on top of
  this boundary, in the roadmap's order, each with its own gate.