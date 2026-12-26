"""Command line for runs, controlled comparisons and replay."""

import argparse
import sys

from .batch import batch, summary
from .engine import ArenaError, Config, project, run
from .games import GAMES
from .records import Console, encode, load, save


def _integer(token):
    if len(token) > 10 or not token.isascii() or not token.isdigit():
        raise argparse.ArgumentTypeError("expected up to ten decimal digits")
    return int(token)


def _parser():
    parser = argparse.ArgumentParser(
        prog="turnwise", description="Offline, three-seat decision experiments.",
        allow_abbrev=False,
    )
    sub = parser.add_subparsers(dest="command", required=True)
    help_text = {
        "run": "run built-in policies and inspect the referee log",
        "batch": "balance all six seat orders for each seed",
        "play": "control one player manually or via JSON lines",
        "replay": "verify and inspect a saved log",
        "report": "verify a match or batch and write an offline HTML file",
    }
    choices = " | ".join(f"{g}: {','.join(v.policies)}" for g, v in GAMES.items())
    for name, description in help_text.items():
        p = sub.add_parser(name, help=description, allow_abbrev=False)
        if name == "report":
            p.add_argument("path", help="referee log or batch JSON")
            p.add_argument("-o", "--output", required=True, help="new HTML file")
            mode = p.add_mutually_exclusive_group(required=True)
            mode.add_argument("--seat", type=_integer, choices=(0, 1, 2),
                              help="one seat's permitted observations and results")
            mode.add_argument("--omniscient", action="store_true",
                              help="include ALL private draws, lineup and seed")
            mode.add_argument("--comparison", action="store_true",
                              help="matched rotations from a built-in batch")
            continue
        if name == "replay":
            p.add_argument("path")
        else:
            p.add_argument("game", choices=GAMES)
            p.add_argument("--players", help="A,B,C defaults: " + choices
                           + ". Also random. In play, use input once (default replaces A).")
            p.add_argument("--seed", type=_integer, default=7, help="first seed, default 7")
            p.add_argument("--rounds", type=_integer, default=12, help="1..500, default 12")
            if name == "batch":
                p.add_argument("--seeds", type=_integer, default=10, help="seed count, default 10")
            else:
                p.add_argument("--order", default="ABC", help="player IDs in physical seat order")
                p.add_argument("--save", metavar="NEW_PATH", help="write a private referee record")
        if name in ("run", "replay"):
            p.add_argument("--seat", type=_integer, choices=(0, 1, 2), help="restrict output to one seat (0..2)")
        if name == "play":
            p.add_argument("--failure", choices=("abort", "fallback"), default="abort")
            p.add_argument("--stdio", action="store_true", help="JSON-lines protocol")
        else:
            p.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def _display(record, seat, as_json):
    if seat is not None:
        steps = project(record, seat)
        if as_json:
            print(encode(steps))
            return
        for step in steps:
            view = step["view"]
            print(f"#{view['round']:03} seat {seat} | {view['game']} | score {view['score']}")
            print("  public", encode(view["public"]), "yours", encode(view["private"]))
            print("  result", encode(step["result"]))
        return
    if as_json:
        print(encode(record))
        return
    cfg = record["config"]
    print(f"{cfg['game']} | seed {cfg['seed']} | order {cfg['order']} | "
          + " ".join(f"{k}={v}" for k, v in zip("ABC", cfg["players"])))
    print("Referee view (private). Vectors follow seats 0, 1, 2.")
    for f in record["frames"]:
        print(f"#{f['round']:03}", encode(f["public"]), "private", encode(f["private"]))
        print("  actions", *f["actions"], "=>", encode(f["outcome"]),
              "rewards", *f["rewards"], "scores", *f["scores"])
        if any(f["errors"]):
            print("  fallback", encode(f["errors"]))
    print("Totals", *record["totals"])


def _execute(args):
    if args.command == "report":
        from .report import export_html
        export_html(args.path, args.output, seat=args.seat,
                    omniscient=args.omniscient, comparison=args.comparison)
        print(f"Verified and exported {args.output}")
        return
    if args.command == "replay":
        record = load(args.path)
        _display(record, args.seat, args.json)
        return

    players = GAMES[args.game].policies
    if args.players is not None:
        players = tuple(args.players.split(",", 3))
    elif args.command == "play":
        players = ("input",) + players[1:]
    cfg = Config(args.game, players, args.seed, args.rounds,
                 getattr(args, "order", "ABC"), getattr(args, "failure", "abort"))
    if args.command == "batch":
        report = batch(cfg, args.seeds)
        print(encode(report) if args.json else summary(report))
        return
    if args.command == "play":
        console = Console(sys.stdin.buffer, sys.stdout, args.stdio)
        record = run(cfg, console)
        label = "ABC"[cfg.players.index("input")]
        seat = cfg.order.index(label)
    else:
        record = run(cfg)
    if args.save is not None:
        save(record, args.save)
    if args.command == "play":
        console.finish(project(record, seat)[-1]["result"])
    else:
        _display(record, args.seat, args.json)


def main(argv=None):
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        _execute(args)
    except (ArenaError, OSError, UnicodeError) as exc:
        parser.error(str(exc))
    except KeyboardInterrupt:
        return 130
    return 0
