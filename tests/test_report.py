import base64
import copy
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from turnwise_arena import ArenaError, Config, batch, project, run
from turnwise_arena.games import GAMES
from turnwise_arena.records import MAX_BYTES
from turnwise_arena.report import _safe_json, export_html, render_html

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "examples" / "relay.json"


class Scripts(HTMLParser):
    def __init__(self, document):
        super().__init__()
        self.blocks = []
        self.attrs = []
        self.feed(document)
        self.close()

    def handle_starttag(self, name, attrs):
        self.attrs.extend(attrs)
        if name == "script":
            self.blocks.append("")

    def handle_data(self, data):
        if self.lasttag == "script" and self.blocks:
            self.blocks[-1] += data


def payload(html):
    return json.loads(Scripts(html).blocks[0])


class PrivacyTests(unittest.TestCase):
    def test_single_source_is_exact_projection_for_every_game_and_seat(self):
        for name in GAMES:
            record = run(Config(name, order="CAB", seed=3198576042))
            for seat in range(3):
                doc = render_html(record, seat=seat)
                self.assertEqual(payload(doc), {"views": [project(record, seat)]})
                for forbidden in ('"config"', '"seed"', '3198576042', '"roster"',
                                  '"hidden"', '"rewards"', '"scores"', '"players"'):
                    self.assertNotIn(forbidden, doc)
                for policy in GAMES[name].policies:
                    self.assertNotIn('"' + policy + '"', doc)

    def test_unseen_differences_cannot_change_one_byte_of_html(self):
        # Find distinct private draws yielding identical public/own histories.
        seen = {}
        for seed in range(100):
            record = run(Config("relay", ("anchor",) * 3, seed, 1))
            key = json.dumps(project(record, 2), sort_keys=True)
            other = seen.get(key)
            if other and other["frames"][0]["private"] != record["frames"][0]["private"]:
                self.assertEqual(render_html(other, seat=2), render_html(record, seat=2))
                self.assertNotEqual(render_html(other, omniscient=True),
                                    render_html(record, omniscient=True))
                return
            seen[key] = record
        self.fail("test failed to find two indistinguishable histories")

    def test_private_adapter_error_visible_only_to_that_seat(self):
        record = run(Config("relay", ("input", "listen", "echo"),
                            failure="fallback", order="BAC"), lambda v: ["1"])
        self.assertIn('"error":"invalid"', render_html(record, seat=1))
        self.assertNotIn('"error":"invalid"', render_html(record, seat=0))
        full = payload(render_html(record, omniscient=True))
        self.assertEqual(full["views"], [project(record, i) for i in range(3)])
        self.assertEqual(full["roster"], ["B · listen", "A · input", "C · echo"])
        self.assertEqual(full["seed"], 7)

    def test_playable_split_vote_fixture(self):
        cfg = Config("relay", ("listen", "listen", "random"), seed=297, rounds=6, order="BAC")
        record = json.loads((ROOT / "examples" / "split-vote.json").read_text())
        self.assertEqual(record, run(cfg))
        self.assertEqual(record["frames"][0]["rewards"][2], 0)
        step = payload(render_html(record, seat=2))["views"][0][0]
        hypothetical = step["result"]["actions"][:2] + ["1"]
        out, rewards = GAMES["relay"].settle(step["view"]["public"], [],
                                             record["frames"][0]["hidden"], hypothetical)
        self.assertEqual((out["vote"], rewards[2]), ("1", 5))

    def test_modes_fail_closed(self):
        record = run(Config("lattice"))
        for kwargs in ({}, {"seat": False}, {"seat": 3}, {"seat": -1}, {"omniscient": 1},
                       {"seat": 0, "omniscient": True}, {"seat": 0, "comparison": True},
                       {"comparison": True, "omniscient": True}, {"comparison": True}):
            with self.assertRaises(ArenaError):
                render_html(record, **kwargs)
        with self.assertRaises(ArenaError):
            render_html(batch(Config("relay"), 1), seat=0)

    def test_verify_before_redacting_tampered_fields(self):
        for key, bad in (("actions", ["0", "9", "1"]), ("round", True), ("hidden", {}),
                         ("scores", [1, 1, 1]), ("outcome", {"truth": "0"}),
                         ("private", [{"signal": "2"}, {"signal": "2"}, {"signal": "0"}])):
            data = json.loads(FIXTURE.read_text())
            data["frames"][0][key] = bad
            with self.assertRaises(ArenaError):
                render_html(data, seat=0)


