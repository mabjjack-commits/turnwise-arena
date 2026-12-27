"""Command line for runs, controlled comparisons and replay."""

import argparse
import sys

from . import __version__
from .batch import batch, summary
from .engine import ArenaError, Config, project, run
from .games import GAMES
from .records import Console, encode, load, save


def _integer(token):
    if len(token) > 10 or not token.isascii() or not token.isdigit():
        raise argparse.ArgumentTypeError("expected up to ten decimal digits")
    return int(token)


class _Once(argparse.Action):
    """Reject repeated destinations after argparse resolves option spelling."""

    def __call__(self, parser, namespace, values, option_string=None):
        # A per-parse set distinguishes an explicit default (including seat 0)
        # from an omitted argument. Aliases such as -o and --output share a key.
        supplied = vars(namespace).setdefault("_supplied", set())
        if self.dest in supplied:
            raise argparse.ArgumentError(self, "may only be specified once")
        supplied.add(self.dest)
        setattr(namespace, self.dest, self.const if self.nargs == 0 else values)


def _option(group, *names, flag=False, **options):
    if flag:
        options.update(nargs=0, const=True, default=False)
    group.add_argument(*names, action=_Once, **options)


def _parser():
    parser = argparse.ArgumentParser(
        prog="turnwise", description="Offline, three-seat decision experiments.",
        allow_abbrev=False,
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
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
        p = sub.add_parser(name, help=description, allow_abbrev=False,
                           epilog="Specify each option at most once, even when values match.")
        if name == "report":
            p.add_argument("path", help="referee log or batch JSON")
            _option(p, "-o", "--output", required=True, help="new HTML file")
            mode = p.add_mutually_exclusive_group(required=True)
            _option(mode, "--seat", type=_integer, choices=(0, 1, 2),
                    help="one seat's permitted observations and results")
            _option(mode, "--omniscient", flag=True,
                    help="include ALL private draws, lineup and seed")
            _option(mode, "--comparison", flag=True,
                    help="matched rotations from a built-in batch")
            continue
        if name == "replay":
            p.add_argument("path")
        else:
            p.add_argument("game", choices=GAMES)
            _option(p, "--players", help="A,B,C defaults: " + choices
                    + ". Also random. In play, use input once (default replaces A).")
            _option(p, "--seed", type=_integer, default=7, help="first seed, default 7")
            _option(p, "--rounds", type=_integer, default=12, help="1..500, default 12")
            if name == "batch":
                _option(p, "--seeds", type=_integer, default=10, help="seed count, default 10")
            else:
                _option(p, "--order", default="ABC", help="player IDs in physical seat order")
                _option(p, "--save", metavar="NEW_PATH",
                        help="save a full private referee record including all seats")
        if name in ("run", "replay"):
            _option(p, "--seat", type=_integer, choices=(0, 1, 2),
                    help="restrict terminal output to one seat (0..2)")
        if name == "play":
            _option(p, "--failure", choices=("abort", "fallback"), default="abort")
            _option(p, "--stdio", flag=True, help="JSON-lines protocol")
        else:
            _option(p, "--json", flag=True, help="emit machine-readable JSON")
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
        # The export is complete even if the output stream cannot encode the path.
        try:
            print(f"Verified and exported {args.output}")
        except UnicodeEncodeError:
            print(f"Verified and exported {ascii(args.output)}")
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
