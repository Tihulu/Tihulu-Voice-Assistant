// SPDX-License-Identifier: AGPL-3.0-only
//! Bounded general-purpose task DAG and placement proposal, not a scheduler or grant.
//! The existing budget owner, SSH broker and policy must approve dispatch.
use crate::auto_preset::ModelRoute;
use std::collections::{BTreeMap, BTreeSet};

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Role {
    Coordinator,
    Researcher,
    LiteratureResearcher,
    SoftwareEngineer,
    Tester,
    DocumentSpecialist,
    SystemsOperator,
    SecurityReviewer,
    CreativeSpecialist,
    Translator,
    Custom([u8; 32]),
    Astrophysicist,
    Mathematician,
    DataAnalyst,
    SimulationEngineer,
    NumericalReviewer,
    ReproducibilityReviewer,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Compute {
    None,
    Local,
    Ssh([u8; 32]),
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Task {
    pub id: u16,
    pub role: Role,
    pub model: ModelRoute,
    pub compute: Compute,
    pub replicas: u16,
    pub dependencies: Vec<u16>,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error {
    Limit,
    Invalid,
    Dependency,
    Cycle,
    Placement,
}

/// Topological waves of task IDs. Replicas are distinct proposed work
/// items, not simultaneous reservations. Never launch on a login node.
pub fn plan(
    tasks: &[Task],
    max_items: u16,
    approved_hosts: &BTreeSet<[u8; 32]>,
) -> Result<Vec<Vec<u16>>, Error> {
    if tasks.is_empty()
        || tasks.len() > 256
        || !(1..=1024).contains(&max_items)
        || approved_hosts.len() > 64
    {
        return Err(Error::Limit);
    }
    let mut rows = BTreeMap::new();
    let mut total = 0u16;
    for task in tasks {
        if task.id == 0 || task.replicas == 0 || task.dependencies.len() > 64 {
            return Err(Error::Invalid);
        }
        if task.role == Role::Custom([0; 32]) {
            return Err(Error::Invalid);
        }
        if rows.insert(task.id, task).is_some() {
            return Err(Error::Invalid);
        }
        total = total.checked_add(task.replicas).ok_or(Error::Limit)?;
        if total > max_items {
            return Err(Error::Limit);
        }
        if task.model == ModelRoute::Cloud && task.compute != Compute::None {
            return Err(Error::Placement);
        }
        if let Compute::Ssh(host) = task.compute {
            if host == [0; 32] || !approved_hosts.contains(&host) {
                return Err(Error::Placement);
            }
        }
    }
    for task in tasks {
        let deps: BTreeSet<_> = task.dependencies.iter().copied().collect();
        if deps.len() != task.dependencies.len()
            || deps.contains(&task.id)
            || deps.iter().any(|dep| !rows.contains_key(dep))
        {
            return Err(Error::Dependency);
        }
    }
    let mut done = BTreeSet::new();
    let mut waves = Vec::new();
    while done.len() < rows.len() {
        let ready: Vec<_> = rows
            .iter()
            .filter(|(id, task)| {
                !done.contains(*id) && task.dependencies.iter().all(|d| done.contains(d))
            })
            .map(|(id, _)| *id)
            .collect();
        if ready.is_empty() {
            return Err(Error::Cycle);
        }
        done.extend(ready.iter().copied());
        waves.push(ready);
    }
    Ok(waves)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn task(id: u16, dependencies: Vec<u16>) -> Task {
        Task {
            id,
            role: Role::SimulationEngineer,
            model: ModelRoute::Local,
            compute: Compute::Ssh([1; 32]),
            replicas: 2,
            dependencies,
        }
    }

    #[test]
    fn hybrid_dependency_plan_is_deterministic() {
        let mut first = task(1, vec![]);
        first.model = ModelRoute::Cloud;
        first.compute = Compute::None;
        first.role = Role::Coordinator;
        let mut last = task(4, vec![2, 3]);
        last.compute = Compute::Local;
        last.role = Role::NumericalReviewer;
        let tasks = [last, task(3, vec![1]), first, task(2, vec![1])];
        assert_eq!(
            plan(&tasks, 8, &BTreeSet::from([[1; 32]])),
            Ok(vec![vec![1], vec![2, 3], vec![4]])
        );
    }

    #[test]
    fn replicas_and_host_approval_never_imply_unbounded_compute() {
        let tasks = [task(1, vec![]), task(2, vec![1])];
        assert_eq!(
            plan(&tasks, 3, &BTreeSet::from([[1; 32]])),
            Err(Error::Limit)
        );
        assert_eq!(plan(&tasks, 4, &BTreeSet::new()), Err(Error::Placement));
        let mut cloud = task(1, vec![]);
        cloud.model = ModelRoute::Cloud;
        assert_eq!(
            plan(&[cloud], 2, &BTreeSet::from([[1; 32]])),
            Err(Error::Placement)
        );
    }

    #[test]
    fn missing_duplicate_and_cyclic_dependencies_refused() {
        let hosts = BTreeSet::from([[1; 32]]);
        assert_eq!(
            plan(&[task(1, vec![2])], 2, &hosts),
            Err(Error::Dependency)
        );
        assert_eq!(
            plan(&[task(1, vec![2]), task(2, vec![1])], 4, &hosts),
            Err(Error::Cycle)
        );
        assert_eq!(
            plan(&[task(1, vec![]), task(1, vec![])], 4, &hosts),
            Err(Error::Invalid)
        );
    }

    #[test]
    fn general_chat_coding_and_custom_roles_need_no_science_context() {
        let mut first = task(1, vec![]);
        first.role = Role::SoftwareEngineer;
        first.compute = Compute::Local;
        let mut second = task(2, vec![1]);
        second.role = Role::Custom([7; 32]);
        second.compute = Compute::None;
        assert_eq!(
            plan(&[first.clone(), second.clone()], 4, &BTreeSet::new()),
            Ok(vec![vec![1], vec![2]])
        );
        second.role = Role::Custom([0; 32]);
        assert_eq!(
            plan(&[first, second], 4, &BTreeSet::new()),
            Err(Error::Invalid)
        );
    }
}
