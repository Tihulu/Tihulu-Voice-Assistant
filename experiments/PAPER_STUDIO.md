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
