"""Bounded record files and a one-seat JSON-lines transport."""

import json
import math
import os
import stat

from .engine import ArenaError, InputFailure, verify

MAX_BYTES = 1_048_576
MAX_LINE = 1024


def encode(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def _integer(token):
    if len(token) > 11:
        raise ValueError("large number")
    return int(token)


def _reject(token):
    raise ValueError("expected integers")


def _decimal(token):
    if len(token) > 24 or not math.isfinite(float(token)):
        raise ValueError("invalid decimal")
    return float(token)


def _decode(raw, *, decimals=False):
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique,
                          parse_int=_integer, parse_float=_decimal if decimals else _reject,
                          parse_constant=_reject)
    except (ValueError, RecursionError) as exc:
        raise ArenaError("invalid JSON") from exc


def save(record, path):
    data = (encode(record) + "\n").encode("ascii")
    if len(data) > MAX_BYTES:
        raise ArenaError("record too large")
    # Referee logs contain every private draw. Never truncate existing files.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)


def read_json(path, *, decimals=False):
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ArenaError("expected a regular file")
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ArenaError("record too large")
    return _decode(data, decimals=decimals)


def load(path):
    return verify(read_json(path))


class Console:
    """Do not place the seed or referee state on the player's stream."""

    def __init__(self, source, sink, stdio):
        self.source = source
        self.sink = sink
        self.stdio = stdio
        self.closed = False

    def _write(self, message):
        print(message, file=self.sink, flush=True)

    def __call__(self, view):
        if self.stdio:
            self._write(encode({"type": "observe", "view": view}))
        else:
            self._write(f"Round {view['round']} | seat {view['seat']} | score {view['score']}")
            self._write("Public " + encode(view["public"]) + "   Yours " + encode(view["private"]))
            if view["last"]:
                self._write("Last " + encode(view["last"]))
            self._write("Enter " + " / ".join(view["legal"]))
        raw = b"" if self.closed else self.source.readline(MAX_LINE + 1)
        if not raw:
            self.closed = True
            raise InputFailure("eof")
        if len(raw) > MAX_LINE:
            # Do not drain an unbounded line or interpret its tail as another action.
            self.closed = True
            raise InputFailure("malformed")
        try:
            if not self.stdio:
                return raw.decode("utf-8").strip()
            data = _decode(raw)
            if type(data) is not dict or set(data) != {"action"}:
                raise InputFailure("malformed")
            return data["action"]
        except (ArenaError, UnicodeError) as exc:
            raise InputFailure("malformed") from exc

    def finish(self, result):
        if self.stdio:
            self._write(encode({"type": "end", "result": result}))
        else:
            self._write("Final round " + encode(result))
