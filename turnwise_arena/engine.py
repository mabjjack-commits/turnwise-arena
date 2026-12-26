"""Run, audit and project an experiment without loading strategy code."""

from copy import deepcopy
from dataclasses import asdict, dataclass
from typing import Callable, Optional, Tuple

from .games import GAMES, SEATS, draw

SCHEMA = "turnwise/v1"
MAX_SEED = 2**32 - 1
MAX_ROUNDS = 500
LABELS = "ABC"
ERRORS = ("invalid", "malformed", "eof", "adapter")


class ArenaError(ValueError):
    """Invalid configuration, record or decision."""


def bounded(name, value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ArenaError(f"{name} must be an integer in {low}..{high}")


@dataclass(frozen=True)
class Config:
    game: str
    players: Optional[Tuple[str, ...]] = None
    seed: int = 7
    rounds: int = 12
    order: str = "ABC"
    failure: str = "abort"

    def __post_init__(self):
        if type(self.game) is not str or self.game not in GAMES:
            raise ArenaError("game must be sluice, relay or lattice")
        game = GAMES[self.game]
        if self.players is None:
            object.__setattr__(self, "players", game.policies)
        choices = game.policies + ("random", "input")
        if (type(self.players) is not tuple or len(self.players) != 3
                or any(type(p) is not str or p not in choices for p in self.players)
                or self.players.count("input") > 1):
            raise ArenaError("choose three players from " + ", ".join(choices)
                             + " (at most one input)")
        bounded("seed", self.seed, 0, MAX_SEED)
        bounded("rounds", self.rounds, 1, MAX_ROUNDS)
        if type(self.order) is not str or len(self.order) != 3 or set(self.order) != set(LABELS):
            raise ArenaError("order must be a permutation of ABC")
        if type(self.failure) is not str or self.failure not in ("abort", "fallback"):
            raise ArenaError("failure must be abort or fallback")

    def export(self):
        return {**asdict(self), "players": list(self.players)}


class InputFailure(Exception):
    """An adapter could not supply a decision."""

    def __init__(self, kind):
        self.kind = kind if type(kind) is str and kind in ERRORS else "adapter"
        super().__init__(self.kind)


def _view(game, seat, turn, public, own, last, score):
    # Explicit allowlist. No seed, seat map, other scores, or current choices.
    return deepcopy({
        "game": game, "round": turn, "seat": seat,
        "legal": list(GAMES[game].legal), "score": score,
        "public": public, "private": own, "last": last,
    })


def _result(frame, seat):
    return {
        "actions": frame["actions"], "outcome": frame["outcome"],
        "reward": frame["rewards"][seat], "score": frame["scores"][seat],
        "error": frame["errors"][seat],
    }


def project(record, seat):
    """One seat's observations and results from a generated or verified record."""
    bounded("seat", seat, 0, 2)
    last, score = None, 0
    steps = []
    for f in record["frames"]:
        view = _view(record["config"]["game"], seat, f["round"], f["public"],
                     f["private"][seat], last, score)
        last, score = _result(f, seat), f["scores"][seat]
        steps.append({"view": view, "result": deepcopy(last)})
    return steps


def _response(adapter, view, config):
    try:
        action = adapter(view)
    except InputFailure as exc:
        reason = exc.kind
    except Exception:
        reason = "adapter"
    else:
        if type(action) is str and action in GAMES[config.game].legal:
            return action, None
        reason = "invalid"
    if config.failure == "abort":
        raise ArenaError(f"input failed ({reason})")
    return GAMES[config.game].legal[0], reason


def run(config: Config, adapter: Optional[Callable] = None):
    """Supply a trusted callable only for the slot named 'input'."""
    if ("input" in config.players) != (adapter is not None) or (
            adapter is not None and not callable(adapter)):
        raise ArenaError("input requires exactly one callable adapter")

    game = GAMES[config.game]
    scores = [0, 0, 0]
    frames = []
    for turn in range(1, config.rounds + 1):
        def sample(channel, n):
            return draw(config.seed, config.game, turn, channel, n)

        previous = frames[-1] if frames else None
        public, private, hidden = game.deal(turn, previous and previous["outcome"], sample)
        actions, errors = [], []
        for seat, label in enumerate(config.order):
            policy = config.players[LABELS.index(label)]
            last = _result(previous, seat) if previous else None
            view = _view(config.game, seat, turn, public, private[seat], last, scores[seat])
            error = None
            if policy == "input":
                try:
                    action, error = _response(adapter, view, config)
                except ArenaError as exc:
                    raise ArenaError(f"round {turn} seat {seat}: {exc}") from exc
            elif policy == "random":
                action = game.legal[sample(f"player/{label}", len(game.legal))]
            else:
                action = game.choose(policy, view)
            if type(action) is not str or action not in game.legal:
                raise ArenaError(f"round {turn} seat {seat}: illegal policy action")
            actions.append(action)
            errors.append(error)

        outcome, rewards = game.settle(public, private, hidden, actions)
        scores = [scores[s] + rewards[s] for s in SEATS]
        frame = {
            "round": turn, "public": public, "private": private, "hidden": hidden,
            "actions": actions, "errors": errors, "outcome": outcome,
            "rewards": rewards, "scores": scores,
        }
        frames.append(frame)
    return {"schema": SCHEMA, "config": config.export(), "frames": frames,
            "totals": list(scores)}


def _same(actual, expected):
    """JSON structural equality with no bool/int or float/int coercion."""
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, dict):
        return actual.keys() == expected.keys() and all(
            _same(actual[k], v) for k, v in expected.items())
    if isinstance(expected, list):
        return len(actual) == len(expected) and all(
            _same(x, y) for x, y in zip(actual, expected))
    return actual == expected


def verify(record):
    """Replay using recorded external choices. This checks consistency, not origin."""
    try:
        if (type(record) is not dict
                or set(record) != {"schema", "config", "frames", "totals"}
                or record["schema"] != SCHEMA):
            raise ArenaError("unsupported record schema")
        cfg = record["config"]
        if type(cfg) is not dict or type(cfg["players"]) is not list:
            raise ArenaError("invalid configuration")
        config = Config(**{**cfg, "players": tuple(cfg["players"])})
        if not _same(cfg, config.export()):
            raise ArenaError("incomplete configuration")
        frames = record["frames"]
        if type(frames) is not list or len(frames) != config.rounds:
            raise ArenaError("wrong frame count")

        def recorded(view):
            frame = frames[view["round"] - 1]
            error = frame["errors"][view["seat"]]
            if error is not None:
                raise InputFailure(error)
            return frame["actions"][view["seat"]]

        expected = run(config, recorded if "input" in config.players else None)
        for i, (actual, wanted) in enumerate(zip(frames, expected["frames"]), 1):
            if not _same(actual, wanted):
                raise ArenaError(f"replay mismatch at round {i}")
        if not _same(record["totals"], expected["totals"]):
            raise ArenaError("replay mismatch in totals")
        return expected
    except (KeyError, TypeError, IndexError) as exc:
        raise ArenaError("malformed record") from exc
