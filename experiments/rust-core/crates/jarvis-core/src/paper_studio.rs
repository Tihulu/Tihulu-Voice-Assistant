// SPDX-License-Identifier: AGPL-3.0-only
//! Pure revision and artifact matching. No TeX execution, IO or grants.
//! All digest identities require independent trusted content verification.

use crate::artifact_contract::{Artifact, Checked, OwnerRow, Receipt};
use std::collections::BTreeMap;

pub type Digest = [u8; 32];

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Engine {
    Tectonic,
    PdfLatex,
    XeLatex,
    LuaLatex,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Manuscript {
    pub project: Digest,
    pub revision: Digest,
    pub files: BTreeMap<String, Digest>,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error {
    Invalid,
    Drift,
    Held,
}

fn path_valid(path: &str) -> bool {
    !path.is_empty()
        && path.len() <= 240
        && path.split('/').all(|part| {
            !part.is_empty()
                && part != "."
                && part != ".."
                && !part.starts_with('.')
                && part
                    .bytes()
                    .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'-' | b'_' | b'.'))
        })
}

impl Manuscript {
    pub fn validate(&self) -> Result<(), Error> {
        if [self.project, self.revision].contains(&[0; 32])
            || self.files.is_empty()
            || self.files.len() > 256
            || self
                .files
                .iter()
                .any(|(path, digest)| !path_valid(path) || *digest == [0; 32])
        {
            return Err(Error::Invalid);
        }
        // Disallow ambiguous case collisions and file/directory collisions.
        let paths: Vec<_> = self.files.keys().map(|p| p.to_ascii_lowercase()).collect();
        for (i, path) in paths.iter().enumerate() {
            for other in &paths[i + 1..] {
                if path == other
                    || other.starts_with(&format!("{path}/"))
                    || path.starts_with(&format!("{other}/"))
                {
                    return Err(Error::Invalid);
                }
            }
        }
        Ok(())
    }
}

/// Restricted edit proposal: replace one existing TeX/BibTeX source.
/// Previewing an edit never mutates the original manuscript.
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Edit {
    pub project: Digest,
    pub base: Digest,
    pub next: Digest,
    pub path: String,
    pub before: Digest,
    pub after: Digest,
}

pub fn preview_edit(current: &Manuscript, edit: &Edit) -> Result<Manuscript, Error> {
    current.validate()?;
    if edit.project != current.project
        || edit.base != current.revision
        || current.files.get(&edit.path) != Some(&edit.before)
    {
        return Err(Error::Drift);
    }
    if !path_valid(&edit.path)
        || !(edit.path.ends_with(".tex") || edit.path.ends_with(".bib"))
        || [edit.next, edit.after].contains(&[0; 32])
        || edit.next == edit.base
        || edit.before == edit.after
    {
        return Err(Error::Invalid);
    }
    let mut next = current.clone();
    next.revision = edit.next;
    next.files.insert(edit.path.clone(), edit.after);
    Ok(next)
}

/// Identities captured when a user selects a particular result view. Slots
/// distinguish artifacts even when two accepted outputs have identical bytes.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct SelectedView {
    pub plan: Digest,
    pub task: u16,
    pub attempt: Digest,
    pub source_slot: Digest,
    pub source: Artifact,
    pub view_slot: Digest,
    pub view: Artifact,
}

/// The writer consumed the selected view and the original TeX file and
/// produced the staged replacement. The trusted owner's reviewed manifest
/// supplies the port meanings, scope, and independently verified digests.
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct EvidenceEdit {
    pub session: Digest,
    pub document: Digest,
    pub preview_id: Digest,
    pub policy_generation: u64,
    pub selected: SelectedView,
    pub writer_task: u16,
    pub writer_attempt: Digest,
    pub base_slot: Digest,
    pub replacement_slot: Digest,
    pub edit: Edit,
}

