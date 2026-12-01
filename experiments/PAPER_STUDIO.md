# Paper Studio — LaTeX authoring and research-to-paper

Owner request 2026-11-29. General Workspaces and Science & Research share
one optional Paper Studio, not a separate assistant or permission system.
Create paper from selected workspace results, open existing TeX project,
or start from a template. Existing local assets first; no bundled giant
TeX distribution. Experimental only; no real compiler or provider effect.

## Native workflow and assistant
Resizable file tree, syntax-highlighted source editor with undo/redo,
search, completion, diagnostics and keyboard navigation; PDF preview
with zoom, page navigation and later SyncTeX where supported. Recompile
and cancel are explicit actions. Show source revision, last successful
PDF revision, compiling, stale, failed, missing package and stopped/draining
states. Keep last successful PDF labeled stale after edits or errors.
Optional auto compile is opt-in and bounded; never endless retries.
Side chat, bottom drawer or small detachable assistant window can target
selection, current file or explicitly selected project files. Local LLM
by default; cloud disclosure separately reviewed. User may write manually.
Model proposes source diff, explanations, equations or citation repairs;
show before/after and accept/reject/undo each change; never overwrite a
newer source revision. Multi-file changes need atomic reviewed transaction.
Keep editor independent of model availability. Settings/install discussions
follow mandatory itemized final approval. Regular editing does not grant
shell, install, network or publishing permissions.

## Research evidence and templates
Select accepted task artifacts and datasets, exact versions, parameters,
units, uncertainty, convergence, methods and sources. Draft title,
abstract, introduction, methods, results, discussion, limitations,
conclusion, acknowledgements and references. Missing evidence marked
TODO; do not invent results, references, authorship or peer review.
Bibliography manager imports verified DOI/bibcode/BibTeX metadata from
authorized sources, supports duplicate and missing-key diagnostics;
citations are checked against actual source and claim, not just syntax.
Figures/tables link exact accepted artifact revision, captions and units;
data/code availability statement and reproducibility manifest separate
from optional raw data export. Never send private data to publishers
or providers automatically. Support general articles, reports, theses,
AASTeX, A&A, MNRAS, IEEE and REVTeX as candidate on-demand templates,
after official version/license and real compile compatibility review.

### Previewing a selected result in an existing TeX file

The experimental Rust core's `paper_studio::preview_evidence` checks two
accepted task receipts from one reviewed plan. The result task consumed
the selected data and produced the selected view. The writer consumed
that exact view and the original TeX file and produced a complete proposed
replacement. This single-result path requires one writer input produced by
another task. A manuscript base is an external input in the plan. The data
identity describes the result task's direct input. An earlier observation
behind a derived view needs its own provenance chain. The caller captures
the plan, tasks, attempts, port identities
and content digests when the selection and proposal are made. A later
result with the same view bytes still has a different output port.

On each preview, the existing owner supplies current task rows, receipts,
the target manuscript and an independently policy-checked display projection
for this session, document and preview. It owns port meanings, scope, byte
verification and scientific review. An expired permission, changed manuscript
or mismatched receipt holds the preview. The returned manifest describes one
proposed TeX change. The native picker, byte-level diff and approval to save
are separate integration work. The preview leaves the manuscript and
bibliography intact.

`LocalSequence::preview_paper_edit` supplies the checked plan, rows and
receipts from the sequence that accepted the work. On each open or refresh,
the runtime owner supplies its clock and policy to the existing heartbeat,
the current manuscript, and a separately authorized display projection. A
measured and drained task awaiting its receipt cannot supply the preview.
The owner must match the project, session and policy generation. Stop and
deadline expiry still take effect; previewing adds no task, charge or edit.
This pilot keeps accepted receipts in memory. It neither recovers them
across restart nor admits the desktop CSV engine as a compute worker.

