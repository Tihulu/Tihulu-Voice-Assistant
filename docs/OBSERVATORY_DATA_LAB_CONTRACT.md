# Observatory and Data Lab contract (layer 10) — plan, execute nothing

Status: **first contract unit landed** (`observatory` + 13 tests). The planner
turns a named agency and a stated objective into an ordered operation plan.
It executes nothing, has no network access and exposes no execution verb —
asserted by test — for the same reason the Foundry contract has no runner:
no second execution authority may grow in the product.

## The six stages, in this order

| Stage | What runs it | Owner grant needed |
|---|---|---|
| `query` | the approved catalog source contract (`catalog_sources`) | none — a search path on an owner-registered source |
| `fetch` | the narrow download transport (`transfer_http`) | `owner_target` — the explicit target |
| `parse` | local schema validation of the fetched bytes | none |
| `reduce` | a measurement engine, locally | none |
| `visualize` | a chart from a reduced result | none |
| `evidence` | the owner reads it before it is cited | `owner_review` |

## Rules the planner enforces (all tested)

1. Only the listed agencies (ESA, NASA, ESO, SciX) can be named; an unlisted
   agency is refused as `observatory_unknown_agency` — a wrong archive is
   worse than a stated refusal.
2. The objective must be stated and non-empty
   (`observatory_objective_required`).
3. The stage order is fixed; `owed_grant` names the first owner grant the plan
   still owes (`owner_target` before fetching, `owner_review` before citing),
   and `None` once every stage is done.
4. The plan is bounded plain data (agency, objective, ordered stages with
   grants) with a SHA-256 digest that moves when the objective changes.
5. The public surface contains no run/execute/fetch/search/query/apply verb.
6. The planner cannot mark a stage done: `owed_grant` only reads the stages the
   caller states as completed elsewhere.

## How this connects to what exists

- `catalog_sources` already registers an approved host, kind and filter and
  builds only verifiable cards; the planner's `query` stage is exactly that
  contract.
- `transfer_http` already restricts downloads to approved targets with
  bounded reads; the planner's `fetch` stage names that boundary
  (`owner_target`) instead of bypassing it.
- The stage engines are the measured ones: `temperature_engine`,
  `fits_image`, `orbit_engine` and the Foundry pins for future candidates.

## Deliberately not in this unit

- No archive client, no HTTP call, no notebook kernel. The Data Lab's
  notebook operations attach later to the `parse`/`reduce` stages through the
  MCP boundary, with the read-versus-execute split the roadmap requires.
- Gate G7 (observatory) consumes the plan + grant record as its evidence;
  archive access itself remains an owner permission.