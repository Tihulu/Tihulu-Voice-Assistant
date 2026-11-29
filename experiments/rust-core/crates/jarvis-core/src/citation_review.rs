// SPDX-License-Identifier: AGPL-3.0-only
//! Pure citation review. No searches, metadata authentication, source edits,
//! formatting engine or grants. A trusted owner must verify all observations.

use crate::paper_studio::{Digest, Manuscript};
use std::collections::{BTreeMap, BTreeSet};

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Evidence {
    MetadataOnly,
    AbstractReviewed,
    FullTextReviewed,
    Contradicts,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Style {
    BibTeX(Digest),
    BibLaTeX(Digest),
    Csl(Digest),
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Suggestion {
    pub id: u16,
    pub path: String,
    pub start: u32,
    pub end: u32,
    pub claim: Digest,
    pub work: Digest,
    pub metadata: Digest,
    pub evidence: Evidence,
    pub passage: Option<Digest>,
    pub key: String,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Review {
    pub source: Manuscript,
    pub style: Style,
    pub suggestions: Vec<Suggestion>,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Decision {
    Accept,
    Reject,
    Later,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error {
    Invalid,
    Drift,
    Held,
}

fn valid_key(key: &str) -> bool {
    !key.is_empty()
        && key.len() <= 96
        && key
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'-' | b'_'))
}

impl Review {
    pub fn validate(&self) -> Result<(), Error> {
        self.source.validate().map_err(|_| Error::Invalid)?;
        let pin = match self.style {
            Style::BibTeX(pin) | Style::BibLaTeX(pin) | Style::Csl(pin) => pin,
        };
        if pin == [0; 32] || self.suggestions.len() > 256 {
            return Err(Error::Invalid);
        }
        let mut ids = BTreeSet::new();
        let mut anchors = BTreeSet::new();
        let mut works = BTreeMap::new();
        let mut keys = BTreeMap::new();
        for s in &self.suggestions {
            if s.id == 0
                || !ids.insert(s.id)
                || !s.path.ends_with(".tex")
                || !self.source.files.contains_key(&s.path)
                || s.start >= s.end
                || s.end > 16 * 1024 * 1024
                || [s.claim, s.work, s.metadata].contains(&[0; 32])
                || !valid_key(&s.key)
                || !anchors.insert((&s.path, s.start, s.end, s.work))
                || s.passage == Some([0; 32])
            {
                return Err(Error::Invalid);
            }
            if matches!(
                s.evidence,
                Evidence::AbstractReviewed | Evidence::FullTextReviewed
            ) && s.passage.is_none()
            {
                return Err(Error::Invalid);
            }
            if let Some(prior) = works.insert(s.work, (&s.key, s.metadata)) {
                if prior != (&s.key, s.metadata) {
                    return Err(Error::Invalid);
                }
            }
            if let Some(prior) = keys.insert(&s.key, s.work) {
                if prior != s.work {
                    return Err(Error::Invalid);
                }
            }
        }
        Ok(())
    }
}

/// Return only explicitly accepted proposals, in reviewed order.
/// Rejected/deferred suggestions are never inserted by this function.
/// A real owner must revalidate byte offsets and bibliography collisions,
/// stage an exact multi-file diff and obtain approval before mutation.
pub fn selected<'a>(
    reviewed: &'a Review,
    observed: &Review,
    current: &Manuscript,
    decisions: &BTreeMap<u16, Decision>,
) -> Result<Vec<&'a Suggestion>, Error> {
    reviewed.validate()?;
    if reviewed != observed || &reviewed.source != current {
        return Err(Error::Drift);
    }
    if decisions.len() != reviewed.suggestions.len() {
        return Err(Error::Held);
    }
    let mut result = Vec::new();
    for s in &reviewed.suggestions {
        match decisions.get(&s.id) {
            Some(Decision::Accept) => {
                if !matches!(
                    s.evidence,
                    Evidence::AbstractReviewed | Evidence::FullTextReviewed
                ) {
                    return Err(Error::Held);
                }
                result.push(s);
            }
            Some(Decision::Reject | Decision::Later) => {}
            None => return Err(Error::Held),
        }
    }
    Ok(result)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn review() -> Review {
        let source = Manuscript {
            project: [1; 32],
            revision: [2; 32],
            files: BTreeMap::from([("main.tex".into(), [3; 32])]),
        };
        let first = Suggestion {
            id: 1,
            path: "main.tex".into(),
            start: 10,
            end: 20,
            claim: [4; 32],
            work: [5; 32],
            metadata: [6; 32],
            evidence: Evidence::FullTextReviewed,
            passage: Some([7; 32]),
            key: "example2025".into(),
        };
        let second = Suggestion {
            id: 2,
            start: 30,
            end: 40,
            claim: [8; 32],
            ..first.clone()
        };
        Review {
            source,
            style: Style::BibTeX([9; 32]),
            suggestions: vec![first, second],
        }
    }

    #[test]
    fn accept_reject_and_defer_are_independent() {
        let r = review();
        for decision in [Decision::Reject, Decision::Later] {
            let choices = BTreeMap::from([(1, Decision::Accept), (2, decision)]);
            let accepted = selected(&r, &r, &r.source, &choices).unwrap();
            assert_eq!(accepted, vec![&r.suggestions[0]]);
        }
        let missing = BTreeMap::from([(1, Decision::Accept)]);
        assert_eq!(selected(&r, &r, &r.source, &missing), Err(Error::Held));
    }

    #[test]
    fn metadata_only_and_contradictory_sources_cannot_be_inserted() {
        let choices = BTreeMap::from([(1, Decision::Accept), (2, Decision::Later)]);
        for evidence in [Evidence::MetadataOnly, Evidence::Contradicts] {
            let mut r = review();
            r.suggestions[0].evidence = evidence;
            assert_eq!(selected(&r, &r, &r.source, &choices), Err(Error::Held));
        }
    }

    #[test]
    fn source_style_and_evidence_drift_require_new_review() {
        let r = review();
        let choices = BTreeMap::from([(1, Decision::Accept), (2, Decision::Reject)]);
        let mut changed = r.clone();
        changed.style = Style::Csl([10; 32]);
        assert_eq!(
            selected(&r, &changed, &r.source, &choices),
            Err(Error::Drift)
        );
        changed = r.clone();
        changed.suggestions[0].passage = Some([11; 32]);
        assert_eq!(
            selected(&r, &changed, &r.source, &choices),
            Err(Error::Drift)
        );
        let mut current = r.source.clone();
        current.revision = [12; 32];
        assert_eq!(selected(&r, &r, &current, &choices), Err(Error::Drift));
    }

    #[test]
    fn conflicting_keys_duplicate_anchors_and_missing_evidence_refused() {
        let mut r = review();
        r.suggestions[1].work = [10; 32];
        assert_eq!(r.validate(), Err(Error::Invalid));
        r = review();
        r.suggestions[1].start = 10;
        r.suggestions[1].end = 20;
        assert_eq!(r.validate(), Err(Error::Invalid));
        r = review();
        r.suggestions[0].passage = None;
        assert_eq!(r.validate(), Err(Error::Invalid));
    }
}
