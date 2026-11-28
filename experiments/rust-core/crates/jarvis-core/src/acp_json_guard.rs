// SPDX-License-Identifier: AGPL-3.0-only
//! Resource guard before a future reviewed JSON parser. Never accepts a
//! message as valid JSON, never extracts an action or grants authority.
pub const MAX_DEPTH: usize = 24;
pub const MAX_LINE: usize = crate::acp_framing::MAX_LINE;
pub const MAX_STRUCTURAL: usize = 8192;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error {
    Length,
    Utf8,
    Control,
    Depth,
    Structure,
    Limit,
}

/// Borrowed, bounded input only. Its constructor checks lexical resource
/// bounds, not JSON grammar, number types, Unicode escapes or duplicate keys.
pub struct GuardedLine<'a>(&'a str);

impl<'a> GuardedLine<'a> {
    pub fn as_str(&self) -> &'a str {
        self.0
    }
}

pub fn guard(bytes: &[u8]) -> Result<GuardedLine<'_>, Error> {
    if bytes.is_empty() || bytes.len() > MAX_LINE {
        return Err(Error::Length);
    }
    let text = std::str::from_utf8(bytes).map_err(|_| Error::Utf8)?;
    let mut stack = [0; MAX_DEPTH];
    let mut depth = 0;
    let mut structural = 0;
    let mut quoted = false;
    let mut escaped = false;
    for &byte in bytes {
        if (byte < 32 && byte != b'\t') || byte == 127 {
            return Err(Error::Control);
        }
        if quoted {
            if byte == b'\t' {
                return Err(Error::Control);
            }
            if escaped {
                escaped = false;
            } else if byte == b'\\' {
                escaped = true;
            } else if byte == b'"' {
                quoted = false;
            }
            continue;
        }
        match byte {
            b'{' | b'[' => {
                if depth == MAX_DEPTH {
                    return Err(Error::Depth);
                }
                stack[depth] = byte;
                depth += 1;
            }
            b'}' | b']' => {
                if depth == 0 {
                    return Err(Error::Structure);
                }
                depth -= 1;
                if !matches!((stack[depth], byte), (b'{', b'}') | (b'[', b']')) {
                    return Err(Error::Structure);
                }
            }
            b'"' => quoted = true,
            _ => {}
        }
        if matches!(byte, b'{' | b'[' | b'}' | b']' | b',' | b':' | b'"') {
            structural += 1;
            if structural > MAX_STRUCTURAL {
                return Err(Error::Limit);
            }
        }
    }
    if quoted || escaped || depth != 0 {
        return Err(Error::Structure);
    }
    if !text.trim_matches([' ', '\t']).starts_with('{')
        || !text.trim_matches([' ', '\t']).ends_with('}')
    {
        return Err(Error::Structure);
    }
    Ok(GuardedLine(text))
}
