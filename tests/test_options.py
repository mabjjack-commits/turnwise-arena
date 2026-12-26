"""Exercise public CLI parsing before any private data can be emitted."""

import itertools
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

from turnwise_arena import __version__, load, project
from turnwise_arena.cli import _parser

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "examples/split-vote.json"


class OptionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.record = self.folder / "referee.json"
        self.html = self.folder / "seat.html"

    def invoke(self, *args, ok=False):
        result = subprocess.run([sys.executable, "-m", "turnwise_arena", *map(str, args)],
                                cwd=ROOT, input=b'{"action":"1"}\n', capture_output=True,
                                timeout=15)
        self.assertEqual(result.returncode, 0 if ok else 2, result.stderr)
        self.assertNotIn(b"Traceback", result.stderr)
        if not ok:
            self.assertEqual(result.stdout, b"")
            for marker in (b'"private"', b'"hidden"', b'"signal"', b'"scores"', b'"views"'):
                self.assertNotIn(marker, result.stderr)
            self.assertEqual(list(self.folder.iterdir()), [])
        return result

    def test_seat_rejected_across_all_three_commands(self):
        # The audited regression was last-value-wins in either argument order.
        for a, b in ((2, 0), (0, 2), (0, 0), (1, 1), (2, 2)):
            for args in (
                ("report", "--seat", a, FIXTURE, "-o", self.html, f"--seat={b}"),
                ("replay", f"--seat={a}", FIXTURE, "--json", "--seat", b),
                ("run", "relay", "--seat", a, "--save", self.record, f"--seat={b}", "--json"),
            ):
                with self.subTest(args=args):
                    self.assertIn(b"only be specified once", self.invoke(*args).stderr)

    def test_report_modes_are_exclusive_even_when_repeated(self):
        modes = (("--seat=0",), ("--omniscient",), ("--comparison",))
        for left, right in itertools.product(modes, repeat=2):
            with self.subTest(left=left, right=right):
                proc = self.invoke("report", *left, FIXTURE, f"--output={self.html}", *right)
                # A comparison supplied with a match must fail during parsing,
                # before the format or existence of the input is checked.
                self.assertIn(b"argument --", proc.stderr)
        for bad in ("--omniscient=true", "--omniscient=0", "--comparison=false", "--seat="):
            self.invoke("report", FIXTURE, bad, "-o", self.html)
        self.invoke("report", "missing.json", "--seat=2", "--seat=0", "-o", self.html)

    def test_output_aliases_share_one_destination(self):
        other = self.folder / "second.html"
        for flags in (
            ("-o", self.html, f"--output={other}"),
            ("--output", self.html, f"-o{other}"),
            (f"-o{self.html}", "-o", self.html),
            (f"--output={self.html}", "--output", self.html),
        ):
            with self.subTest(flags=flags):
                p = self.invoke("report", FIXTURE, "--omniscient", *flags)
                self.assertIn(b"only be specified once", p.stderr)

    def test_duplicate_single_values_and_flags_rejected_before_running(self):
        common = [
            ("--seed=7", "--seed", 7),
            ("--rounds", 12, "--rounds=1"),
            ("--players", "listen,echo,anchor", "--players=listen,random,listen"),
        ]
        for command in ("run", "play", "batch", "replay"):
            cases = [] if command == "replay" else list(common)
            if command in ("run", "play"):
                cases += [("--order=ABC", "--order", "CBA"),
                          ("--save", self.record, f"--save={self.folder / 'other.json'}")]
            if command == "play":
                cases += [("--failure=abort", "--failure", "fallback"), ("--stdio", "--stdio")]
            else:
                cases += [("--json", "--json")]
            if command == "batch":
                cases += [("--seeds", 10, "--seeds=1")]
            for flags in cases:
                with self.subTest(command=command, flags=flags):
                    p = self.invoke(command, FIXTURE if command == "replay" else "relay", *flags)
                    self.assertIn(b"only be specified once", p.stderr)

    def test_single_seat_payload_and_full_referee_save_remain_distinct(self):
        for seat in range(3):
            out = self.folder / f"seat-{seat}.html"
            self.invoke("report", f"--seat={seat}", FIXTURE, f"-o{out}", ok=True)
            source = out.read_text(encoding="utf-8")
            block = re.search(r'<script id="payload" type="application/json">(.*?)</script>', source)
            expected = project(load(FIXTURE), seat)
            self.assertEqual(json.loads(block[1]), {"views": [expected]})
            for marker in ('"seed":', '"private":[', '"roster":', '"hidden":', '"scores":'):
                self.assertNotIn(marker, source)
            self.assertEqual(json.loads(self.invoke("replay", FIXTURE, "--seat", seat,
                                                     "--json", ok=True).stdout), expected)
        self.invoke("report", FIXTURE, "--omniscient", "--output", self.html, ok=True)
        self.assertIn("Omniscient · all private draws", self.html.read_text(encoding="utf-8"))
        result = self.invoke("run", "relay", "--seat=0", "--json", "--rounds=1",
                             f"--save={self.record}", ok=True)
        full = load(self.record)
        self.assertEqual(len(full["frames"][0]["private"]), 3)
        self.assertEqual(json.loads(result.stdout), project(full, 0))

    def test_parser_reuse_and_version(self):
        parser = _parser()
        for seat in range(3):
            parsed = parser.parse_args(["replay", str(FIXTURE), "--seat", str(seat)])
            self.assertEqual(parsed.seat, seat)
        version = self.invoke("--version", ok=True)
        self.assertEqual(version.stdout.decode().strip(), "turnwise " + __version__)
