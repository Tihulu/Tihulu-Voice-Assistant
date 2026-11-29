// SPDX-License-Identifier: AGPL-3.0-only
//! Narrow text snapshot fixture for presentation settings only.
//! Uses existing SQLite JSON parsing, not an executable configuration.
//! The trusted owner opens and exclusively holds any file descriptor.

use crate::Error;
use rusqlite::{types::Value, Connection};
use std::collections::BTreeSet;

const MAX_BYTES: usize = 4096;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Theme {
    System,
    Light,
    Dark,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Density {
    Comfortable,
    Compact,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Language {
    En,
    Tr,
    De,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Settings {
    pub theme: Theme,
    pub density: Density,
    pub language: Language,
}

impl Settings {
    pub fn text(self) -> String {
        let theme = match self.theme {
            Theme::System => "system",
            Theme::Light => "light",
            Theme::Dark => "dark",
        };
        let density = match self.density {
            Density::Comfortable => "comfortable",
            Density::Compact => "compact",
        };
        let language = match self.language {
            Language::En => "en",
            Language::Tr => "tr",
            Language::De => "de",
        };
        format!(
            "{{\n  \"schema\": 1,\n  \"theme\": \"{theme}\",\n  \"density\": \"{density}\",\n  \"language\": \"{language}\"\n}}\n"
        )
    }
}

/// Strict known schema, closed enum values, duplicate and unknown key refusal.
/// No arbitrary paths, prompts, permissions or executable content.
pub fn parse(bytes: &[u8]) -> Result<Settings, Error> {
    if bytes.is_empty() || bytes.len() > MAX_BYTES {
        return Err(Error::Invalid);
    }
    let input = std::str::from_utf8(bytes).map_err(|_| Error::Invalid)?;
    let db = Connection::open_in_memory()?;
    let valid: bool = db.query_row("SELECT json_valid(?1)", [input], |r| r.get(0))?;
    if !valid {
        return Err(Error::Invalid);
    }
    let kind: String = db.query_row("SELECT json_type(?1)", [input], |r| r.get(0))?;
    if kind != "object" {
        return Err(Error::Invalid);
    }
    let mut stmt = db.prepare("SELECT key, type, atom FROM json_each(?1) LIMIT 5")?;
    let mut rows = stmt.query([input])?;
    let mut seen = BTreeSet::new();
    let mut theme = None;
    let mut density = None;
    let mut language = None;
    while let Some(row) = rows.next()? {
        let key: String = row.get(0)?;
        let kind: String = row.get(1)?;
        let value: Value = row.get(2)?;
        if !seen.insert(key.clone()) {
            return Err(Error::Invalid);
        }
        match (key.as_str(), kind.as_str(), value) {
            ("schema", "integer", Value::Integer(1)) => {}
            ("theme", "text", Value::Text(v)) => {
                theme = Some(match v.as_str() {
                    "system" => Theme::System,
                    "light" => Theme::Light,
                    "dark" => Theme::Dark,
                    _ => return Err(Error::Invalid),
                });
            }
            ("density", "text", Value::Text(v)) => {
                density = Some(match v.as_str() {
                    "comfortable" => Density::Comfortable,
                    "compact" => Density::Compact,
                    _ => return Err(Error::Invalid),
                });
            }
            ("language", "text", Value::Text(v)) => {
                language = Some(match v.as_str() {
                    "en" => Language::En,
                    "tr" => Language::Tr,
                    "de" => Language::De,
                    _ => return Err(Error::Invalid),
                });
            }
            _ => return Err(Error::Invalid),
        }
    }
    if seen.len() != 4 {
        return Err(Error::Invalid);
    }
    Ok(Settings {
        theme: theme.ok_or(Error::Invalid)?,
        density: density.ok_or(Error::Invalid)?,
        language: language.ok_or(Error::Invalid)?,
    })
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Change {
    Theme(Theme, Theme),
    Density(Density, Density),
    Language(Language, Language),
}

/// Actual typed values for the review screen, rather than model prose.
pub fn diff(before: Settings, after: Settings) -> Vec<Change> {
    let mut result = Vec::new();
    if before.theme != after.theme {
        result.push(Change::Theme(before.theme, after.theme));
    }
    if before.density != after.density {
        result.push(Change::Density(before.density, after.density));
    }
    if before.language != after.language {
        result.push(Change::Language(before.language, after.language));
    }
    result
}

/// Write only a new empty private regular file opened by the trusted owner.
/// No path resolution, replacement, active mutation, grant or approval.
/// Caller must provide a private directory, exclusive descriptor and
/// sync the directory separately. Failure leaves an unusable staging file.
#[cfg(target_os = "linux")]
pub fn write_verified(file: &mut std::fs::File, settings: Settings) -> Result<(), Error> {
    use std::io::{Read, Seek, SeekFrom, Write};
    use std::os::unix::fs::MetadataExt;
    let meta = file.metadata().map_err(|_| Error::Invalid)?;
    if !meta.is_file() || meta.len() != 0 || meta.nlink() != 1 || meta.mode() & 0o7777 != 0o600 {
        return Err(Error::Invalid);
    }
    let text = settings.text();
    file.seek(SeekFrom::Start(0)).map_err(|_| Error::Invalid)?;
    file.write_all(text.as_bytes())
        .map_err(|_| Error::Invalid)?;
    file.sync_all().map_err(|_| Error::Invalid)?;
    file.seek(SeekFrom::Start(0)).map_err(|_| Error::Invalid)?;
    let mut bytes = Vec::new();
    file.take(MAX_BYTES as u64 + 1)
        .read_to_end(&mut bytes)
        .map_err(|_| Error::Invalid)?;
    if bytes != text.as_bytes() || parse(&bytes)? != settings {
        return Err(Error::Invalid);
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn original() -> Settings {
        Settings {
            theme: Theme::System,
            density: Density::Comfortable,
            language: Language::En,
        }
    }

    #[test]
    fn text_roundtrip_all_supported_values() {
        for theme in [Theme::System, Theme::Light, Theme::Dark] {
            for density in [Density::Comfortable, Density::Compact] {
                for language in [Language::En, Language::Tr, Language::De] {
                    let s = Settings {
                        theme,
                        density,
                        language,
                    };
                    assert_eq!(parse(s.text().as_bytes()), Ok(s));
                }
            }
        }
    }

    #[test]
    fn refuses_unknown_duplicate_nested_and_wrong_types() {
        for text in [
            r#"{"schema":1,"theme":"system","density":"compact","language":"en","shell":true}"#,
            r#"{"schema":1,"theme":"system","theme":"dark","density":"compact","language":"en"}"#,
            r#"{"schema":1,"theme":"system","density":{},"language":"en"}"#,
            r#"{"schema":true,"theme":"system","density":"compact","language":"en"}"#,
            r#"{"schema":1.0,"theme":"system","density":"compact","language":"en"}"#,
            r#"{"schema":2,"theme":"system","density":"compact","language":"en"}"#,
            r#"{"schema":1,"theme":"../dark","density":"compact","language":"en"}"#,
            r#"{"schema":1,"theme":"system","density":"compact"}"#,
            r#"["system","compact","en"]"#,
        ] {
            assert_eq!(parse(text.as_bytes()), Err(Error::Invalid), "{text}");
        }
        assert_eq!(parse(&[0xff]), Err(Error::Invalid));
        assert_eq!(parse(&[b' '; MAX_BYTES + 1]), Err(Error::Invalid));
    }

    #[test]
    fn exact_visible_diff_and_noop() {
        let before = original();
        let after = Settings {
            theme: Theme::Dark,
            language: Language::Tr,
            ..before
        };
        assert_eq!(diff(before, before), vec![]);
        assert_eq!(
            diff(before, after),
            vec![
                Change::Theme(Theme::System, Theme::Dark),
                Change::Language(Language::En, Language::Tr)
            ]
        );
    }

    #[cfg(target_os = "linux")]
    #[test]
    fn verified_file_is_readable_and_never_overwritten() {
        use std::fs::{self, OpenOptions};
        use std::os::unix::fs::{DirBuilderExt, OpenOptionsExt};
        let name = format!("jarvis-config-text-{}", std::process::id());
        let dir = std::env::temp_dir().join(name);
        let mut builder = fs::DirBuilder::new();
        builder.mode(0o700).create(&dir).unwrap();
        let path = dir.join("snapshot.json");
        let mut file = OpenOptions::new()
            .read(true)
            .write(true)
            .create_new(true)
            .mode(0o600)
            .open(&path)
            .unwrap();
        write_verified(&mut file, original()).unwrap();
        let prior = fs::read(&path).unwrap();
        assert_eq!(parse(&prior), Ok(original()));
        assert_eq!(write_verified(&mut file, original()), Err(Error::Invalid));
        assert_eq!(fs::read(&path).unwrap(), prior);
        drop(file);
        fs::remove_dir_all(dir).unwrap();
    }

    #[cfg(target_os = "linux")]
    #[test]
    fn refuses_public_or_hardlinked_file_without_writing() {
        use std::fs::{self, OpenOptions};
        use std::os::unix::fs::{DirBuilderExt, OpenOptionsExt, PermissionsExt};
        let name = format!("jarvis-config-text-refuse-{}", std::process::id());
        let dir = std::env::temp_dir().join(name);
        let mut builder = fs::DirBuilder::new();
        builder.mode(0o700).create(&dir).unwrap();
        let path = dir.join("snapshot.json");
        let mut file = OpenOptions::new()
            .read(true)
            .write(true)
            .create_new(true)
            .mode(0o600)
            .open(&path)
            .unwrap();
        file.set_permissions(fs::Permissions::from_mode(0o644))
            .unwrap();
        assert_eq!(write_verified(&mut file, original()), Err(Error::Invalid));
        assert_eq!(file.metadata().unwrap().len(), 0);
        file.set_permissions(fs::Permissions::from_mode(0o600))
            .unwrap();
        let link = dir.join("other");
        fs::hard_link(&path, &link).unwrap();
        assert_eq!(write_verified(&mut file, original()), Err(Error::Invalid));
        assert_eq!(file.metadata().unwrap().len(), 0);
        fs::remove_file(link).unwrap();
        write_verified(&mut file, original()).unwrap();
        drop(file);
        fs::remove_dir_all(dir).unwrap();
    }
}
