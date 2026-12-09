# Agent Workshop tool contract (layer 12) — discovery grants nothing

Status: **first contract unit landed** (`mcp_registry` + 11 tests). The
registry lists the fixed operations of each tool with their input/output
schemas and their scope. Seeing an operation is discovery and grants nothing:
a call is authorized only by a live owner grant for that operation's scope,
recorded, bounded and revocable. The registry does not call tools and does
not broker grants; its public surface is checked for the absence of
call/invoke/run/execute/connect/grant/approve verbs.

## The three tools this build fixes

| Tool | Transport | Operations (scope) |
|---|---|---|
| `catalog-search` | local | `search_catalog` (read), `describe_source` (read) |
| `manuscript-preview` | local | `preview_measurement` (read), `preview_orbit` (read) |
| `chat-receipts` | local | `list_receipts` (read) |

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

## Deliberately not in this unit

- No MCP/ACP transport code, no agent runtime, no team builder. The Workshop
  UX, the harness lifecycle and the multi-agent coordination attach on top of
  this boundary, in the roadmap's order, each with its own gate.