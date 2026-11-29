// SPDX-License-Identifier: AGPL-3.0-only
//! Structured diagnostic projection only; not a generic text sanitizer.
//! Private bytes never enter the public projection. Real classification,
//! consent and egress enforcement remain with the trusted local broker.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Diagnostic {
    ConnectionFailed,
    DeviceUnavailable,
    PermissionDenied,
    ComputationFailed,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum PrivateKind {
    IpAddress,
    UsbIdentity,
    HostName,
    FilePath,
    PersonalData,
    Credential,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Disclosure {
    Omit,
    AskOwner,
    Never,
}

pub fn disclosure(kind: PrivateKind, necessary: bool) -> Disclosure {
    if kind == PrivateKind::Credential {
        Disclosure::Never
    } else if necessary {
        Disclosure::AskOwner
    } else {
        Disclosure::Omit
    }
}

/// Only a bounded, typed observation; no raw logs, arbitrary strings,
/// paths, commands, identifiers or model-generated summaries accepted.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct PublicDiagnostic {
    pub kind: Diagnostic,
}

/// A private local record is intentionally not Debug or Clone and has
/// no serialization or accessors for its raw contents.
pub struct LocalDiagnostic {
    kind: Diagnostic,
    private: Vec<u8>,
}

impl LocalDiagnostic {
    pub fn new(kind: Diagnostic, private: Vec<u8>) -> Option<Self> {
        if private.len() > 65_536 {
            return None;
        }
        Some(Self { kind, private })
    }

    pub fn project(&self) -> PublicDiagnostic {
        PublicDiagnostic { kind: self.kind }
    }

    /// Local-only size information; not part of the public projection.
    pub fn local_size(&self) -> usize {
        self.private.len()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn raw_terminal_values_do_not_change_public_diagnostic() {
        let a = LocalDiagnostic::new(
            Diagnostic::ConnectionFailed,
            b"192.0.2.1 USB serial secret-a".to_vec(),
        )
        .unwrap();
        let b = LocalDiagnostic::new(
            Diagnostic::ConnectionFailed,
            b"198.51.100.5 USB serial secret-b and path".to_vec(),
        )
        .unwrap();
        assert_eq!(a.project(), b.project());
        assert_ne!(a.local_size(), b.local_size());
        assert!(LocalDiagnostic::new(Diagnostic::DeviceUnavailable, vec![0; 65_537]).is_none());
    }

    #[test]
    fn identifiers_require_necessity_and_separate_owner_review() {
        for kind in [
            PrivateKind::IpAddress,
            PrivateKind::UsbIdentity,
            PrivateKind::HostName,
            PrivateKind::FilePath,
            PrivateKind::PersonalData,
        ] {
            assert_eq!(disclosure(kind, false), Disclosure::Omit);
            assert_eq!(disclosure(kind, true), Disclosure::AskOwner);
        }
        assert_eq!(disclosure(PrivateKind::Credential, true), Disclosure::Never);
    }
}
