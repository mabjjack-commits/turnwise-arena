"""Verify first, then render one explicitly selected disclosure scope."""

from base64 import b64encode
from hashlib import sha256
import os
from pkgutil import get_data

from .batch import ORDERS, batch
from .engine import ArenaError, Config, LABELS, _same, bounded, project, verify
from .records import encode, read_json


def _comparison(data):
    """Only a built-in batch can be regenerated from its summary alone."""
    if type(data) is not dict or data.get("schema") != "turnwise/batch-v1":
        raise ArenaError("--comparison requires a batch JSON report")
    try:
        cfg = data["config"]
        if type(cfg) is not dict or type(cfg["players"]) is not list:
            raise ArenaError("invalid batch configuration")
        config = Config(**{**cfg, "players": tuple(cfg["players"])})
        if "input" in config.players:
            raise ArenaError("cannot verify a batch of unrecorded external choices")
        expected = batch(config, data["seeds"])
    except (KeyError, TypeError) as exc:
        raise ArenaError("malformed batch") from exc
    if not _same(data, expected):
        raise ArenaError("batch mismatch against regenerated matches")
    # Keep the matched blocks, but omit seeds and the simulation configuration.
    rows = [{k: m[k] for k in ("order", "scores", "events")} for m in expected["matches"]]
    n = len(ORDERS)
    return {
        "game": config.game, "rounds": config.rounds, "players": expected["players"],
        "gaps": expected["paired_differences"], "event": expected["event"],
        "rate": expected["event_rate"],
        "groups": [rows[i:i + n] for i in range(0, len(rows), n)],
    }


def _replay(data, seat):
    record = verify(data)
    if seat is not None:
        # Single-seat payloads have exactly one source of information. Never send
        # a whole match to the browser and rely on UI controls to hide fields.
        return {"views": [project(record, seat)]}
    cfg = record["config"]
    return {
        "views": [project(record, s) for s in range(3)],
        "seed": cfg["seed"],
        "roster": [f"{label} · {cfg['players'][LABELS.index(label)]}" for label in cfg["order"]],
    }


def _resource(name):
    return get_data(__package__, name).decode("utf-8").replace("\r\n", "\n")


def _hash(text):
    return b64encode(sha256(text.encode("utf-8")).digest()).decode("ascii")


def _safe_json(payload):
    # HTML tokenization applies even inside type=application/json.
    return encode(payload).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def render_html(data, *, seat=None, omniscient=False, comparison=False):
    """Produce deterministic standalone HTML. No mode is selected implicitly."""
    if type(omniscient) is not bool or type(comparison) is not bool or (
            (seat is not None) + omniscient + comparison != 1):
        raise ArenaError("select exactly one seat, omniscient or comparison")
    if seat is not None:
        bounded("seat", seat, 0, 2)
    if comparison:
        payload = _comparison(data)
        scope = "Rotation comparison"
        script = "comparison.js"
    else:
        payload = _replay(data, seat)
        scope = "Omniscient · all private draws" if omniscient else f"Seat {seat} only"
        script = "replay.js"

    css = _resource("report.css")
    js = _resource("common.js") + "\n" + _resource(script)
    policy = ("default-src 'none'; base-uri 'none'; form-action 'none'; "
              f"style-src 'sha256-{_hash(css)}'; script-src 'sha256-{_hash(js)}'")
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{policy}">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{scope} · Turnwise Arena</title>
<style>{css}</style>
</head>
<body>
<header><div class="wrap brand"><b>Turnwise <span>Arena</span></b>
<strong>{scope}</strong></div></header>
<main class="wrap" id="app">
<noscript>Enable JavaScript for this offline report, or use the Turnwise CLI.</noscript>
</main>
<footer class="wrap">Verified at export · Synthetic data · Offline copy</footer>
<script id="payload" type="application/json">{_safe_json(payload)}</script>
<script>{js}</script>
</body>
</html>
"""


def export_html(path, output, *, seat=None, omniscient=False, comparison=False):
    """Bounded input, exclusive creation, owner-only permissions on POSIX."""
    content = render_html(read_json(path, decimals=comparison), seat=seat,
                          omniscient=omniscient, comparison=comparison)
    fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(content.encode("utf-8"))