/// Recheck both sides whenever the preview is opened or refreshed. The
/// current owner supplies a scoped, displayable preview or None after
/// revocation. This function cannot evaluate display policy, verify file
/// bytes, apply the returned manifest, or authorize an edit.
pub fn preview_evidence(
    reviewed: &EvidenceEdit,
    displayable: Option<&EvidenceEdit>,
    current: &Manuscript,
    plan: &Checked,
    rows: &[OwnerRow],
    receipts: &[Receipt],
) -> Result<Manuscript, Error> {
    if displayable != Some(reviewed) {
        return Err(Error::Held);
    }
    let selected = reviewed.selected;
    if [reviewed.session, reviewed.document, reviewed.preview_id].contains(&[0; 32])
        || reviewed.policy_generation == 0
        || reviewed.writer_task == selected.task
        || reviewed.base_slot == selected.view_slot
        || !reviewed.edit.path.ends_with(".tex")
    {
        return Err(Error::Invalid);
    }
    // owner_view validates *all* accepted attempts, declared inputs, output
    // schemas and dependencies. A model-supplied receipt alone is insufficient.
    plan.owner_view(selected.plan, false, rows, receipts)
        .map_err(|_| Error::Held)?;
    let result = receipts
        .iter()
        .find(|r| r.task == selected.task && r.attempt == selected.attempt)
        .ok_or(Error::Held)?;
    let writer = receipts
        .iter()
        .find(|r| r.task == reviewed.writer_task && r.attempt == reviewed.writer_attempt)
        .ok_or(Error::Held)?;
    let contract = plan.contract(reviewed.writer_task).ok_or(Error::Held)?;
    let mut produced_inputs = contract.inputs.iter().filter(|i| i.producer.is_some());
    let evidence = produced_inputs.next().ok_or(Error::Held)?;
    if produced_inputs.next().is_some()
        || evidence.producer != Some(selected.task)
        || evidence.port.slot != selected.view_slot
        || !contract
            .inputs
            .iter()
            .any(|i| i.producer.is_none() && i.port.slot == reviewed.base_slot)
    {
        return Err(Error::Drift);
    }
    if result.inputs.get(&selected.source_slot) != Some(&selected.source)
        || result.outputs.get(&selected.view_slot) != Some(&selected.view)
        || writer.inputs.get(&selected.view_slot) != Some(&selected.view)
        || writer.inputs.get(&reviewed.base_slot).map(|a| a.content) != Some(reviewed.edit.before)
        || writer
            .outputs
            .get(&reviewed.replacement_slot)
            .map(|a| a.content)
            != Some(reviewed.edit.after)
    {
        return Err(Error::Drift);
    }
    preview_edit(current, &reviewed.edit)
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Build {
    pub source: Manuscript,
    pub entry: String,
    pub engine: Engine,
    pub toolchain: Digest,
    pub attempt: Digest,
    pub policy_generation: u64,
}

impl Build {
    pub fn validate(&self) -> Result<(), Error> {
        self.source.validate()?;
        if !self.entry.ends_with(".tex")
            || !self.source.files.contains_key(&self.entry)
            || [self.toolchain, self.attempt].contains(&[0; 32])
            || self.policy_generation == 0
        {
            return Err(Error::Invalid);
        }
        Ok(())
    }
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Report {
    pub build: Build,
    pub pdf: Digest,
    pub log: Digest,
    pub successful: bool,
    pub drained: bool,
}

/// A failed, stale or undrained build must not become the current PDF.
/// A successful result is still a trusted observation, not PDF validation.
pub fn current_pdf(
    reviewed: &Build,
    current: &Manuscript,
    policy_generation: u64,
    report: &Report,
) -> Result<Digest, Error> {
    reviewed.validate()?;
    if reviewed != &report.build
        || &reviewed.source != current
        || reviewed.policy_generation != policy_generation
    {
        return Err(Error::Drift);
    }
    if !report.successful || !report.drained || [report.pdf, report.log].contains(&[0; 32]) {
        return Err(Error::Held);
    }
    Ok(report.pdf)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn paper() -> Manuscript {
        Manuscript {
            project: [1; 32],
            revision: [2; 32],
            files: BTreeMap::from([
                ("main.tex".into(), [3; 32]),
                ("figures/orbit.pdf".into(), [4; 32]),
            ]),
        }
    }

    fn edit() -> Edit {
        Edit {
            project: [1; 32],
            base: [2; 32],
            next: [5; 32],
            path: "main.tex".into(),
            before: [3; 32],
            after: [6; 32],
        }
    }

    fn build() -> Build {
        Build {
            source: paper(),
            entry: "main.tex".into(),
            engine: Engine::Tectonic,
            toolchain: [7; 32],
            attempt: [8; 32],
            policy_generation: 1,
        }
    }

    #[test]
    fn preview_is_nonmutating_and_preserves_other_files() {
        let original = paper();
        let next = preview_edit(&original, &edit()).unwrap();
        assert_eq!(original, paper());
        assert_eq!(next.files["main.tex"], [6; 32]);
        assert_eq!(next.files["figures/orbit.pdf"], [4; 32]);
        assert_eq!(preview_edit(&next, &edit()), Err(Error::Drift));
    }

    #[test]
    fn wrong_project_or_source_refused() {
        let mut proposal = edit();
        proposal.project = [9; 32];
        assert_eq!(preview_edit(&paper(), &proposal), Err(Error::Drift));
        proposal = edit();
        proposal.before = [9; 32];
        assert_eq!(preview_edit(&paper(), &proposal), Err(Error::Drift));
        proposal = edit();
        proposal.path = "figures/orbit.pdf".into();
        proposal.before = [4; 32];
        assert_eq!(preview_edit(&paper(), &proposal), Err(Error::Invalid));
    }

    #[test]
    fn unsafe_or_ambiguous_paths_refused() {
        for path in [
            "../main.tex",
            "/main.tex",
            "x//a.tex",
            "MAIN.TEX",
            "main.tex/a",
        ] {
            let mut source = paper();
            source.files.insert(path.into(), [9; 32]);
            assert_eq!(source.validate(), Err(Error::Invalid));
        }
    }

    #[test]
    fn only_exact_current_successful_drained_build_can_export_pdf() {
        let request = build();
        let mut report = Report {
            build: request.clone(),
            pdf: [10; 32],
            log: [11; 32],
            successful: true,
            drained: true,
        };
        assert_eq!(current_pdf(&request, &paper(), 1, &report), Ok([10; 32]));
        let changed = preview_edit(&paper(), &edit()).unwrap();
        assert_eq!(
            current_pdf(&request, &changed, 1, &report),
            Err(Error::Drift)
        );
        assert_eq!(
            current_pdf(&request, &paper(), 2, &report),
            Err(Error::Drift)
        );
        report.drained = false;
        assert_eq!(
            current_pdf(&request, &paper(), 1, &report),
            Err(Error::Held)
        );
        report.drained = true;
        report.successful = false;
        assert_eq!(
            current_pdf(&request, &paper(), 1, &report),
            Err(Error::Held)
        );
        report.successful = true;
        report.build.attempt = [12; 32];
        assert_eq!(
            current_pdf(&request, &paper(), 1, &report),
            Err(Error::Drift)
        );
    }
}