class ComparisonTests(unittest.TestCase):
    def test_comparison_preserves_each_order_but_no_raw_seeds(self):
        for game in GAMES:
            data = batch(Config(game, seed=2183919874), 3)
            doc = render_html(data, comparison=True)
            result = payload(doc)
            self.assertEqual(len(result["groups"]), 3)
            self.assertEqual(result["players"], data["players"])
            for i, group in enumerate(result["groups"]):
                self.assertEqual(len(group), 6)
                for j, row in enumerate(group):
                    expected = data["matches"][6 * i + j]
                    self.assertEqual(row, {k: expected[k] for k in ("order", "scores", "events")})
            for forbidden in ("2183919874", '"config"', '"private"', '"seed"', '"actions"'):
                self.assertNotIn(forbidden, doc)

    def test_no_unverifiable_comparisons(self):
        data = batch(Config("relay"), 2)
        for key, value in (("order", "AAA"), ("events", False), ("scores", {}), ("seed", 8)):
            changed = copy.deepcopy(data)
            changed["matches"][0][key] = value
            with self.assertRaises(ArenaError):
                render_html(changed, comparison=True)
        data["players"]["A"]["score"]["sd"] += 1
        with self.assertRaises(ArenaError):
            render_html(data, comparison=True)
        data = batch(Config("relay", ("input", "listen", "echo")), 1,
                     adapter_factory=lambda: lambda v: "2")
        with self.assertRaisesRegex(ArenaError, "external"):
            render_html(data, comparison=True)


