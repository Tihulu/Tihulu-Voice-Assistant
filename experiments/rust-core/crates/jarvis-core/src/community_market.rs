// SPDX-License-Identifier: AGPL-3.0-only
//! Pure community package preflight. No network, token, Git, install or grant.
//! Digests and fork lineage must be verified independently by trusted adapters.

use std::collections::BTreeSet;

pub type Digest = [u8; 32];

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Provider {
    GitHub,
    GitLab,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Kind {
    Configuration,
    Theme,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Source {
    pub provider: Provider,
    pub instance: Digest,
    pub upstream: Digest,
    pub repository: Digest,
    pub account: Digest,
    pub commit: Digest,
    pub public: bool,
}

#[derive(Clone, Copy, Debug, Eq, Ord, PartialEq, PartialOrd)]
pub enum Section {
    ThemePalette,
    Layout,
    RoleDefinitions,
    ModelReferences,
    ToolReferences,
    WorkflowGraph,
    ResourcePreferences,
    VoicePreferences,
    PermissionRequests,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Item {
    pub section: Section,
    pub content: Digest,
    pub bytes: u32,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Package {
    pub schema: u16,
    pub kind: Kind,
    pub slug: String,
    pub version: [u16; 3],
    pub manifest: Digest,
    pub license: String,
    pub items: Vec<Item>,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error {
    Source,
    Package,
    Section,
    Limit,
    Drift,
}

fn valid_slug(value: &str) -> bool {
    !value.is_empty()
        && value.len() <= 64
        && value.as_bytes()[0].is_ascii_alphanumeric()
        && value.as_bytes()[value.len() - 1].is_ascii_alphanumeric()
        && value
            .bytes()
            .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-')
}

/// Validate only the bounded typed descriptor. A parser must reject unknown
/// fields and verify every byte before constructing this descriptor.
pub fn check(package: &Package) -> Result<(), Error> {
    if package.schema != 1
        || !valid_slug(&package.slug)
        || package.manifest == [0; 32]
        || package.version == [0; 3]
        || !matches!(
            package.license.as_str(),
            "AGPL-3.0-only" | "CC0-1.0" | "MIT"
        )
        || package.items.is_empty()
        || package.items.len() > 9
    {
        return Err(Error::Package);
    }
    let mut sections = BTreeSet::new();
    let mut total = 0u32;
    for item in &package.items {
        if item.content == [0; 32] || item.bytes == 0 || !sections.insert(item.section) {
            return Err(Error::Section);
        }
        if package.kind == Kind::Theme
            && !matches!(item.section, Section::ThemePalette | Section::Layout)
        {
            return Err(Error::Section);
        }
        total = total.checked_add(item.bytes).ok_or(Error::Limit)?;
        if total > 512 * 1024 {
            return Err(Error::Limit);
        }
    }
    if package.kind == Kind::Theme && !sections.contains(&Section::ThemePalette) {
        return Err(Error::Section);
    }
    Ok(())
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Preview {
    pub source: Source,
    pub manifest: Digest,
    pub kind: Kind,
}

/// Public catalog entry only. Source ancestry is a trusted adapter observation,
/// not proof obtained from this function. No unsigned name-based trust.
pub fn preview(
    source: Source,
    expected_upstream: Digest,
    package: &Package,
) -> Result<Preview, Error> {
    if !source.public
        || source.upstream != expected_upstream
        || source.repository == source.upstream
        || [
            source.instance,
            source.upstream,
            source.repository,
            source.account,
            source.commit,
        ]
        .contains(&[0; 32])
    {
        return Err(Error::Source);
    }
    check(package)?;
    Ok(Preview {
        source,
        manifest: package.manifest,
        kind: package.kind,
    })
}

/// Review drift check only; import remains an inactive local copy.
/// Never returns a capability or copies a permission grant.
pub fn recheck(
    reviewed: Preview,
    source: Source,
    expected_upstream: Digest,
    package: &Package,
) -> Result<(), Error> {
    if preview(source, expected_upstream, package)? != reviewed {
        return Err(Error::Drift);
    }
    Ok(())
}

/// Exact public export proposal. Provider account and destination are
/// trusted observations, not a grant or proof of credential ownership.
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct PublishPlan {
    pub provider: Provider,
    pub instance: Digest,
    pub upstream: Digest,
    pub account: Digest,
    pub namespace: Digest,
    pub existing_fork: Option<Digest>,
    pub fork_name: String,
    pub package_slug: String,
    pub manifest: Digest,
    pub public: bool,
}

pub fn check_publish(plan: &PublishPlan, package: &Package) -> Result<(), Error> {
    check(package)?;
    if [
        plan.instance,
        plan.upstream,
        plan.account,
        plan.namespace,
        plan.manifest,
    ]
    .contains(&[0; 32])
        || plan.existing_fork == Some([0; 32])
        || plan.existing_fork == Some(plan.upstream)
        || !plan.public
        || !valid_slug(&plan.fork_name)
        || plan.package_slug != package.slug
        || plan.manifest != package.manifest
    {
        return Err(Error::Source);
    }
    Ok(())
}

/// Bind review to the whole typed export proposal. Actual publishing needs
/// separate one-use owner consent, provider permissions and content checks.
pub fn recheck_publish(
    reviewed: &PublishPlan,
    observed: &PublishPlan,
    package: &Package,
) -> Result<(), Error> {
    check_publish(observed, package)?;
    if reviewed != observed {
        return Err(Error::Drift);
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn source() -> Source {
        Source {
            provider: Provider::GitHub,
            instance: [1; 32],
            upstream: [2; 32],
            repository: [3; 32],
            account: [4; 32],
            commit: [5; 32],
            public: true,
        }
    }

    fn theme() -> Package {
        Package {
            schema: 1,
            kind: Kind::Theme,
            slug: "observatory-dark".into(),
            version: [1, 0, 0],
            manifest: [6; 32],
            license: "AGPL-3.0-only".into(),
            items: vec![Item {
                section: Section::ThemePalette,
                content: [7; 32],
                bytes: 256,
            }],
        }
    }

    #[test]
    fn theme_cannot_request_agent_permissions() {
        let mut p = theme();
        p.items.push(Item {
            section: Section::PermissionRequests,
            content: [8; 32],
            bytes: 10,
        });
        assert_eq!(check(&p), Err(Error::Section));
        p.kind = Kind::Configuration;
        assert_eq!(check(&p), Ok(()));
    }

    #[test]
    fn public_fork_and_exact_revision_required() {
        let mut s = source();
        let p = theme();
        let reviewed = preview(s, [2; 32], &p).unwrap();
        s.commit = [9; 32];
        assert_eq!(recheck(reviewed, s, [2; 32], &p), Err(Error::Drift));
        s.public = false;
        assert_eq!(preview(s, [2; 32], &p), Err(Error::Source));
        assert_eq!(preview(source(), [9; 32], &p), Err(Error::Source));
    }

    #[test]
    fn unsafe_slug_duplicate_and_oversized_sections_refused() {
        let mut p = theme();
        p.slug = "../config".into();
        assert_eq!(check(&p), Err(Error::Package));
        p = theme();
        p.items.push(p.items[0]);
        assert_eq!(check(&p), Err(Error::Section));
        p = theme();
        p.items[0].bytes = 512 * 1024 + 1;
        assert_eq!(check(&p), Err(Error::Limit));
    }

    #[test]
    fn gitlab_uses_same_contract_but_distinct_source_identity() {
        let p = theme();
        let s = source();
        let reviewed = preview(s, [2; 32], &p).unwrap();
        let other = Source {
            provider: Provider::GitLab,
            ..s
        };
        assert!(preview(other, [2; 32], &p).is_ok());
        assert_eq!(recheck(reviewed, other, [2; 32], &p), Err(Error::Drift));
    }

    #[test]
    fn public_export_review_binds_account_namespace_and_manifest() {
        let p = theme();
        let plan = PublishPlan {
            provider: Provider::GitLab,
            instance: [1; 32],
            upstream: [2; 32],
            account: [4; 32],
            namespace: [10; 32],
            existing_fork: None,
            fork_name: "jarvis-observatory".into(),
            package_slug: p.slug.clone(),
            manifest: p.manifest,
            public: true,
        };
        assert_eq!(recheck_publish(&plan, &plan, &p), Ok(()));
        let mut changed = plan.clone();
        changed.namespace = [11; 32];
        assert_eq!(recheck_publish(&plan, &changed, &p), Err(Error::Drift));
        changed = plan.clone();
        changed.existing_fork = Some(plan.upstream);
        assert_eq!(check_publish(&changed, &p), Err(Error::Source));
        changed = plan.clone();
        changed.manifest = [12; 32];
        assert_eq!(check_publish(&changed, &p), Err(Error::Source));
    }
}
