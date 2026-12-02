# SPDX-License-Identifier: AGPL-3.0-only
import hashlib
import json
import unittest
from decimal import Decimal

from tihulu_jarvis.orbit_model import parse_model
from tihulu_jarvis.voice.m1 import Hold


MODEL = b'''{"model":"fixed-central-mass","frame":"central-inertial-xy","units":"normalized",
"mu":1,"epoch":0,"end_time":51,"states":[[1,0,0,1],[4,0,0,0.5]]}'''


class OrbitModelTests(unittest.TestCase):
    def test_explicit_states_and_digest_are_bound_to_the_exact_bytes(self):
        reviewed = parse_model(MODEL)
        self.assertEqual((reviewed.mu, reviewed.epoch, reviewed.end_time), (1, 0, 51))
        self.assertEqual(reviewed.states, ((1, 0, 0, 1), (4, 0, 0, Decimal("0.5"))))
        self.assertEqual(reviewed.source_sha256, hashlib.sha256(MODEL).hexdigest())
        self.assertNotEqual(reviewed.source_sha256, parse_model(MODEL + b"\n").source_sha256)

    def test_ambiguous_incomplete_or_unusable_states_are_rejected(self):
        for key in json.loads(MODEL):
            obj = json.loads(MODEL)
            del obj[key]
            with self.subTest(missing=key), self.assertRaisesRegex(Hold, "orbit_invalid_model"):
                parse_model(json.dumps(obj).encode())
        for old, new in ((b'"mu":1', b'"mu":1,"mu":1'), (b'"mu":1', b'"mu":true'),
                         (b'"mu":1', b'"mu":0'), (b'"mu":1', b'"mu":NaN'),
                         (b'normalized', b'unknown'), (b'central-inertial-xy', b'unknown'),
                         (b'fixed-central-mass', b'unknown'), (b'51', b'-1'),
                         (b'[4,0,0,0.5]', b'[4,0,0]'), (b'[1,0,0,1]', b'[0,0,0,1]'),
                         (b'0.5', b'1e400'), (b'0.5', b'1e-500'), (b'0.5', b'"0.5"'),
                         (b'0.5', b'1.79769313486231576e308'), (b'0.5', b'2.22507385850720138e-308')):
            with self.subTest(value=new), self.assertRaisesRegex(Hold, "orbit_invalid_model"):
                parse_model(MODEL.replace(old, new))
        with self.assertRaisesRegex(Hold, "orbit_invalid_model"):
            parse_model(b"SIMPLE  =                    T" + b"\x00" * 100)
