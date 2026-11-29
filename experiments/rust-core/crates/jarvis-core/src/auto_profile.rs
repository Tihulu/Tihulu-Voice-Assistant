// SPDX-License-Identifier: AGPL-3.0-only
//! Shell preset projection only; never an execution grant. Existing profiles
//! are untouched. Inference placement is distinct from SSH execution placement.
use crate::privacy_view::{Decision, Route};

pub const AUTO_NAME: &str = "Tihulu-Jarvis-Auto";

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Rule {
    Deny,
    Ask,
    WithinCeilings,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Path {
    Direct(Route),
    Child { parent: Route, child: Route },
}

impl Path {
    fn index(self) -> usize {
        match self {
            Self::Direct(Route::Local) => 0,
            Self::Direct(Route::Cloud) => 1,
            Self::Child {
                parent: Route::Local,
                child: Route::Local,
            } => 2,
            Self::Child {
                parent: Route::Cloud,
                child: Route::Local,
            } => 3,
            Self::Child {
                parent: Route::Local,
                child: Route::Cloud,
            } => 4,
            Self::Child {
                parent: Route::Cloud,
                child: Route::Cloud,
            } => 5,
        }
    }

    fn actor(self) -> Route {
        match self {
            Self::Direct(route) | Self::Child { child: route, .. } => route,
        }
    }

    fn uses_cloud(self) -> bool {
        self.actor() == Route::Cloud
            || matches!(
                self,
                Self::Child {
                    parent: Route::Cloud,
                    ..
                }
            )
    }
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Custom {
    rules: [Rule; 6],
}

impl Custom {
    pub fn set(&mut self, path: Path, rule: Rule) {
        self.rules[path.index()] = rule;
    }
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub enum Preset {
    Auto,
    Custom(Custom),
}

const AUTO: [Rule; 6] = [
    Rule::Ask,
    Rule::Deny,
    Rule::Ask,
    Rule::Ask,
    Rule::Deny,
    Rule::Deny,
];

impl Preset {
    pub fn copy_custom(&self) -> Custom {
        Custom {
            rules: match self {
                Self::Auto => AUTO,
                Self::Custom(custom) => custom.rules,
            },
        }
    }

    /// A separate necessary ceiling on the existing privacy projection.
    /// Deeper/unverified ancestry must be refused by the trusted caller;
    /// the two-level Path is not an authenticated lineage record.
    pub fn shell_view(&self, path: Path, existing: Decision, local_only: bool) -> Decision {
        if path.actor() == Route::Cloud
            || (local_only && path.uses_cloud())
            || existing == Decision::Denied
        {
            return Decision::Denied;
        }
        let rule = match self {
            Self::Auto => AUTO[path.index()],
            Self::Custom(custom) => custom.rules[path.index()],
        };
        match (rule, existing) {
            (Rule::Deny, _) => Decision::Denied,
            (Rule::Ask, _) | (_, Decision::Ask) => Decision::Ask,
            (Rule::WithinCeilings, decision) => decision,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn auto_exact_six_routes() {
        let paths = [
            Path::Direct(Route::Local),
            Path::Direct(Route::Cloud),
            Path::Child {
                parent: Route::Local,
                child: Route::Local,
            },
            Path::Child {
                parent: Route::Cloud,
                child: Route::Local,
            },
            Path::Child {
                parent: Route::Local,
                child: Route::Cloud,
            },
            Path::Child {
                parent: Route::Cloud,
                child: Route::Cloud,
            },
        ];
        for (path, expected) in paths.into_iter().zip([
            Decision::Ask,
            Decision::Denied,
            Decision::Ask,
            Decision::Ask,
            Decision::Denied,
            Decision::Denied,
        ]) {
            assert_eq!(
                Preset::Auto.shell_view(path, Decision::WithinCeilings, false),
                expected
            );
            assert_eq!(
                Preset::Auto.shell_view(path, Decision::Denied, false),
                Decision::Denied
            );
        }
    }

    #[test]
    fn custom_copy_never_mutates_auto_or_overrides_hard_ceiling() {
        let local = Path::Direct(Route::Local);
        let cloud = Path::Direct(Route::Cloud);
        let mut custom = Preset::Auto.copy_custom();
        custom.set(local, Rule::WithinCeilings);
        custom.set(cloud, Rule::WithinCeilings);
        let custom = Preset::Custom(custom);
        assert_eq!(
            custom.shell_view(local, Decision::WithinCeilings, false),
            Decision::WithinCeilings
        );
        assert_eq!(
            custom.shell_view(local, Decision::Ask, false),
            Decision::Ask
        );
        assert_eq!(
            custom.shell_view(cloud, Decision::WithinCeilings, false),
            Decision::Denied
        );
        assert_eq!(
            Preset::Auto.shell_view(local, Decision::WithinCeilings, false),
            Decision::Ask
        );
    }

    #[test]
    fn local_only_refuses_cloud_parent_even_for_local_child() {
        let path = Path::Child {
            parent: Route::Cloud,
            child: Route::Local,
        };
        assert_eq!(
            Preset::Auto.shell_view(path, Decision::WithinCeilings, true),
            Decision::Denied
        );
    }
}
