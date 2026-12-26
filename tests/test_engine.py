import copy
import itertools
import statistics
import unittest

from turnwise_arena import ArenaError, Config, batch, project, run, verify
from turnwise_arena.engine import MAX_SEED
from turnwise_arena.games import GAMES


class EngineTests(unittest.TestCase):
    def test_seed_repeatability_and_round_prefix(self):
        for game in GAMES:
            cfg = Config(game, ("random",) * 3)
            original = run(cfg)
            self.assertEqual(run(cfg), original)
            self.assertEqual(verify(original), original)
            shorter = run(Config(game, cfg.players, rounds=6))
            self.assertEqual(shorter["frames"], original["frames"][:6])
            changed = run(Config(game, cfg.players, seed=8))
            self.assertNotEqual([f["private"] for f in original["frames"]],
                                [f["private"] for f in changed["frames"]])

    def test_event_and_player_streams_do_not_move_together(self):
        base = run(Config("relay", ("random", "echo", "anchor")))
        other = run(Config("relay", ("random", "random", "listen"), order="BCA"))
        for f, g in zip(base["frames"], other["frames"]):
            self.assertEqual(f["actions"][0], g["actions"][2])
            self.assertEqual(f["private"], g["private"])
            self.assertEqual(f["hidden"], g["hidden"])

    def test_player_has_only_own_information_and_no_pending_action(self):
        keys = {
            "sluice": ({"opening", "rain", "spill", "available", "first"},
                       {"value"}, {"left", "given", "safe"}),
            "relay": ({"chair", "accuracy_in_six"}, {"signal"}, {"truth", "vote", "hit"}),
            "lattice": ({"charge", "needed", "first"}, {"cost"}, {"effort", "lit", "charge"}),
        }
        for game, spec in GAMES.items():
            public, private, outcome = keys[game]
            for seat, order in enumerate(("ABC", "BAC", "BCA")):
                seen = []

                def observer(view):
                    seen.append(view)
                    return "1"

                rec = run(Config(game, ("input",) + spec.policies[1:], order=order), observer)
                projection = project(rec, seat)
                self.assertEqual(seen, [s["view"] for s in projection])
                for i, view in enumerate(seen):
                    self.assertEqual(set(view), {"game", "seat", "round", "legal", "score",
                                                 "private", "public", "last"})
                    self.assertEqual(view["seat"], seat)
                    self.assertEqual(set(view["public"]), public)
                    self.assertEqual(set(view["private"]), private)
                    self.assertEqual(view["private"], rec["frames"][i]["private"][seat])
                    if i == 0:
                        self.assertIsNone(view["last"])
                    else:
                        self.assertEqual(view["last"], projection[i - 1]["result"])
                        self.assertEqual(set(view["last"]),
                                         {"actions", "outcome", "score", "error", "reward"})
                        self.assertEqual(set(view["last"]["outcome"]), outcome)
                self.assertEqual(verify(rec), rec)

    def test_mutating_view_cannot_modify_referee_or_other_players(self):
        def mutate(view):
            view["legal"].clear()
            view["private"].clear()
            view["public"]["accuracy_in_six"][1] = 0
            if view["last"]:
                view["last"]["actions"].clear()
                view["last"]["outcome"]["truth"] = "999"
            return "2"

        cfg = Config("relay", ("input", "echo", "listen"))
        self.assertEqual(run(cfg, mutate), run(cfg, lambda view: "2"))

    def test_invalid_decisions_and_failures(self):
        players = ("input", "listen", "random")
        for bad in [2, True, False, " 1", "X", "", None, ["0"], {"action": "1"}]:
            with self.assertRaisesRegex(ArenaError, "round 1 seat 0: input failed"):
                run(Config("relay", players), lambda v: bad)
            rec = run(Config("relay", players, failure="fallback"), lambda v: bad)
            self.assertEqual(rec["frames"][0]["actions"][0], "0")
            self.assertEqual(rec["frames"][0]["errors"], ["invalid", None, None])
            self.assertEqual(verify(rec), rec)

        def broken(view):
            raise RuntimeError("private data")

        rec = run(Config("relay", players, failure="fallback"), broken)
        self.assertNotIn("private data", str(rec))
        self.assertEqual(rec["frames"][0]["errors"][0], "adapter")
        self.assertEqual(verify(rec), rec)

    def test_bad_configuration(self):
        for kw in ({"seed": -1}, {"seed": MAX_SEED + 1}, {"rounds": 501},
                   {"rounds": 0}, {"rounds": True}, {"order": "BBA"}, {"order": "ABCD"},
                   {"players": ("input", "input", "random")}, {"failure": "guess"},
                   {"players": ("random",)}, {"players": ("exec", "listen", "echo")}):
            with self.assertRaises(ArenaError):
                Config("relay", **kw)
        with self.assertRaises(ArenaError):
            run(Config("relay", ("input", "listen", "anchor")))
        with self.assertRaises(ArenaError):
            run(Config("relay"), lambda v: "0")
        with self.assertRaises(ArenaError):
            project(run(Config("relay")), -1)

    def test_replay_detects_tampering_and_types(self):
        original = run(Config("relay"))
        for field, value in (
                ("round", True), ("public", {}), ("private", []), ("errors", ["eof"] * 3),
                ("actions", ["0"] * 3), ("rewards", [False] * 3), ("hidden", {}),
                ("outcome", {"vote": "0", "truth": "1", "hit": 0}), ("scores", [0.0] * 3)):
            rec = copy.deepcopy(original)
            rec["frames"][0][field] = value
            with self.assertRaisesRegex(ArenaError, "round 1"):
                verify(rec)
        for bad in ({}, None, [], {**original, "totals": []}, {**original, "frames": []},
                    {**original, "schema": "unknown"}, {**original, "unexpected": None}):
            with self.assertRaises(ArenaError):
                verify(bad)


