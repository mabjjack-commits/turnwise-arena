"""Matched seeds and complete seat permutation blocks."""

from collections import Counter
from dataclasses import replace
from itertools import combinations, permutations
from statistics import mean, pstdev

from .engine import ArenaError, Config, LABELS, MAX_SEED, bounded, run
from .games import GAMES, SEATS

ORDERS = tuple("".join(row) for row in permutations(LABELS))
MAX_SEEDS = 1000
MAX_TURNS = 120_000


def _describe(sums, divisor):
    # Each value is the sum across the six matched seat permutations for ONE seed.
    return {
        "mean": round(mean(sums) / divisor, 6),
        "sd": round(pstdev(sums) / divisor, 6),
        "min": round(min(sums) / divisor, 6),
        "max": round(max(sums) / divisor, 6),
    }


def batch(config: Config, seeds: int, *, adapter_factory=None):
    """All six seatings per seed. Keep only one match trace in memory."""
    bounded("seeds", seeds, 1, MAX_SEEDS)
    if config.seed + seeds - 1 > MAX_SEED:
        raise ArenaError("seed range overflows")
    if config.order != LABELS:
        raise ArenaError("batch requires the default starting order ABC")
    external = "input" in config.players
    if (external and not callable(adapter_factory)) or (not external and adapter_factory is not None):
        raise ArenaError("batch input requires a Python adapter_factory")
    n = len(ORDERS)
    if seeds * n * config.rounds > MAX_TURNS:
        raise ArenaError(f"batch exceeds {MAX_TURNS} total rounds")

    metric = GAMES[config.game].metric
    by_seat = {label: [0, 0, 0] for label in LABELS}
    blocks = {label: [] for label in LABELS}
    outcomes, matches = [], []
    failures = Counter()
    for seed in range(config.seed, config.seed + seeds):
        totals = dict.fromkeys(LABELS, 0)
        events = 0
        for order in ORDERS:
            # A new callback per match prevents accidental cross-match memory.
            adapter = adapter_factory() if external else None
            record = run(replace(config, seed=seed, order=order), adapter)
            errors = Counter(e for f in record["frames"] for e in f["errors"] if e)
            failures.update(errors)
            scores = dict(zip(order, record["totals"]))
            count = sum(f["outcome"][metric] for f in record["frames"])
            matches.append({"seed": seed, "order": order, "scores": scores,
                            "events": count, "failures": dict(errors)})
            events += count
            for seat, label in enumerate(order):
                totals[label] += scores[label]
                by_seat[label][seat] += scores[label]
        outcomes.append(events)
        for label in LABELS:
            blocks[label].append(totals[label])

    players = {}
    for label, name in zip(LABELS, config.players):
        players[label] = {
            "policy": name,
            "score": _describe(blocks[label], n),
            "seat_means": [round(by_seat[label][s] / (seeds * 2), 6) for s in SEATS],
        }
    pairs = {
        f"{a}-{b}": _describe([x - y for x, y in zip(blocks[a], blocks[b])], n)
        for a, b in combinations(LABELS, 2)
    }
    return {
        "schema": "turnwise/batch-v1", "config": config.export(), "seeds": seeds,
        "players": players, "paired_differences": pairs,
        "event": metric, "event_rate": _describe(outcomes, n * config.rounds),
        "failures": dict(failures), "matches": matches,
    }


def summary(report):
    cfg = report["config"]
    lines = [
        f"{cfg['game']} | {report['seeds']} seeds from {cfg['seed']} x 6 orders"
        f" x {cfg['rounds']} rounds",
        "Match points averaged over orders per seed. SD is across seed means.",
        "ID  policy       mean       SD      min      max    means at seats 0 / 1 / 2",
    ]
    for label, data in report["players"].items():
        stats = data["score"]
        row = " ".join(f"{stats[k]:8.2f}" for k in ("mean", "sd", "min", "max"))
        seats = " / ".join(f"{v:.2f}" for v in data["seat_means"])
        lines.append(f"{label}   {data['policy']:<9} {row}    {seats}")
    lines.append("Paired gaps (mean, SD): " + "   ".join(
        f"{key} ({v['mean']:.2f}, {v['sd']:.2f})"
        for key, v in report["paired_differences"].items()
    ))
    lines.append(f"Round event {report['event']}: {report['event_rate']['mean']:.2%}")
    if report["failures"]:
        lines.append(f"Input fallbacks: {report['failures']}")
    return "\n".join(lines)
