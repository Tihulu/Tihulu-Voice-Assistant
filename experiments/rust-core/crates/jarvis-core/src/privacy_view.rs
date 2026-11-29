// SPDX-License-Identifier: AGPL-3.0-only
//! Read-only privacy projection for trusted fixtures, never an effect grant.
//! Root digests represent independently resolved identities, not path prefixes.
//! Existing approval/runtime policy and actual OS confinement remain authoritative.

use crate::harness_wave::PolicyStamp;
use std::collections::BTreeSet;

type Digest = [u8; 32];

#[derive(Clone, Copy, Debug, Eq, Ord, PartialEq, PartialOrd)]
pub enum Access {
    Microphone,
    Camera,
    Screenshot,
    ScreenStream,
    Mouse,
    Keyboard,
    ClipboardRead,
    ClipboardWrite,
    FileRead,
    FileWrite,
    FileDelete,
    Network,
    CloudDisclosure,
    Shell,
    Install,
    RemoteCompute,
    ShellInteractive,
    ShellBackground,
    ProcessLaunch,
    FileUpload,
    FileDownload,
    GitWrite,
    McpInvoke,
    MemoryRead,
    MemoryWrite,
    AudioRecording,
    ExternalPublish,
    BrowserControl,
    DeviceAccess,
    RemoteTransfer,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Decision {
    Denied,
    Ask,
    WithinCeilings,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Route {
    Local,
    Cloud,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Scope {
    pub subject: Digest,
    pub policy: PolicyStamp,
    pub allowed: BTreeSet<Access>,
    pub ask: BTreeSet<Access>,
    pub roots: BTreeSet<Digest>,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Subject {
    pub profile: Digest,
    pub project: Digest,
    pub session: Digest,
    pub model: Digest,
    pub task: Digest,
    pub policy: PolicyStamp,
    pub route: Route,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Request {
    pub subject: Subject,
    pub access: Access,
    pub root: Option<Digest>,
}

fn root_scoped(access: Access) -> bool {
    matches!(
        access,
        Access::FileRead
            | Access::FileWrite
            | Access::FileDelete
            | Access::Shell
            | Access::ShellInteractive
            | Access::ShellBackground
            | Access::ProcessLaunch
            | Access::GitWrite
            | Access::FileUpload
            | Access::FileDownload
            | Access::RemoteTransfer
    )
}

fn valid(scope: &Scope, expected: Digest, stamp: PolicyStamp) -> bool {
    expected != [0; 32]
        && scope.subject == expected
        && scope.policy == stamp
        && scope.allowed.is_disjoint(&scope.ask)
        && scope.roots.len() <= 128
        && !scope.roots.contains(&[0; 32])
}

/// All five trusted scope layers are required. Missing permissions deny.
/// A cloud model may only propose host operations; no direct host effects.
pub fn project_view(subject: Subject, layers: [&Scope; 5], request: Request) -> Decision {
    let ids = [
        subject.profile,
        subject.project,
        subject.session,
        subject.model,
        subject.task,
    ];
    if request.subject != subject
        || subject.policy.generation == 0
        || !layers
            .iter()
            .zip(ids)
            .all(|(scope, id)| valid(scope, id, subject.policy))
        || (subject.route == Route::Cloud && !matches!(request.access, Access::CloudDisclosure))
        || (subject.policy.local_only && request.access == Access::CloudDisclosure)
    {
        return Decision::Denied;
    }
    if root_scoped(request.access) {
        let Some(root) = request.root else {
            return Decision::Denied;
        };
        if root == [0; 32] || layers.iter().any(|scope| !scope.roots.contains(&root)) {
            return Decision::Denied;
        }
    } else if request.root.is_some() {
        return Decision::Denied;
    }
    let mut ask = false;
    for scope in layers {
        let parent = match request.access {
            Access::ShellInteractive | Access::ShellBackground => Some(Access::Shell),
            Access::AudioRecording => Some(Access::Microphone),
            Access::FileUpload | Access::RemoteTransfer => Some(Access::FileRead),
            Access::FileDownload | Access::GitWrite => Some(Access::FileWrite),
            _ => None,
        };
        for access in [Some(request.access), parent].into_iter().flatten() {
            if scope.ask.contains(&access) {
                ask = true;
            } else if !scope.allowed.contains(&access) {
                return Decision::Denied;
            }
        }
    }
    if ask {
        Decision::Ask
    } else {
        Decision::WithinCeilings
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fixture() -> (Subject, [Scope; 5]) {
        let stamp = PolicyStamp {
            generation: 1,
            local_only: false,
        };
        let subject = Subject {
            profile: [1; 32],
            project: [2; 32],
            session: [3; 32],
            model: [4; 32],
            task: [5; 32],
            policy: stamp,
            route: Route::Local,
        };
        let layers = std::array::from_fn(|i| Scope {
            subject: [i as u8 + 1; 32],
            policy: stamp,
            allowed: BTreeSet::from([Access::FileRead, Access::FileWrite, Access::Microphone]),
            ask: BTreeSet::new(),
            roots: BTreeSet::from([[9; 32], [10; 32]]),
        });
        (subject, layers)
    }

    fn view(
        subject: Subject,
        layers: &[Scope; 5],
        access: Access,
        root: Option<Digest>,
    ) -> Decision {
        project_view(
            subject,
            std::array::from_fn(|i| &layers[i]),
            Request {
                subject,
                access,
                root,
            },
        )
    }

    #[test]
    fn session_directory_narrows_all_other_layers() {
        let (subject, mut layers) = fixture();
        layers[2].roots.remove(&[10; 32]);
        assert_eq!(
            view(subject, &layers, Access::FileRead, Some([9; 32])),
            Decision::WithinCeilings
        );
        assert_eq!(
            view(subject, &layers, Access::FileRead, Some([10; 32])),
            Decision::Denied
        );
        assert_eq!(
            view(subject, &layers, Access::FileRead, None),
            Decision::Denied
        );
    }

    #[test]
    fn each_layer_can_deny_and_ask_never_becomes_allow() {
        let (subject, layers) = fixture();
        for i in 0..5 {
            let mut changed = layers.clone();
            changed[i].allowed.remove(&Access::Microphone);
            assert_eq!(
                view(subject, &changed, Access::Microphone, None),
                Decision::Denied
            );
            changed[i].ask.insert(Access::Microphone);
            assert_eq!(
                view(subject, &changed, Access::Microphone, None),
                Decision::Ask
            );
        }
    }

    #[test]
    fn changed_model_session_or_generation_refuses_old_view() {
        let (subject, layers) = fixture();
        for changed in [
            Subject {
                model: [8; 32],
                ..subject
            },
            Subject {
                session: [8; 32],
                ..subject
            },
            Subject {
                policy: PolicyStamp {
                    generation: 2,
                    ..subject.policy
                },
                ..subject
            },
        ] {
            assert_eq!(
                view(changed, &layers, Access::Microphone, None),
                Decision::Denied
            );
        }
    }

    #[test]
    fn cloud_route_and_conflicting_policy_fail_closed() {
        let (subject, mut layers) = fixture();
        let cloud = Subject {
            route: Route::Cloud,
            ..subject
        };
        assert_eq!(
            view(cloud, &layers, Access::FileRead, Some([9; 32])),
            Decision::Denied
        );
        layers[3].ask.insert(Access::Microphone);
        assert_eq!(
            view(subject, &layers, Access::Microphone, None),
            Decision::Denied
        );
    }

    #[test]
    fn shell_is_model_and_root_scoped_even_with_other_access_allowed() {
        let (subject, mut layers) = fixture();
        for scope in &mut layers {
            scope.allowed.insert(Access::Shell);
        }
        assert_eq!(
            view(subject, &layers, Access::Shell, Some([9; 32])),
            Decision::WithinCeilings
        );
        assert_eq!(
            view(subject, &layers, Access::Shell, None),
            Decision::Denied
        );
        layers[2].roots.remove(&[10; 32]);
        assert_eq!(
            view(subject, &layers, Access::Shell, Some([10; 32])),
            Decision::Denied
        );
        layers[3].allowed.remove(&Access::Shell);
        assert_eq!(
            view(subject, &layers, Access::Shell, Some([9; 32])),
            Decision::Denied
        );
    }

    #[test]
    fn interactive_and_background_shell_need_parent_and_independent_scope() {
        let (subject, mut layers) = fixture();
        for scope in &mut layers {
            scope.allowed.insert(Access::Shell);
            scope.allowed.insert(Access::ShellInteractive);
        }
        assert_eq!(
            view(subject, &layers, Access::ShellInteractive, Some([9; 32])),
            Decision::WithinCeilings
        );
        assert_eq!(
            view(subject, &layers, Access::ShellBackground, Some([9; 32])),
            Decision::Denied
        );
        layers[3].allowed.remove(&Access::Shell);
        layers[3].ask.insert(Access::Shell);
        assert_eq!(
            view(subject, &layers, Access::ShellInteractive, Some([9; 32])),
            Decision::Ask
        );
        layers[3].ask.clear();
        assert_eq!(
            view(subject, &layers, Access::ShellInteractive, Some([9; 32])),
            Decision::Denied
        );
    }

    #[test]
    fn recording_and_memory_do_not_inherit_device_or_file_access() {
        let (subject, mut layers) = fixture();
        assert_eq!(
            view(subject, &layers, Access::AudioRecording, None),
            Decision::Denied
        );
        assert_eq!(
            view(subject, &layers, Access::MemoryRead, None),
            Decision::Denied
        );
        for scope in &mut layers {
            scope.allowed.insert(Access::AudioRecording);
        }
        layers[3].allowed.remove(&Access::Microphone);
        assert_eq!(
            view(subject, &layers, Access::AudioRecording, None),
            Decision::Denied
        );
    }

    #[test]
    fn transfers_need_independent_permission_and_exact_root() {
        let (subject, mut layers) = fixture();
        for scope in &mut layers {
            scope.allowed.insert(Access::FileUpload);
        }
        assert_eq!(
            view(subject, &layers, Access::FileUpload, Some([9; 32])),
            Decision::WithinCeilings
        );
        assert_eq!(
            view(subject, &layers, Access::FileUpload, None),
            Decision::Denied
        );
        layers[3].allowed.remove(&Access::FileRead);
        assert_eq!(
            view(subject, &layers, Access::FileUpload, Some([9; 32])),
            Decision::Denied
        );
    }
}
