import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from turnwise_arena import Config, load, project, run, save
from turnwise_arena.engine import MAX_ROUNDS
from turnwise_arena.games import GAMES
from turnwise_arena.records import MAX_BYTES, MAX_LINE

ROOT = Path(__file__).resolve().parents[1]


class CLITests(unittest.TestCase):
    def invoke(self, *args, data=b"", ok=True):
        proc = subprocess.run(
            [sys.executable, "-m", "turnwise_arena", *map(str, args)], input=data,
            cwd=ROOT, capture_output=True, timeout=15,
        )
        self.assertEqual(proc.returncode, 0 if ok else 2, proc.stderr)
        self.assertNotIn(b"Traceback", proc.stderr)
        # Match the universal newlines used by read_text() for the fixtures.
        return proc.stdout.decode().replace("\r\n", "\n")

    def test_run_save_replay_and_exclusive_write(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "run.json"
            raw = self.invoke("run", "sluice", "--seed", 91, "--order", "CAB", "--json",
                              "--save", path)
            self.assertEqual(raw, self.invoke("replay", path, "--json"))
            self.assertEqual(json.loads(raw), load(path))
            if os.name == "posix":
                self.assertEqual(path.stat().st_mode & 0o077, 0)
            self.invoke("run", "relay", "--save", path, ok=False)
            self.assertEqual(raw, path.read_text())
            seat = json.loads(self.invoke("replay", path, "--seat", 0, "--json"))
            self.assertEqual(seat, project(load(path), 0))
            self.assertNotIn("seed", str(seat))
            self.assertIn("Referee view", self.invoke("replay", path))
            self.assertIn("seat 0", self.invoke("replay", path, "--seat", 0))

    def test_stdio_exactly_matches_projected_views(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "record.json"
            raw = self.invoke("play", "relay", "--players", "echo,input,random",
                              "--order", "ACB", "--stdio", "--save", path, "--rounds", 3,
                              data=b'{"action":"0"}\n{"action":"1"}\n{"action":"2"}\n')
            messages = list(map(json.loads, raw.splitlines()))
            steps = project(load(path), 2)
            self.assertEqual(messages[:-1], [{"type": "observe", "view": s["view"]} for s in steps])
            self.assertEqual(messages[-1], {"type": "end", "result": steps[-1]["result"]})
            self.assertNotIn("seed", raw)
            self.assertNotIn("truth", raw.splitlines()[0])
            self.assertEqual([s["result"]["actions"][2] for s in steps], list("012"))

    def test_stdio_failure_codes(self):
        bad = [b"\xff", b"{}", b'{"action":"1","action":"2"}', b"null", b'{"action":true}',
               b'{"action":"9"}', b'{"action":0}', b'{"action":"0","extra":1}']
        raw = self.invoke("play", "lattice", "--stdio", "--failure", "fallback",
                          "--rounds", len(bad) + 1, data=b"\n".join(bad) + b"\n")
        msgs = list(map(json.loads, raw.splitlines()))
        results = [m["view"]["last"] for m in msgs[1:-1]] + [msgs[-1]["result"]]
        self.assertEqual([r["error"] for r in results],
                         ["malformed"] * 4 + ["invalid"] * 3 + ["malformed", "eof"])
        self.assertTrue(all(r["actions"][0] == "0" for r in results))
        self.invoke("play", "relay", "--stdio", data=b"illegal\n", ok=False)

    def test_line_limit_closes_input(self):
        raw = self.invoke("play", "relay", "--rounds", 2, "--stdio", "--failure", "fallback",
                          data=b"x" * MAX_LINE + b'\n{"action":"1"}\n')
        m0, m1, end = map(json.loads, raw.splitlines())
        self.assertIsNone(m0["view"]["last"])
        self.assertEqual(m1["view"]["last"]["error"], "malformed")
        self.assertEqual(end["result"]["error"], "eof")

    def test_manual_play_and_report(self):
        out = self.invoke("play", "sluice", "--rounds", 2, data=b"1\n0\n")
        self.assertIn("Final round", out)
        self.assertNotIn("private", out.split("Yours")[0])
        args = ("batch", "relay", "--rounds", 6, "--seed", 13, "--seeds", 2)
        self.assertIn("Paired gaps", self.invoke(*args))
        report = json.loads(self.invoke(*args, "--json"))
        self.assertEqual(len(report["matches"]), 12)

    def test_bad_inputs_exit_cleanly(self):
        for args in [("run", "relay", "--rounds", 0), ("run", "sluice", "--seed", "9" * 100),
                     ("run", "sluice", "--seat", 3), ("batch", "relay", "--seeds", 5000),
                     ("play", "relay", "--players", "random,random,random"),
                     ("run", "relay", "--players", "input,listen,listen"),
                     ("run", "relay", "--players", "a.py,listen,listen"),
                     ("run", "relay", "--order", "CAC")]:
            self.invoke(*args, ok=False)

    def test_reject_malformed_and_oversized_records(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "bad.json"
            for data in [b'{"schema":1,"schema":2}', b"[" * 3000, b"NaN", b"1e999",
                         b"9" * 9000, b"\xff", b" " * (MAX_BYTES + 1)]:
                path.write_bytes(data)
                self.invoke("replay", path, ok=False)
            if hasattr(os, "mkfifo"):
                fifo = Path(work) / "fifo"
                os.mkfifo(fifo)
                self.invoke("replay", fifo, ok=False)

    def test_maximum_match_fits_record_budget(self):
        with tempfile.TemporaryDirectory() as work:
            for game in GAMES:
                path = Path(work) / game
                cfg = Config(game, ("input", "random", "random"), rounds=MAX_ROUNDS,
                             failure="fallback")
                rec = run(cfg, lambda view: None)
                save(rec, path)
                self.assertLess(path.stat().st_size, MAX_BYTES)
                self.assertEqual(load(path), rec)

    def test_documented_version(self):
        version = self.invoke("--version").strip()
        for name in ("README.md", "README.zh-CN.md"):
            self.assertIn(f"`{version}`", (ROOT / name).read_text(encoding="utf-8"))
        changes = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8").splitlines()
        latest = next(line[3:] for line in changes if line.startswith("## "))
        self.assertEqual(version, f"turnwise {latest}")

    def test_published_fixture(self):
        example = ROOT / "examples" / "relay.json"
        self.assertEqual(self.invoke("run", "relay", "--rounds", 4, "--json"),
                         example.read_text())
        self.assertEqual(self.invoke("replay", example, "--json"), example.read_text())
        self.assertEqual(self.invoke("batch", "relay", "--players", "listen,listen,listen",
                                     "--rounds", 30, "--seeds", 10),
                         (ROOT / "examples" / "seat-control.txt").read_text())
