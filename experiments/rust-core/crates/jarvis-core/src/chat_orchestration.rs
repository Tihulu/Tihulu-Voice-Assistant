// SPDX-License-Identifier: AGPL-3.0-only
//! Trusted chat selection projection. No agent launch, consent or real grant.
use crate::auto_preset::{intersect, shell_rule, ModelRoute, Preset, ShellRule};
use crate::harness_wave::PolicyStamp;

type Digest = [u8; 32];

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum PresetChoice {
    Existing(Digest),
    Auto1,
    Custom {
        revision: Digest,
        // Local, cloud, local-local, cloud-local, local-cloud, cloud-cloud.
        shell: [ShellRule; 6],
    },
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Coordinator {
    pub model: Digest,
    pub connection: Digest,
    pub route: ModelRoute,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Selection {
    pub session: Digest,
    pub project: Option<Digest>,
    pub policy: PolicyStamp,
    pub preset: PresetChoice,
    pub coordinator: Coordinator,
    pub team_revision: Digest,
}

impl Selection {
    fn valid(self) -> bool {
        self.session != [0; 32]
            && self.project != Some([0; 32])
            && self.policy.generation != 0
            && self.coordinator.model != [0; 32]
            && self.coordinator.connection != [0; 32]
            && self.team_revision != [0; 32]
            && (!self.policy.local_only || self.coordinator.route == ModelRoute::Local)
            && match self.preset {
                PresetChoice::Existing(id) => id != [0; 32],
                PresetChoice::Auto1 => true,
                PresetChoice::Custom { revision, .. } => revision != [0; 32],
            }
    }
}

/// Trusted observed selection must match the exact reviewed selection.
/// This is a diagnostic ceiling only; model identity and all executor
/// permissions still need the existing broker's independent validation.
pub fn selected_shell(
    reviewed: Selection,
    observed: Selection,
    chain: &[ModelRoute],
    existing: ShellRule,
) -> ShellRule {
    if reviewed != observed
        || !reviewed.valid()
        || chain.first() != Some(&reviewed.coordinator.route)
        || (reviewed.policy.local_only && chain.contains(&ModelRoute::Cloud))
    {
        return ShellRule::Deny;
    }
    if matches!(reviewed.preset, PresetChoice::Existing(_)) {
        return existing;
    }
    use ModelRoute::{Cloud, Local};
    let index = match chain {
        [Local] => 0,
        [Cloud] => 1,
        [Local, Local] => 2,
        [Cloud, Local] => 3,
        [Local, Cloud] => 4,
        [Cloud, Cloud] => 5,
        _ => return ShellRule::Deny,
    };
    // The existing hard host boundary remains non-overridable.
    if chain.last() == Some(&Cloud) {
        return ShellRule::Deny;
    }
    let chosen = match reviewed.preset {
        PresetChoice::Auto1 => shell_rule(Preset::Auto1, chain),
        PresetChoice::Existing(_) => ShellRule::ExistingPolicy,
        PresetChoice::Custom { shell, .. } => shell[index],
    };
    intersect(chosen, existing)
}

#[cfg(test)]
mod tests {
    use super::*;
    use ModelRoute::{Cloud, Local};

    fn selection() -> Selection {
        Selection {
            session: [1; 32],
            project: None,
            policy: PolicyStamp {
                generation: 1,
                local_only: false,
            },
            preset: PresetChoice::Auto1,
            coordinator: Coordinator {
                model: [2; 32],
                connection: [3; 32],
                route: Local,
            },
            team_revision: [4; 32],
        }
    }

    #[test]
    fn general_chat_without_project_can_select_auto1_and_coordinator() {
        let s = selection();
        assert_eq!(
            selected_shell(s, s, &[Local], ShellRule::ExistingPolicy),
            ShellRule::Ask
        );
        let mut cloud = s;
        cloud.coordinator.route = Cloud;
        assert_eq!(
            selected_shell(cloud, cloud, &[Cloud, Local], ShellRule::ExistingPolicy),
            ShellRule::Ask
        );
        assert_eq!(
            selected_shell(cloud, cloud, &[Cloud], ShellRule::ExistingPolicy),
            ShellRule::Deny
        );
    }

    #[test]
    fn custom_and_existing_profiles_do_not_inherit_auto1() {
        let mut s = selection();
        s.preset = PresetChoice::Existing([8; 32]);
        assert_eq!(
            selected_shell(s, s, &[Local], ShellRule::ExistingPolicy),
            ShellRule::ExistingPolicy
        );
        s.preset = PresetChoice::Custom {
            revision: [9; 32],
            shell: [ShellRule::Deny; 6],
        };
        assert_eq!(
            selected_shell(s, s, &[Local], ShellRule::ExistingPolicy),
            ShellRule::Deny
        );
        s.preset = PresetChoice::Custom {
            revision: [10; 32],
            shell: [ShellRule::ExistingPolicy; 6],
        };
        assert_eq!(
            selected_shell(s, s, &[Local, Cloud], ShellRule::ExistingPolicy),
            ShellRule::Deny
        );
        assert_eq!(
            selected_shell(s, s, &[Local], ShellRule::Deny),
            ShellRule::Deny
        );
    }

    #[test]
    fn session_model_connection_team_and_policy_drift_are_denied() {
        let s = selection();
        let changes = [
            Selection {
                session: [9; 32],
                ..s
            },
            Selection {
                project: Some([9; 32]),
                ..s
            },
            Selection {
                team_revision: [9; 32],
                ..s
            },
            Selection {
                coordinator: Coordinator {
                    model: [9; 32],
                    ..s.coordinator
                },
                ..s
            },
            Selection {
                coordinator: Coordinator {
                    connection: [9; 32],
                    ..s.coordinator
                },
                ..s
            },
            Selection {
                policy: PolicyStamp {
                    generation: 2,
                    ..s.policy
                },
                ..s
            },
            Selection {
                preset: PresetChoice::Existing([9; 32]),
                ..s
            },
        ];
        for changed in changes {
            assert_eq!(
                selected_shell(s, changed, &[Local], ShellRule::ExistingPolicy),
                ShellRule::Deny
            );
        }
    }

    #[test]
    fn no_coordinator_spoof_or_cloud_route_in_local_only() {
        let mut s = selection();
        assert_eq!(
            selected_shell(s, s, &[Cloud, Local], ShellRule::ExistingPolicy),
            ShellRule::Deny
        );
        s.policy.local_only = true;
        assert_eq!(
            selected_shell(s, s, &[Local, Cloud], ShellRule::ExistingPolicy),
            ShellRule::Deny
        );
        s.coordinator.route = Cloud;
        assert_eq!(
            selected_shell(s, s, &[Cloud, Local], ShellRule::ExistingPolicy),
            ShellRule::Deny
        );
    }
}
