# SPDX-License-Identifier: AGPL-3.0-only
import unittest
from pathlib import Path

from test_acp_cancel import ready
from test_acp_permission import request, wire

VECTORS = Path(__file__).with_name("cancel_wire_vectors.tsv")


class CancelWireParity(unittest.TestCase):
    def test_shared_exact_wire_vectors(self):
        rows = VECTORS.read_text(encoding="ascii").splitlines()
        self.assertEqual(rows[0], "case\tpermission_id\tline_1\tline_2")
        names = []
        for row in rows[1:]:
            case, ident, *expected = row.split("\t")
            names.append(case)
            c, source = ready()
            if case in ("permission_later", "repeat_stop"):
                c.cancel(source)
            if case in ("owner_cancel", "repeat_stop"):
                decision = c.cancel(source)
            elif case in ("permission_first", "permission_later"):
                data = request()
                data["id"] = int(ident)
                decision = c.receive(source, wire(data))
            else:
                self.fail("unknown shared vector")
            with self.subTest(case=case):
                self.assertEqual(decision.outbound, tuple(
                    (line + "\n").encode("ascii") for line in expected if line != "-"
                ))
        self.assertEqual(names, [
            "owner_cancel", "permission_first", "permission_later", "repeat_stop",
        ])


if __name__ == "__main__":
    unittest.main()
