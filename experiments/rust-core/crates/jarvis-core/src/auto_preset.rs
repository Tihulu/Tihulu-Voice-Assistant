// SPDX-License-Identifier: AGPL-3.0-only
//! Pure opt-in preset projection; no dispatch, grant, or network access.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum ModelRoute {
    Local,
    Cloud,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum ShellRule {
    Ask,
    Deny,
    ExistingPolicy,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Preset {
    Auto1,
    Other,
}

pub fn shell_rule(preset: Preset, chain: &[ModelRoute]) -> ShellRule {
    if preset != Preset::Auto1 {
        return ShellRule::ExistingPolicy;
    }
    match chain {
        [ModelRoute::Local] | [_, ModelRoute::Local] => ShellRule::Ask,
        _ => ShellRule::Deny,
    }
}

/// Neither a preset nor user-configured rule may expand an existing ceiling.
pub fn intersect(preset_rule: ShellRule, existing: ShellRule) -> ShellRule {
    match (preset_rule, existing) {
        (ShellRule::Deny, _) | (_, ShellRule::Deny) => ShellRule::Deny,
        (ShellRule::Ask, _) | (_, ShellRule::Ask) => ShellRule::Ask,
        _ => ShellRule::ExistingPolicy,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn all_six_owner_routes_and_unknown_depth() {
        use ModelRoute::{Cloud, Local};
        for (chain, expected) in [
            (vec![Local], ShellRule::Ask),
            (vec![Cloud], ShellRule::Deny),
            (vec![Local, Local], ShellRule::Ask),
            (vec![Cloud, Local], ShellRule::Ask),
            (vec![Local, Cloud], ShellRule::Deny),
            (vec![Cloud, Cloud], ShellRule::Deny),
            (vec![], ShellRule::Deny),
            (vec![Local, Local, Local], ShellRule::Deny),
        ] {
            assert_eq!(shell_rule(Preset::Auto1, &chain), expected);
            assert_eq!(shell_rule(Preset::Other, &chain), ShellRule::ExistingPolicy);
        }
    }

    #[test]
    fn preset_cannot_override_hard_deny() {
        assert_eq!(
            intersect(ShellRule::Ask, ShellRule::Deny),
            ShellRule::Deny
        );
        assert_eq!(
            intersect(ShellRule::Deny, ShellRule::ExistingPolicy),
            ShellRule::Deny
        );
        assert_eq!(
            intersect(ShellRule::ExistingPolicy, ShellRule::Ask),
            ShellRule::Ask
        );
    }
}
