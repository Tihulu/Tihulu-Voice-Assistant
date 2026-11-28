// SPDX-License-Identifier: AGPL-3.0-only
use jarvis_core::acp_json_guard::{guard, Error, MAX_DEPTH, MAX_LINE, MAX_STRUCTURAL};

#[test]
fn quoted_brackets_and_escaped_quotes_do_not_consume_depth() {
    let line = br#"{"text":"[ { \" } ] \\","id":1}"#;
    assert_eq!(guard(line).unwrap().as_str().as_bytes(), line);
}

#[test]
fn depth_limit_is_exact() {
    let good = format!(
        "{{\"x\":{}0{}}}",
        "[".repeat(MAX_DEPTH - 1),
        "]".repeat(MAX_DEPTH - 1)
    );
    assert!(guard(good.as_bytes()).is_ok());
    let bad = format!(
        "{{\"x\":{}0{}}}",
        "[".repeat(MAX_DEPTH),
        "]".repeat(MAX_DEPTH)
    );
    assert!(matches!(guard(bad.as_bytes()), Err(Error::Depth)));
}

#[test]
fn malformed_nesting_and_unterminated_strings_refused() {
    for line in [
        b"{[}]".as_slice(),
        b"{",
        b"{\"x\":\"unterminated}",
        b"[]",
        b"{}]",
        b" ",
    ] {
        assert!(matches!(guard(line), Err(Error::Structure)));
    }
}

#[test]
fn invalid_encoding_and_raw_controls_refused() {
    for line in [b"{\x00}".as_slice(), b"{}\n", b"{\"x\":\"\t\"}", b"{}\r"] {
        assert!(matches!(guard(line), Err(Error::Control)));
    }
    assert!(matches!(guard(b"{\xff}"), Err(Error::Utf8)));
    assert!(guard(b"\t{} ").is_ok());
}

#[test]
fn length_and_structural_limits_are_bounded() {
    assert!(matches!(
        guard(&vec![b'x'; MAX_LINE + 1]),
        Err(Error::Length)
    ));
    let bad = format!("{{\"x\":[{}0]}}", "0,".repeat(MAX_STRUCTURAL));
    assert!(matches!(guard(bad.as_bytes()), Err(Error::Limit)));
}

#[test]
fn guard_is_not_a_json_parser_or_authorization() {
    // Grammar, duplicate keys and escapes still require a real parser.
    for line in [
        b"{nonsense}".as_slice(),
        br#"{"id":1,"id":2}"#,
        br#"{"x":"\q"}"#,
    ] {
        assert!(guard(line).is_ok());
    }
}
