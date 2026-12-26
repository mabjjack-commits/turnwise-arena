"""Three simultaneous-move experiments. Only deal() has access to event draws."""

from dataclasses import dataclass
from hashlib import sha256
from typing import Callable, Tuple

SEATS = range(3)


def draw(seed: int, game: str, turn: int, channel: str, size: int) -> int:
    """Address one draw by name, so a strategy never advances the world stream."""
    limit = 2**64 - (2**64 % size)
    counter = 0
    while True:
        key = f"turnwise/1/{seed}/{game}/{turn}/{channel}/{counter}"
        n = int.from_bytes(sha256(key.encode("ascii")).digest()[:8], "big")
        if n < limit:
            return n % size
        counter += 1


@dataclass(frozen=True)
class Game:
    legal: Tuple[str, str, str]  # first action is also the fallback
    policies: Tuple[str, str, str]
    deal: Callable
    settle: Callable
    choose: Callable
    metric: str


def sluice_deal(turn, last, sample):
    opening = last["left"] if last else 7
    rain = 2 + sample("rain", 4)
    public = {
        "opening": opening,
        "rain": rain,
        "available": min(12, opening + rain),
        "spill": max(0, opening + rain - 12),
        "first": (turn - 1) % 3,
    }
    private = [{"value": 1 + sample(f"value/{s}", 3)} for s in SEATS]
    return public, private, {}


def sluice_settle(public, private, hidden, actions):
    requests = list(map(int, actions))
    left = public["available"]
    given = [0] * 3
    for layer in (1, 2):
        for offset in SEATS:
            seat = (offset + public["first"]) % 3
            if left and requests[seat] >= layer:
                given[seat] += 1
                left -= 1
    safe = left >= 4
    rewards = [
        given[s] * private[s]["value"] - 2 * (requests[s] - given[s]) + 2 * safe
        for s in SEATS
    ]
    return {"given": given, "left": left, "safe": safe}, rewards


def sluice_choose(policy, view):
    if policy == "reach":
        return "2"
    if policy == "select":
        return str(view["private"]["value"] - 1)
    # Divide only the surplus above the shared reserve, in priority order.
    p = view["public"]
    rank = (view["seat"] - p["first"]) % 3
    return str(min(2, max(0, (p["available"] - 4 + 2 - rank) // 3)))


def relay_deal(turn, last, sample):
    truth = sample("truth", 3)
    private = []
    for s in SEATS:
        hit = sample(f"sensor/{s}", 6) < 5 - s
        offset = 0 if hit else 1 + sample(f"noise/{s}", 2)
        private.append({"signal": str((truth + offset) % 3)})
    return {"chair": (turn - 1) % 3, "accuracy_in_six": [5, 4, 3]}, private, {
        "truth": str(truth)
    }


def relay_settle(public, private, hidden, actions):
    vote = actions[public["chair"]]
    for action in actions:
        if actions.count(action) >= 2:
            vote = action
    truth = hidden["truth"]
    hit = vote == truth
    rewards = [4 * hit + int(a == truth) for a in actions]
    return {"vote": vote, "truth": truth, "hit": hit}, rewards


def relay_choose(policy, view):
    if policy == "echo":
        return view["last"]["outcome"]["truth"] if view["last"] else "0"
    if policy == "anchor":
        return "0"
    return view["private"]["signal"]


def lattice_deal(turn, last, sample):
    charge = last["charge"] if last else 0
    private = [{"cost": 1 + sample(f"cost/{s}", 3)} for s in SEATS]
    return {"charge": charge, "needed": 3 - charge, "first": (turn - 1) % 3}, private, {}


def lattice_settle(public, private, hidden, actions):
    effort = list(map(int, actions))
    total = sum(effort)
    lit = total >= public["needed"]
    charge = max(0, min(2, public["charge"] + (1 if lit else -1)))
    rewards = [4 * lit - effort[s] * private[s]["cost"] for s in SEATS]
    return {"effort": total, "charge": charge, "lit": lit}, rewards


def lattice_choose(policy, view):
    if policy == "rest":
        return "0"
    if policy == "thrifty":
        return str(3 - view["private"]["cost"])
    p = view["public"]
    return "1" if (view["seat"] - p["first"]) % 3 < p["needed"] else "0"


DIGITS = ("0", "1", "2")
GAMES = {
    "sluice": Game(DIGITS, ("reserve", "select", "reach"), sluice_deal,
                   sluice_settle, sluice_choose, "safe"),
    "relay": Game(DIGITS, ("listen", "echo", "anchor"), relay_deal,
                  relay_settle, relay_choose, "hit"),
    "lattice": Game(DIGITS, ("rota", "thrifty", "rest"), lattice_deal,
                    lattice_settle, lattice_choose, "lit"),
}
