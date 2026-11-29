// SPDX-License-Identifier: AGPL-3.0-only
//! Pure restore planning from trusted inventory observations. No file IO,
//! hashing, download, credential access, execution or settings mutation.

use std::collections::{BTreeMap, BTreeSet};

pub type Digest = [u8; 32];

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Kind {
    Model,
    Engine,
    ExternalApplication,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Origin {
    Downloadable,
    ExternalOnly,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Requirement {
    pub id: Digest,
    pub revision: Digest,
    pub kind: Kind,
    pub origin: Origin,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Snapshot {
    pub schema: u16,
    pub config: Digest,
    pub app_revision: Digest,
    pub requirements: Vec<Requirement>,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Installed {
    pub id: Digest,
    pub revision: Digest,
    pub kind: Kind,
    pub location: Digest,
    pub usable: bool,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Action {
    Reuse(Digest),
    DownloadReview,
    MissingOffline,
    ExternalSetup,
    ReviewMismatch,
    ReviewAvailability,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Plan {
    pub target: Snapshot,
    pub current_config: Digest,
    pub policy_generation: u64,
    pub actions: BTreeMap<Digest, Action>,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error {
    Invalid,
    Drift,
    Held,
}

pub fn plan(
    target: &Snapshot,
    current_config: Digest,
    policy_generation: u64,
    inventory: &[Installed],
    online: bool,
) -> Result<Plan, Error> {
    if target.schema != 1
        || [target.config, target.app_revision, current_config].contains(&[0; 32])
        || policy_generation == 0
        || target.requirements.len() > 256
        || inventory.len() > 4096
    {
        return Err(Error::Invalid);
    }
    let mut identities = BTreeSet::new();
    for item in inventory {
        if [item.id, item.revision, item.location].contains(&[0; 32])
            || !identities.insert((item.id, item.revision, item.location))
        {
            return Err(Error::Invalid);
        }
    }
    let mut actions = BTreeMap::new();
    for req in &target.requirements {
        if [req.id, req.revision].contains(&[0; 32])
            || (req.kind == Kind::ExternalApplication && req.origin != Origin::ExternalOnly)
        {
            return Err(Error::Invalid);
        }
        let matches: Vec<_> = inventory.iter().filter(|i| i.id == req.id).collect();
        let exact: Vec<_> = matches
            .iter()
            .filter(|i| i.revision == req.revision && i.kind == req.kind)
            .collect();
        let action = if exact.len() == 1 && exact[0].usable {
            Action::Reuse(exact[0].location)
        } else if !exact.is_empty() {
            Action::ReviewAvailability
        } else if !matches.is_empty() {
            Action::ReviewMismatch
        } else if req.origin == Origin::ExternalOnly {
            Action::ExternalSetup
        } else if online {
            Action::DownloadReview
        } else {
            Action::MissingOffline
        };
        if actions.insert(req.id, action).is_some() {
            return Err(Error::Invalid);
        }
    }
    Ok(Plan {
        target: target.clone(),
        current_config,
        policy_generation,
        actions,
    })
}

/// Exact review drift and dependency availability only. The caller still
/// needs a durable backup, verified config bytes, quiescence and consent.
pub fn ready(reviewed: &Plan, observed: &Plan) -> Result<(), Error> {
    if reviewed != observed {
        return Err(Error::Drift);
    }
    if observed
        .actions
        .values()
        .any(|a| !matches!(a, Action::Reuse(_)))
    {
        return Err(Error::Held);
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn d(n: u8) -> Digest {
        [n; 32]
    }

    fn snapshot() -> Snapshot {
        Snapshot {
            schema: 1,
            config: d(1),
            app_revision: d(2),
            requirements: vec![
                Requirement {
                    id: d(3),
                    revision: d(4),
                    kind: Kind::Model,
                    origin: Origin::Downloadable,
                },
                Requirement {
                    id: d(5),
                    revision: d(6),
                    kind: Kind::ExternalApplication,
                    origin: Origin::ExternalOnly,
                },
            ],
        }
    }

    fn installed() -> [Installed; 2] {
        [
            Installed {
                id: d(3),
                revision: d(4),
                kind: Kind::Model,
                location: d(7),
                usable: true,
            },
            Installed {
                id: d(5),
                revision: d(6),
                kind: Kind::ExternalApplication,
                location: d(8),
                usable: true,
            },
        ]
    }

    #[test]
    fn reuse_exact_existing_models_and_licensed_application() {
        let p = plan(&snapshot(), d(9), 1, &installed(), false).unwrap();
        assert_eq!(p.actions[&d(3)], Action::Reuse(d(7)));
        assert_eq!(p.actions[&d(5)], Action::Reuse(d(8)));
        assert_eq!(ready(&p, &p), Ok(()));
    }

    #[test]
    fn missing_downloadable_and_external_assets_are_distinct() {
        let online = plan(&snapshot(), d(9), 1, &[], true).unwrap();
        assert_eq!(online.actions[&d(3)], Action::DownloadReview);
        assert_eq!(online.actions[&d(5)], Action::ExternalSetup);
        assert_eq!(ready(&online, &online), Err(Error::Held));
        let offline = plan(&snapshot(), d(9), 1, &[], false).unwrap();
        assert_eq!(offline.actions[&d(3)], Action::MissingOffline);
    }

    #[test]
    fn changed_revision_and_unusable_license_hold() {
        let mut items = installed();
        items[0].revision = d(10);
        items[1].usable = false;
        let p = plan(&snapshot(), d(9), 1, &items, true).unwrap();
        assert_eq!(p.actions[&d(3)], Action::ReviewMismatch);
        assert_eq!(p.actions[&d(5)], Action::ReviewAvailability);
        assert_eq!(ready(&p, &p), Err(Error::Held));
    }

    #[test]
    fn stale_config_policy_and_location_refuse_review() {
        let items = installed();
        let p = plan(&snapshot(), d(9), 1, &items, true).unwrap();
        let changed = plan(&snapshot(), d(10), 1, &items, true).unwrap();
        assert_eq!(ready(&p, &changed), Err(Error::Drift));
        let changed = plan(&snapshot(), d(9), 2, &items, true).unwrap();
        assert_eq!(ready(&p, &changed), Err(Error::Drift));
        let mut moved = items;
        moved[0].location = d(11);
        let changed = plan(&snapshot(), d(9), 1, &moved, true).unwrap();
        assert_eq!(ready(&p, &changed), Err(Error::Drift));
    }

    #[test]
    fn ambiguous_local_matches_and_duplicate_requirements_hold() {
        let mut items = installed().to_vec();
        let mut other = items[0];
        other.location = d(12);
        items.push(other);
        let p = plan(&snapshot(), d(9), 1, &items, true).unwrap();
        assert_eq!(p.actions[&d(3)], Action::ReviewAvailability);
        let mut target = snapshot();
        target.requirements.push(target.requirements[0]);
        assert_eq!(plan(&target, d(9), 1, &items, true), Err(Error::Invalid));
    }
}
