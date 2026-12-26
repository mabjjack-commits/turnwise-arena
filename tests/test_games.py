import itertools
import unittest

from turnwise_arena import Config, run
from turnwise_arena.games import DIGITS, GAMES, SEATS


class RuleTests(unittest.TestCase):
    def test_exhaustive_sluice_allocations(self):
        game = GAMES["sluice"]
        private = [{"value": x} for x in (1, 2, 3)]
        for supply, first, choices in itertools.product(
                range(2, 13), SEATS, itertools.product(DIGITS, repeat=3)):
            public = {"available": supply, "first": first}
            result, rewards = game.settle(public, private, {}, choices)
            requests = list(map(int, choices))
            granted = result["given"]
            self.assertEqual(sum(granted), min(supply, sum(requests)))
            self.assertEqual(sum(granted) + result["left"], supply)
            self.assertEqual(result["safe"], result["left"] >= 4)
            for s, g in enumerate(granted):
                self.assertTrue(0 <= g <= requests[s])
                expected = (s + 1) * g - 2 * (requests[s] - g) + 2 * result["safe"]
                self.assertEqual(rewards[s], expected)
                if g < requests[s]:
                    self.assertLessEqual(max(granted) - g, 1)

    def test_rotating_priority_and_shortfall(self):
        outcome, rewards = GAMES["sluice"].settle(
            {"available": 2, "first": 2}, [{"value": 1}] * 3, {}, ["2"] * 3)
        self.assertEqual(outcome, {"given": [1, 0, 1], "left": 0, "safe": False})
        self.assertEqual(rewards, [-1, -4, -1])

    def test_water_balance_over_time(self):
        for seed in range(30):
            record = run(Config("sluice", ("random",) * 3, seed, 40))
            stock = 7
            for f in record["frames"]:
                p = f["public"]
                self.assertEqual(p["opening"], stock)
                self.assertIn(p["rain"], range(2, 6))
                stock += p["rain"] - p["spill"]
                self.assertTrue(2 <= stock <= 12)
                self.assertEqual(stock, p["available"])
                stock -= sum(f["outcome"]["given"])
                self.assertEqual(stock, f["outcome"]["left"])

    def test_reserve_team_protects_four(self):
        for f in run(Config("sluice", ("reserve",) * 3, rounds=200))["frames"]:
            self.assertTrue(f["outcome"]["safe"])
            self.assertEqual(f["outcome"]["left"], max(4, f["public"]["available"] - 6))

    def test_all_votes_and_chairs(self):
        for chair, truth, choices in itertools.product(
                SEATS, DIGITS, itertools.product(DIGITS, repeat=3)):
            outcome, rewards = GAMES["relay"].settle(
                {"chair": chair}, [], {"truth": truth}, choices)
            vote = choices[chair] if len(set(choices)) == 3 else max(choices, key=choices.count)
            self.assertEqual(outcome, {"truth": truth, "vote": vote, "hit": vote == truth})
            self.assertEqual(rewards, [4 * (vote == truth) + (c == truth) for c in choices])

    def test_sensor_thresholds_and_miss_direction(self):
        for truth, roll, noise in itertools.product(SEATS, range(6), range(2)):
            def sample(key, size):
                return {"truth": truth, "sensor": roll, "noise": noise}[key.split("/")[0]]

            _, private, hidden = GAMES["relay"].deal(1, None, sample)
            self.assertEqual(hidden["truth"], str(truth))
            for s in SEATS:
                signal = truth if roll < 5 - s else (truth + noise + 1) % 3
                self.assertEqual(private[s], {"signal": str(signal)})

    def test_lattice_transitions(self):
        game = GAMES["lattice"]
        for charge, actions in itertools.product(SEATS, itertools.product(DIGITS, repeat=3)):
            public, _, _ = game.deal(1, {"charge": charge}, lambda k, n: 0)
            result, rewards = game.settle(public, [{"cost": i} for i in (1, 2, 3)], {}, actions)
            efforts = list(map(int, actions))
            lit = sum(efforts) >= 3 - charge
            self.assertEqual(result["lit"], lit)
            self.assertEqual(result["charge"], min(2, charge + 1) if lit else max(0, charge - 1))
            self.assertEqual(rewards, [4 * lit - (i + 1) * efforts[i] for i in SEATS])

    def test_rota_sustains_light_and_rest_stalls(self):
        for policy, expected in [("rota", True), ("rest", False)]:
            frames = run(Config("lattice", (policy,) * 3))["frames"]
            for f in frames:
                self.assertEqual(f["outcome"]["lit"], expected)
                if expected:
                    self.assertEqual(f["outcome"]["effort"], f["public"]["needed"])
