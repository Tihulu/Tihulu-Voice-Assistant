# SPDX-License-Identifier: AGPL-3.0-only
import unittest
from dataclasses import replace
from tihulu_jarvis import profiles
from capabilities import CAPABILITIES, simulate
from engine_inventory import EngineEvidence, Inventory
from gateway import Context, FixtureGateway, Refused
from science_research import SCIENCE_TOOLS, propose, route_info


def args_for(intent):
    _, _, _, fields, _ = route_info(intent)
    values = {"artifact": "recipe1", "digest": "a" * 64,
              "output": "staged1", "query_digest": "b" * 64,
              "model_digest": "c" * 64, "config_digest": "d" * 64}
    return tuple((key, values[key]) for key in fields)


class ScienceResearchTests(unittest.TestCase):
    def setUp(self):
        self.ctx = Context("task", "session", "profile", 1, "route",
                           "LOCAL_ONLY", True)
        self.online = replace(self.ctx, offline=False, public_opt_in=True)

    def gateway(self, call, ctx, actions):
        target = call.request(ctx).target
        return FixtureGateway(ctx, tuple(profiles.Rule(action, (target,), "allow")
                                         for action in actions),
                              clock=profiles.PolicyClock())

    def test_catalog_is_closed_and_all_proposals_use_existing_gateway(self):
        self.assertEqual(len(SCIENCE_TOOLS), 123)
        for intent, tool in SCIENCE_TOOLS.items():
            with self.subTest(intent=intent):
                call = propose(intent, "fixture-v1", args_for(intent))
                self.assertIn((tool.adapter, tool.operation), CAPABILITIES)
                _, action, _, _, state = route_info(intent)
                self.assertEqual(state, "PROPOSED_ACTIVATION_HOLD")
                ctx = self.online if action == "research" else self.ctx
                actions = (("external_network",) if action == "research" else
                           ("filesystem_read", "host_shell") if action == "document_engine" else
                           ("filesystem_read", "filesystem_write", "host_shell"))
                g = self.gateway(call, ctx, actions)
                grant = g.fixture_grant("one", call.request(ctx), 30)
                self.assertEqual(simulate(g, grant, ctx, call)[0], "SIMULATED_ONLY")
                with self.assertRaises(Refused):
                    simulate(g, grant, ctx, call)

    def test_local_science_never_accepts_cloud_actor_or_missing_ceiling(self):
        for intent in SCIENCE_TOOLS:
            _, action, _, _, _ = route_info(intent)
            if action == "research":
                continue
            call = propose(intent, "fixture-v1", args_for(intent))
            actions = (("filesystem_read", "host_shell") if action == "document_engine"
                       else ("filesystem_read", "filesystem_write", "host_shell"))
            for missing in actions:
                g = self.gateway(call, self.ctx, tuple(a for a in actions if a != missing))
                with self.assertRaises(Refused):
                    g.fixture_grant("one", call.request(self.ctx), 30)
            g = self.gateway(call, self.ctx, actions)
            with self.assertRaises(Refused):
                g.fixture_grant("cloud", call.request(self.ctx, actor="cloud"), 30)
            ctx = replace(self.ctx, mode="CLOUD_CHAT")
            with self.assertRaises(Refused):
                self.gateway(call, ctx, actions).fixture_grant("host", call.request(ctx), 30)

    def test_public_search_needs_online_and_local_opt_in(self):
        for intent in SCIENCE_TOOLS:
            if route_info(intent)[1] != "research":
                continue
            call = propose(intent, "fixture-v1", args_for(intent))
            for ctx in (self.ctx, replace(self.ctx, offline=False)):
                with self.assertRaises(Refused):
                    self.gateway(call, ctx, ("external_network",)).fixture_grant(
                        "one", call.request(ctx), 30)
            g = self.gateway(call, self.online, ("external_network",))
            with self.assertRaises(Refused):
                g.fixture_grant("cloud", call.request(self.online, actor="cloud"), 30)
            req = replace(call.request(self.online), classification="private")
            with self.assertRaises(Refused):
                g.fixture_grant("private", req, 30)

    def test_no_raw_code_unregistered_tool_or_source_overwrite(self):
        for intent in ("execute_manim_code", "yade_execute_code", "shell", "download",
                       "ibm_quantum_submit", "unknown", None):
            with self.assertRaises(Refused):
                propose(intent, "fixture-v1", ())
        args = args_for("math_animation")
        for invalid in (args + (("code", "print(1)"),),
                        (("artifact", "/tmp/script.py"), *args[1:]),
                        (*args[:2], ("output", "recipe1")),
                        (args[0], ("digest", "not-digest"), args[2])):
            with self.assertRaises(Refused):
                propose("math_animation", "fixture-v1", invalid)

    def test_grant_cannot_change_engine_version_recipe_or_output(self):
        call = propose("math_animation", "fixture-v1", args_for("math_animation"))
        g = self.gateway(call, self.ctx, ("filesystem_read", "filesystem_write", "host_shell"))
        grant = g.fixture_grant("one", call.request(self.ctx), 30)
        for changed in (
            propose("granular_simulation", "fixture-v1", call.args),
            replace(call, version="fixture-v2"),
            replace(call, args=(call.args[0], ("digest", "c" * 64), call.args[2])),
            replace(call, args=(*call.args[:2], ("output", "staged2"))),
        ):
            with self.assertRaisesRegex(Refused, "request_mismatch"):
                simulate(g, grant, self.ctx, changed)
        self.assertEqual(simulate(g, grant, self.ctx, call)[0], "SIMULATED_ONLY")

    def test_observatory_queries_cannot_replay_across_services(self):
        call = propose("eso_observations", "fixture-v1", args_for("eso_observations"))
        g = self.gateway(call, self.online, ("external_network",))
        grant = g.fixture_grant("one", call.request(self.online), 30)
        for intent in ("eso_catalogues", "esa_sky", "gaia_catalogue",
                       "euclid_catalogue", "jpl_ephemeris", "mpc_observations",
                       "scix_citations", "arxiv_search", "mast_observations"):
            changed = propose(intent, "fixture-v1", args_for(intent))
            with self.assertRaisesRegex(Refused, "request_mismatch"):
                simulate(g, grant, self.online, changed)
        self.assertEqual(simulate(g, grant, self.online, call)[0], "SIMULATED_ONLY")

    def test_remote_sky_model_is_not_offline_engine_and_no_unbounded_download(self):
        self.assertEqual(route_info("eso_sky_model")[1:3], ("research", "public"))
        self.assertEqual(route_info("eso_reduction")[1:3], ("application_engine", "private"))
        for intent in ("eso_sky_model", "esa_sky", "jpl_ephemeris"):
            with self.assertRaises(Refused):
                propose(intent, "fixture-v1", (("url", "https://example.org/"),))
        for intent in ("download_all", "submit_observation_block", "upload_gaia_table",
                       "proprietary_archive_login"):
            with self.assertRaises(Refused):
                propose(intent, "fixture-v1", ())

    def test_inventory_never_claims_science_runtime_available(self):
        for intent in SCIENCE_TOOLS:
            call = propose(intent, "fixture-v1", args_for(intent))
            self.assertEqual(Inventory(()).readiness(call), "not_detected")
            evidence = EngineEvidence(call.adapter, call.version, call.operation,
                                      True, True, True)
            self.assertEqual(Inventory((evidence,)).readiness(call),
                             "fixture_tested_activation_hold")


    def test_qfits_and_dpuser_are_private_review_only(self):
        from on_demand_engines import discover
        for intent, adapter in (("qfitsview_fits_view", "qfitsview"),
                                ("qfitsview_cube_view", "qfitsview"),
                                ("dpuser_analysis", "dpuser")):
            tool, action, classification, fields, state = route_info(intent)
            self.assertEqual((tool.adapter, action, classification, fields, state),
                             (adapter, "application_engine", "private",
                              ("artifact", "digest", "output"), "PROPOSED_ACTIVATION_HOLD"))
            self.assertEqual(discover(intent)[1], adapter)
            args = args_for(intent)
            for field in ("command", "script", "xpa_target", "filename", "url"):
                with self.assertRaises(Refused):
                    propose(intent, "fixture-v1", args + ((field, "unreviewed"),))
        for intent in ("qfitsview_exec", "dpuser_shell", "dpuser_run_script"):
            with self.assertRaises(Refused):
                propose(intent, "fixture-v1", ())


if __name__ == "__main__":
    unittest.main()
