"""Optional macOS integration test using a nonpersistent, off-screen WKWebView."""

from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def cli(*args):
    return subprocess.check_output([sys.executable, "-m", "turnwise_arena", *args], cwd=ROOT)


def check(folder):
    single = folder / "relay-seat2.html"
    full = folder / "sluice-full.html"
    comparison = folder / "comparison.html"
    source = folder / "sluice.json"
    control = folder / "control.json"
    cli("report", "examples/split-vote.json", "--seat", "2", "-o", single)
    cli("run", "sluice", "--order", "CAB", "--save", source)
    cli("report", source, "--omniscient", "-o", full)
    control.write_bytes(cli("batch", "relay", "--players", "listen,listen,listen",
                            "--rounds", "30", "--seeds", "10", "--json"))
    cli("report", control, "--comparison", "-o", comparison)
    executable = folder / "check"
    subprocess.run(["swiftc", "-module-cache-path", ROOT / "dist/swift-cache",
                    ROOT / "tests/webkit.swift", "-o", executable], check=True)
    subprocess.run([executable, folder], check=True, timeout=100)


if __name__ == "__main__":
    (ROOT / "dist").mkdir(exist_ok=True)
    with TemporaryDirectory(dir=ROOT / "dist") as tmp:
        check(Path(tmp))