class ExportTests(unittest.TestCase):
    def test_escape_blocks_and_content_security_hashes(self):
        attack = '</script><script>alert("x")</script>&\u2028\u2029'
        escaped = _safe_json({"v": attack})
        self.assertNotRegex(escaped, "[<>&]")
        self.assertEqual(json.loads(escaped)["v"], attack)
        for html in (render_html(run(Config("relay")), seat=2),
                     render_html(batch(Config("sluice"), 1), comparison=True)):
            parsed = Scripts(html)
            self.assertEqual(len(parsed.blocks), 2)
            self.assertFalse(any(k in ("src", "href") or k.startswith("on")
                                 for k, _ in parsed.attrs))
            self.assertIn("default-src 'none'", html)
            self.assertNotRegex(html, r"innerHTML|document.write|eval\(|fetch\(|localStorage")
            for tag in ("style", "script"):
                body = re.search(f"<{tag}>(.*?)</{tag}>", html, re.S).group(1)
                digest = base64.b64encode(hashlib.sha256(body.encode()).digest()).decode()
                self.assertIn(f"{tag}-src 'sha256-{digest}'", html)

    def test_bad_inputs_create_no_output(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "bad.json"
            out = Path(work) / "view.html"
            escaped = json.loads(FIXTURE.read_text())
            escaped["config"]["players"][0] = "</script><img src=x>"
            for raw in (json.dumps(escaped), '{"a":1,"a":2}', " " * (MAX_BYTES + 1),
                        "1e9999", "NaN", "[" * 5000, '{"version":0.1}'):
                path.write_text(raw)
                for mode in ({"seat": 1}, {"comparison": True}):
                    with self.assertRaises(ArenaError):
                        export_html(path, out, **mode)
                self.assertFalse(out.exists())

    def test_redirected_export_with_unicode_path(self):
        with tempfile.TemporaryDirectory() as folder:
            expected = {"views": [project(json.loads(FIXTURE.read_bytes()), 2)]}
            for encoding in ("cp1252", "ascii"):
                with self.subTest(encoding=encoding):
                    out = Path(folder) / f"比赛 {encoding}.html"
                    cmd = [sys.executable, "-m", "turnwise_arena", "report",
                           FIXTURE, "--seat", "2", "-o", out]
                    env = dict(os.environ, PYTHONIOENCODING=encoding + ":strict")
                    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, timeout=15, env=env)
                    self.assertEqual(proc.returncode, 0, proc.stderr)
                    self.assertEqual(proc.stdout.decode("ascii").splitlines(),
                                     [f"Verified and exported {ascii(str(out))}"])
                    html = out.read_bytes()
                    self.assertEqual(payload(html.decode("utf-8")), expected)
                    retry = subprocess.run(cmd, cwd=ROOT, capture_output=True, timeout=15, env=env)
                    self.assertEqual((retry.returncode, retry.stdout), (2, b""))
                    self.assertEqual(out.read_bytes(), html)

    def test_redirected_pack_and_zipapp_with_unicode_path(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve() / "实验"
            root.mkdir()
            for name in ("pack.py", "LICENSE"):
                shutil.copyfile(ROOT / name, root / name)
            shutil.copytree(ROOT / "turnwise_arena", root / "turnwise_arena",
                            ignore=shutil.ignore_patterns("__pycache__"))
            app = root / "dist" / "turnwise.pyz"
            reference = render_html(json.loads(FIXTURE.read_bytes()), seat=2).encode("utf-8")
            for encoding in ("ascii", "cp1252", "utf-8"):
                with self.subTest(encoding=encoding):
                    env = dict(os.environ, PYTHONIOENCODING=encoding + ":strict")
                    packed = subprocess.run([sys.executable, "pack.py"], cwd=root, env=env,
                                            capture_output=True, timeout=15)
                    self.assertEqual(packed.returncode, 0, packed.stderr)
                    expected = str(app) if encoding == "utf-8" else ascii(str(app))
                    self.assertEqual(packed.stdout.decode(encoding).splitlines(), [expected])
                    out = root / f"{encoding}.html"
                    cmd = [sys.executable, app, "report", FIXTURE, "--seat", "2", "-o", out]
                    report = subprocess.run(cmd, cwd=root, env=env, capture_output=True, timeout=15)
                    self.assertEqual(report.returncode, 0, report.stderr)
                    name = str(out) if encoding == "utf-8" else ascii(str(out))
                    self.assertEqual(report.stdout.decode(encoding).splitlines(),
                                     [f"Verified and exported {name}"])
                    self.assertEqual(out.read_bytes(), reference)

    def test_cli_end_to_end_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "control.json"
            out = Path(work) / "report.html"

            def invoke(*args, expected=0):
                proc = subprocess.run([sys.executable, "-m", "turnwise_arena", *map(str, args)],
                                      cwd=ROOT, capture_output=True, timeout=15)
                self.assertEqual(proc.returncode, expected, proc.stderr)
                self.assertNotIn(b"Traceback", proc.stderr)
                return proc.stdout

            invoke("report", FIXTURE, "-o", out, expected=2)
            invoke("report", FIXTURE, "--seat", 2, "--omniscient", "-o", out, expected=2)
            self.assertFalse(out.exists())
            invoke("report", FIXTURE, "--seat", 2, "-o", out)
            raw = out.read_text(encoding="utf-8")
            self.assertEqual(payload(raw)["views"][0],
                             json.loads(invoke("replay", FIXTURE, "--seat", 2, "--json")))
            if os.name == "posix":
                self.assertEqual(out.stat().st_mode & 0o077, 0)
            invoke("report", FIXTURE, "--omniscient", "-o", out, expected=2)
            self.assertEqual(out.read_text(encoding="utf-8"), raw)
            path.write_bytes(invoke("batch", "relay", "--seeds", 3, "--json"))
            comparison = Path(work) / "grid.html"
            invoke("report", path, "--comparison", "--output", comparison)
            data = payload(comparison.read_text(encoding="utf-8"))
            self.assertEqual(len(data["groups"]), 3)