For the [native temperature table](https://github.com/Tihulu/Tihulu-Voice-Assistant/pull/719),
the recolor operation reads its immediate parent's temperature series and
renders a new SVG. The table writer reads those selected measurements,
checked against the normalized CSV, and the current TeX source. It does
not parse the SVG to recover measurements. A reviewed input must therefore
identify the producing task and the measured data the writer consumed;
an SVG digest alone cannot establish that handoff. Keep the root input
CSV digest separate from the direct parent of a recolor. Native result
IDs do not establish which runtime attempt was admitted.

The desktop analysis controller now captures the normalized CSV bytes at
publication. A recolor shares that immutable measurement output with its
parent; its view and producing task remain distinct. The review dialog shows
the root measurement view and the immediate recolor parent. Paper Studio pins
the selected publication, checks its live read access, and takes the TeX cells
from its CSV. Each pair must match the measured values, including the sign of
zero. The proposed source stays in memory. This path does not issue Rust
receipts or give permission to change the manuscript.

For a selected CSV or a recolor, the desktop now assigns the producer's job
ID before placing the work on a thread. The reservation binds the reviewed
file identity or digest, or the exact parent publication, along with the
requested language and color. The worker must claim that same reservation
and recheck the grant before opening the input or rendering. Cancelling a
queued job makes it unusable; a worker that already started must finish
cleanup before a new one can take its slot. The result carries the original
job ID. This is a desktop job identity, not a Rust acceptance record.

## Citation Assistant — individual review and style control
Scan the selected manuscript revision for potentially unsupported claims,
methods/software/data acknowledgements, numerical assertions, unresolved
citation keys, incomplete bibliography and possible duplicate references.
Mark candidates, not automatic errors: original results, common knowledge,
and author interpretation may need different treatment. Offer manual
selection and whole-document scan, with coverage and unknowns reported.
Use existing approved literature connectors (Crossref DOI/bibliographic
metadata, NASA ADS/SciX for astronomy, OpenAlex, arXiv and local Zotero
library as eligible adapters). Prefer existing references before online
search. Query only approved minimized terms; never upload an unpublished
manuscript or private data without explicit disclosure review. Show
provider, retrieval date, stable DOI/bibcode or other identifier, title,
authors, year, source version, corrections/retractions where available,
access limits, and actual relevant passage/page or abstract. Distinguish
metadata match, abstract reviewed, full text reviewed, and contradictory
evidence. Abstract alone may be inadequate for a precise claim; do not
infer unseen content. No invented identifiers, author lists or quotes.
No automatic source substitution or forced citation count.

Citations panel shows each marked sentence, proposed source(s), reason,
evidence and limitations, and Accept (tick), Reject (cross), Later,
Open source, and Choose alternative. Allow keyboard review and undo.
Reject is scoped to claim/source/revision, not a global source blacklist;
do not repeat unchanged rejected suggestions without explicit rescan.
Unanswered remains pending; explicit Later lets the reviewed subset
proceed. No insertion until user has selected items and reviewed exact
source + bibliography diff. Approved changes must be atomic through
existing manuscript owner; preserve manual edits, keys and other files.
If text or evidence changes, re-review; no stale offset writes.
Keep rejection/defer history local; no learning/egress by default.
A checked metadata record alone cannot be accepted by the initial
insertion fixture; contrary evidence is shown separately for discussion.

Style selector: APA 7, IEEE, Harvard variants, Vancouver, Chicago,
astronomy/journal-native styles and approved custom CSL or publisher
templates. Stable bibliographic identity and cite keys independent of
style; use the selected template's BibTeX/natbib, BibLaTeX/Biber or
reviewed CSL-compatible engine. Do not assume arbitrary CSL maps to
BibTeX or that all journal styles are interchangeable. Preview rendered
in-text and bibliography formatting, pin exact style and toolchain,
validate journal requirements, preserve existing citations, recompile.
Export .bib and source; optional RIS/CSL JSON later. Style changes do not
search for replacement sources; pending review must bind current style.
No silent package installs, external transfers or arbitrary style code.

Initial citation_review.rs fixture validates bounded per-claim anchors,
trusted work/metadata/passage digests, pinned style, unique suggestion
IDs and consistent citation keys across repeated works; returns only
explicitly accepted abstract/full-text-reviewed candidates with exact
manuscript/review match. Reject/defer do not insert. Four regression
methods. No actual search, evidence validation, byte/UTF-8 offset check,
existing bibliography parsing, persistent decisions, rendering, atomic
edit or authenticated approval yet. Trusted observations are not proof.
Track within P3, with P4 GUI and P6 acceptance; no new stage count.

## Compile and export
Reuse existing installed TeX Live/latexmk with reviewed fixed invocation
or optional Tectonic with exact toolchain and cached bundle. PDFLaTeX,
XeLaTeX and LuaLaTeX candidates; compatibility matrix required.
TeX and package configuration are untrusted code. Disable shell escape,
project latexmkrc and arbitrary hooks; Tectonic untrusted mode and
only-cached compilation are additional defenses, not a sandbox.
No general shell, no network, no inherited secrets or home reads.
Actual OS sandbox must isolate read-only selected source and reviewed
toolchain/cache, writable private scratch/output, no unrelated roots,
bounded CPU/RAM/time/processes/files/output, cancel and verified drain.
Package acquisition separate Market transaction with reviewed source,
license, size and explicit consent; no invisible network during compile.
Use existing task/budget/approval owner. Compile binds immutable source
manifest, entry file, exact toolchain/bundle/config and attempt. Ignore
late results or stale policies; keep previous PDF and show diagnostics.
PDF preview validates output and uses sandboxed renderer, no automatic
external link/embedded action. Export selected current successful PDF,
single .tex when self-contained, full LaTeX ZIP with all approved
source files, .bib, figures and reproducibility manifest. Clearly label
older PDF if explicitly exporting it; no success on stale output.
Never export secrets, unrelated files, symlinks or build scratch.
Manual output path review, conflict handling and no silent overwrite.

## Optional Overleaf
Independent local editor remains fully useful without an account.
Overleaf official Git integration is premium for cloud projects and
available in Server Pro where enabled. Use official project Git URL,
existing scoped credential vault, explicit pull/push review, exact
remote/base/head, conflicts in local staging and no force push.
Never use scraped cookies, unofficial private API or automatic upload.
Private manuscript transfer needs separate consent. Free/manual route:
export LaTeX project ZIP and upload using Overleaf UI; import downloaded
source ZIP after strict archive/file validation. PDF can be downloaded
separately. No claim of realtime collaboration or actual connector yet.

## P0-P6 roadmap
P0 bounded typed revision/edit/build/report contract: paper_studio.rs.
P1 real text project owner, history, selection diffs and provenance.
P2 isolated real compile adapter, diagnostics, PDF validation and
failure/cancel/recovery tests.
P3 research-to-paper evidence assembly, bibliography and templates.
P4 native editor/PDF/assistant UX and safe exports.
P5 optional Overleaf official Git/manual ZIP interoperability.
P6 independent security, scientific integrity and physical acceptance.

P0 supports a single existing .tex/.bib file replacement preview and
bounded ASCII logical file paths, case/file-directory collision refusal,
exact source/attempt/toolchain/policy match and successful drained report
before a current PDF digest may be returned. Four pure regression tests.
Opaque caller digests and boolean reports are not verified file bytes,
actual sandbox/exit evidence, consent or output validation. No live
compiler, file mutation, export, editor or Overleaf connection.
Main owns projection and action intent contract, GUI-UX #667 owns
presentation; pin exact revision and do not overlap shared edits.
Original #79 gates unchanged.

## Official references reviewed
- https://docs.overleaf.com/integrations-and-add-ons/git-integration-and-github-synchronization/git-integration
- https://docs.overleaf.com/managing-projects-and-files/downloading-a-project
- https://tectonic-typesetting.github.io/book/latest/v2cli/compile.html
- https://www.ctan.org/pkg/latexmk/

## Inline citation overlay — owner request
Native source and PDF views should highlight the exact reviewed claim with miniature Accept/Reject/Later controls and details icon. One shared decision set with list panel, not independent state. Details popover shows trusted title/authors/year/source/DOI or approved paper link, relevant attributed excerpt, evidence status and limits. Unknown metadata shown unknown; no fake links or quotes. PDF mapping must bind exact successful build, document/revision, page and verified source range/geometry; stale PDF, ambiguous mapping, drift, revoked display or unverified link means hide/hold or source-only fallback, never guess position. Overlay is UI-only, never persisted into exported PDF unless separately requested. Decision changes do not edit source; exact diff and final review remain separate. Core projection/intent ownership MAIN, rendering GUI-UX #667. Mockup content is illustrative, not verified literature. Actual overlay projection, SyncTeX/geometry, link authorization and native implementation HOLD.