class BatchTests(unittest.TestCase):
    def test_complete_permutations_and_paired_aggregation(self):
        report = batch(Config("sluice", seed=11, rounds=9), 4)
        blocks = []
        for seed in range(11, 15):
            matches = [m for m in report["matches"] if m["seed"] == seed]
            self.assertEqual(sorted(m["order"] for m in matches),
                             ["".join(p) for p in itertools.permutations("ABC")])
            for row in matches:
                rec = run(Config("sluice", seed=seed, rounds=9, order=row["order"]))
                self.assertEqual(row["scores"], dict(zip(row["order"], rec["totals"])))
            blocks.append(statistics.mean(m["scores"]["A"] - m["scores"]["B"] for m in matches))
        gap = report["paired_differences"]["A-B"]
        self.assertAlmostEqual(gap["mean"], statistics.mean(blocks), places=5)
        self.assertAlmostEqual(gap["sd"], statistics.pstdev(blocks), places=5)
        self.assertEqual(report, batch(Config("sluice", seed=11, rounds=9), 4))

    def test_identical_policies_balance_out_despite_seat_effect(self):
        report = batch(Config("relay", ("listen",) * 3, rounds=30), 10)
        self.assertEqual(report["players"]["A"]["seat_means"], [122.1, 117.7, 113.9])
        for player in report["players"].values():
            self.assertEqual(player["score"]["mean"], 117.9)
        for gap in report["paired_differences"].values():
            self.assertEqual(gap["sd"], 0)
            self.assertEqual(gap["mean"], 0)

    def test_fresh_adapter_per_match_and_counted_failures(self):
        starts = []

        def factory():
            turns = []

            def choose(view):
                turns.append(view["round"])
                if len(turns) == 1:
                    starts.append(view["seat"])
                    return "bad"
                return view["private"]["signal"]

            return choose

        cfg = Config("relay", ("listen", "input", "echo"), failure="fallback")
        report = batch(cfg, 3, adapter_factory=factory)
        self.assertEqual(sorted(starts), [0] * 6 + [1] * 6 + [2] * 6)
        self.assertEqual(report["failures"], {"invalid": 18})
        for match in report["matches"]:
            self.assertEqual(match["failures"], {"invalid": 1})
        with self.assertRaises(ArenaError):
            batch(Config("relay", cfg.players), 1, adapter_factory=factory)

    def test_batch_limits_and_forbidden_inputs(self):
        for cfg, seeds in [(Config("relay"), 0), (Config("relay"), 1001),
                           (Config("relay", rounds=500), 41), (Config("relay", seed=MAX_SEED), 2),
                           (Config("relay", ("input", "listen", "echo")), 1)]:
            with self.assertRaises(ArenaError):
                batch(cfg, seeds)
