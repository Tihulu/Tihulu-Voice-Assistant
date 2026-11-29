// SPDX-License-Identifier: AGPL-3.0-only
//! Read-only team assignment planning, not a scheduler, grant or executor.
//! Trusted owner must resolve exact definitions and apply existing policy.
use crate::auto_preset::ModelRoute;
use std::collections::{BTreeMap, BTreeSet};

type Digest = [u8; 32];

#[derive(Clone, Copy, Debug, Eq, Ord, PartialEq, PartialOrd)]
pub enum Work {
    Plan,
    Research,
    Code,
    Test,
    Review,
    Operate,
    Compute,
    Publish,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Placement {
    NoShell,
    Local(Digest),
    Ssh(Digest),
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Member {
    pub id: u16,
    pub definition: Digest,
    pub model: Digest,
    pub route: ModelRoute,
    pub placement: Placement,
    pub allowed: BTreeSet<Work>,
    pub replicas: u16,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Assignment {
    pub task: u16,
    pub work: Work,
    pub primary: u16,
    pub reviewer: Option<u16>,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error {
    Invalid,
    Limit,
    Placement,
    Unassigned,
    Conflict,
}

pub fn check(
    members: &[Member],
    assignments: &[Assignment],
    max_replicas: u16,
    approved_targets: &BTreeSet<Digest>,
) -> Result<(), Error> {
    if members.is_empty()
        || members.len() > 64
        || assignments.len() > 256
        || !(1..=1024).contains(&max_replicas)
        || approved_targets.len() > 64
    {
        return Err(Error::Limit);
    }
    let mut ids = BTreeMap::new();
    let mut total = 0u16;
    for member in members {
        if member.id == 0
            || member.definition == [0; 32]
            || member.model == [0; 32]
            || member.allowed.is_empty()
            || member.replicas == 0
            || ids.insert(member.id, member).is_some()
        {
            return Err(Error::Invalid);
        }
        total = total.checked_add(member.replicas).ok_or(Error::Limit)?;
        if total > max_replicas {
            return Err(Error::Limit);
        }
        match member.placement {
            Placement::NoShell => {}
            Placement::Local(target) | Placement::Ssh(target) => {
                if member.route == ModelRoute::Cloud
                    || target == [0; 32]
                    || !approved_targets.contains(&target)
                {
                    return Err(Error::Placement);
                }
            }
        }
    }
    let mut tasks = BTreeSet::new();
    for a in assignments {
        if a.task == 0 || !tasks.insert(a.task) {
            return Err(Error::Conflict);
        }
        let primary = ids.get(&a.primary).ok_or(Error::Unassigned)?;
        if !primary.allowed.contains(&a.work) {
            return Err(Error::Unassigned);
        }
        if matches!(a.work, Work::Operate | Work::Compute)
            && primary.placement == Placement::NoShell
        {
            return Err(Error::Placement);
        }
        if let Some(id) = a.reviewer {
            let reviewer = ids.get(&id).ok_or(Error::Unassigned)?;
            if id == a.primary || !reviewer.allowed.contains(&Work::Review) {
                return Err(Error::Conflict);
            }
        } else if matches!(a.work, Work::Publish | Work::Operate) {
            return Err(Error::Unassigned);
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn member(id: u16, work: Work) -> Member {
        Member {
            id,
            definition: [id as u8; 32],
            model: [1; 32],
            route: ModelRoute::Local,
            placement: Placement::Local([2; 32]),
            allowed: BTreeSet::from([work]),
            replicas: 1,
        }
    }

    #[test]
    fn mixed_team_assigns_exact_primary_and_reviewer() {
        let mut planner = member(1, Work::Plan);
        planner.route = ModelRoute::Cloud;
        planner.placement = Placement::NoShell;
        let mut worker = member(2, Work::Compute);
        worker.placement = Placement::Ssh([3; 32]);
        worker.replicas = 4;
        let reviewer = member(3, Work::Review);
        let assignments = [Assignment {
            task: 1,
            work: Work::Compute,
            primary: 2,
            reviewer: Some(3),
        }];
        assert_eq!(
            check(
                &[planner, worker, reviewer],
                &assignments,
                6,
                &BTreeSet::from([[2; 32], [3; 32]]),
            ),
            Ok(())
        );
    }

    #[test]
    fn wrong_role_and_duplicate_task_refused() {
        let members = [member(1, Work::Code), member(2, Work::Review)];
        let a = Assignment {
            task: 1,
            work: Work::Code,
            primary: 1,
            reviewer: Some(2),
        };
        let targets = BTreeSet::from([[2; 32]]);
        assert_eq!(check(&members, &[a, a], 2, &targets), Err(Error::Conflict));
        assert_eq!(
            check(
                &members,
                &[Assignment { primary: 2, ..a }],
                2,
                &targets,
            ),
            Err(Error::Unassigned)
        );
    }

    #[test]
    fn remote_cloud_and_budget_fail_closed() {
        let mut worker = member(1, Work::Compute);
        worker.route = ModelRoute::Cloud;
        worker.placement = Placement::Ssh([3; 32]);
        let hosts = BTreeSet::from([[3; 32]]);
        assert_eq!(check(&[worker.clone()], &[], 1, &hosts), Err(Error::Placement));
        worker.route = ModelRoute::Local;
        worker.replicas = 4;
        assert_eq!(check(&[worker], &[], 3, &hosts), Err(Error::Limit));
    }

    #[test]
    fn sensitive_work_requires_different_reviewer() {
        let mut operator = member(1, Work::Operate);
        operator.allowed.insert(Work::Review);
        let reviewer = member(2, Work::Review);
        let a = Assignment {
            task: 1,
            work: Work::Operate,
            primary: 1,
            reviewer: None,
        };
        let members = [operator, reviewer];
        let hosts = BTreeSet::from([[2; 32]]);
        assert_eq!(check(&members, &[a], 2, &hosts), Err(Error::Unassigned));
        assert_eq!(
            check(
                &members,
                &[Assignment {
                    reviewer: Some(1),
                    ..a
                }],
                2,
                &hosts,
            ),
            Err(Error::Conflict)
        );
    }
}
