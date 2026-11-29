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

/// Join the existing DAG and assignment fixtures before presenting a plan.
/// No reservations, execution or grants. Member capacities are per proposed
/// wave; actual admission still belongs to the existing runtime ledger.
pub fn check_plan(
    tasks: &[crate::agent_team::Task],
    members: &[Member],
    assignments: &[Assignment],
    max_items: u16,
    approved_targets: &BTreeSet<Digest>,
) -> Result<Vec<Vec<u16>>, Error> {
    use crate::agent_team::Compute;
    check(members, assignments, max_items, approved_targets)?;
    let waves =
        crate::agent_team::plan(tasks, max_items, approved_targets).map_err(|_| Error::Invalid)?;
    if tasks.len() != assignments.len() {
        return Err(Error::Unassigned);
    }
    let by_task: BTreeMap<_, _> = tasks.iter().map(|t| (t.id, t)).collect();
    let by_member: BTreeMap<_, _> = members.iter().map(|m| (m.id, m)).collect();
    let routing: BTreeMap<_, _> = assignments.iter().map(|a| (a.task, a)).collect();
    for a in assignments {
        let task = by_task.get(&a.task).ok_or(Error::Unassigned)?;
        let member = by_member.get(&a.primary).ok_or(Error::Unassigned)?;
        if matches!(a.work, Work::Operate | Work::Compute) && task.compute == Compute::None {
            return Err(Error::Placement);
        }
        if task.model != member.route {
            return Err(Error::Placement);
        }
        let compatible = match (task.compute, member.placement) {
            (Compute::None, _) | (Compute::Local, Placement::Local(_)) => true,
            (Compute::Ssh(a), Placement::Ssh(b)) => a == b,
            _ => false,
        };
        if !compatible {
            return Err(Error::Placement);
        }
    }
    for wave in &waves {
        let mut usage = BTreeMap::<u16, u16>::new();
        for id in wave {
            let a = routing.get(id).ok_or(Error::Unassigned)?;
            let task = by_task.get(id).ok_or(Error::Unassigned)?;
            let member = by_member.get(&a.primary).ok_or(Error::Unassigned)?;
            let count = usage.entry(a.primary).or_default();
            *count = count.checked_add(task.replicas).ok_or(Error::Limit)?;
            if *count > member.replicas {
                return Err(Error::Limit);
            }
        }
    }
    Ok(waves)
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
            check(&members, &[Assignment { primary: 2, ..a }], 2, &targets,),
            Err(Error::Unassigned)
        );
    }

    #[test]
    fn remote_cloud_and_budget_fail_closed() {
        let mut worker = member(1, Work::Compute);
        worker.route = ModelRoute::Cloud;
        worker.placement = Placement::Ssh([3; 32]);
        let hosts = BTreeSet::from([[3; 32]]);
        assert_eq!(
            check(std::slice::from_ref(&worker), &[], 1, &hosts),
            Err(Error::Placement)
        );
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

    fn dag_task(id: u16, dependencies: Vec<u16>) -> crate::agent_team::Task {
        crate::agent_team::Task {
            id,
            role: crate::agent_team::Role::SimulationEngineer,
            model: ModelRoute::Local,
            compute: crate::agent_team::Compute::Ssh([3; 32]),
            replicas: 2,
            dependencies,
        }
    }

    #[test]
    fn joined_plan_requires_every_task_and_exact_remote_target() {
        let mut worker = member(1, Work::Compute);
        worker.placement = Placement::Ssh([3; 32]);
        worker.replicas = 2;
        let task = dag_task(1, vec![]);
        let a = Assignment {
            task: 1,
            work: Work::Compute,
            primary: 1,
            reviewer: None,
        };
        let hosts = BTreeSet::from([[3; 32], [4; 32]]);
        assert_eq!(
            check_plan(
                std::slice::from_ref(&task),
                std::slice::from_ref(&worker),
                &[a],
                4,
                &hosts
            ),
            Ok(vec![vec![1]])
        );
        assert_eq!(
            check_plan(
                std::slice::from_ref(&task),
                std::slice::from_ref(&worker),
                &[],
                4,
                &hosts
            ),
            Err(Error::Unassigned)
        );
        let mut no_compute = task.clone();
        no_compute.compute = crate::agent_team::Compute::None;
        assert_eq!(
            check_plan(
                &[no_compute],
                std::slice::from_ref(&worker),
                &[a],
                4,
                &hosts
            ),
            Err(Error::Placement)
        );
        worker.placement = Placement::Ssh([4; 32]);
        assert_eq!(
            check_plan(&[task], &[worker], &[a], 4, &hosts),
            Err(Error::Placement)
        );
    }

    #[test]
    fn joined_plan_rejects_overbooked_wave_but_accepts_sequential_reuse() {
        let mut worker = member(1, Work::Compute);
        worker.placement = Placement::Ssh([3; 32]);
        worker.replicas = 2;
        let a = Assignment {
            task: 1,
            work: Work::Compute,
            primary: 1,
            reviewer: None,
        };
        let assignments = [a, Assignment { task: 2, ..a }];
        let hosts = BTreeSet::from([[3; 32]]);
        let members = [worker];
        let tasks = [dag_task(1, vec![]), dag_task(2, vec![])];
        assert_eq!(
            check_plan(&tasks, &members, &assignments, 4, &hosts),
            Err(Error::Limit)
        );
        let tasks = [dag_task(1, vec![]), dag_task(2, vec![1])];
        assert_eq!(
            check_plan(&tasks, &members, &assignments, 4, &hosts),
            Ok(vec![vec![1], vec![2]])
        );
    }
}
