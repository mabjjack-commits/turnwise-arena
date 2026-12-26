# Turnwise Arena

[简体中文](README.zh-CN.md) · [Adapter and replay format](PROTOCOL.md) · [Changelog](CHANGELOG.md) · [MIT](LICENSE)

Compare decision rules in offline, three-seat experiments. Can a strong sensor make a weak policy look good? Will a shared reserve survive a selfish participant? Run the same events with different seating, then inspect the private evidence behind each action.

Everything uses synthetic data and fictional points with no cash value. The included policies are transparent controls. Their scores say nothing about the intelligence of real models. Python 3.9+ runs the experiments and tests with the standard library. No account, model API, network, or external program is needed.

## First experiment

From the repository root, give all three identities the **same** policy.

```sh
python3 -m turnwise_arena batch relay --players listen,listen,listen --rounds 30 --seeds 10
```

With seeds 7–16, each participant averages **117.90** points per match. The same policy averages **122.10**, **117.70** and **113.90** in physical seats 0, 1 and 2 respectively. The sensors have different error rates. A single seating would confound policy and information quality. [Expected output](examples/seat-control.txt)

```sh
# Read a complete referee trace, then restrict it to one decision maker.
python3 -m turnwise_arena replay examples/relay.json
python3 -m turnwise_arena replay examples/relay.json --seat 2 --json

# Generate a new log. Use a fresh path for every run.
python3 -m turnwise_arena run sluice --seed 23 --rounds 6 --order CAB --save experiment.json
python3 -m turnwise_arena replay experiment.json --json

# Compare a mixed lineup. Print the raw per-match rows as well as summaries.
python3 -m turnwise_arena batch lattice --players rota,rest,random --seeds 25 --json

# Take A's place. Type 0, 1 or 2 each round.
python3 -m turnwise_arena play lattice --rounds 4
```

`run` and `replay` print referee information by default. **Full logs contain every private draw**, even when `--seat` restricts the terminal output. Use `play` or a projected view for a participant. `--save` creates a new file exclusively. Replays validate the entire record before display and exit with status 2 on invalid input. A seed makes the world reproducible, so keep the seed and referee files away from participants during an experiment.

**One option, one value.** Use each subcommand option only once. This includes switches and aliases such as `-o` and `--output`. Repeating `--seat 2 --seat=0` in either order, repeating the same seat, or combining report scopes exits with status 2 before the CLI reads a log, prints results or creates a file. To share two views, run two separate exports with distinct destinations. For example, `python3 -m turnwise_arena run relay --seat 2 --save referee.json` still saves all private draws. Share only the projected output.

Run `python3 -m turnwise_arena --version` from this checkout or `turnwise --version` after installation. Both should print `turnwise 0.2.0`.

## Offline HTML reports

`report` checks the input before creating a new standalone HTML file. Open it locally with JavaScript enabled. No server, cookies, external assets or model calls are needed. Choose one scope explicitly.

```sh
# Play six synthetic rounds from seat 2.
python3 -m turnwise_arena report examples/split-vote.json --seat 2 -o seat.html

# Referee only. This includes every private draw, policy and the seed.
python3 -m turnwise_arena report examples/split-vote.json --omniscient -o referee.html

# Compare seat rotations for the same draws.
python3 -m turnwise_arena batch relay --players listen,listen,listen --rounds 30 --seeds 10 --json > control.json
python3 -m turnwise_arena report control.json --comparison -o comparison.html
```

In `seat.html` try voting **1** on the first round. With the other two votes held fixed, you would earn 5 points instead of the recorded 0. Try a vote before revealing each outcome. The exercise scores only rounds you tried and leaves the recorded timeline intact. Regenerate the fixture with `python3 -m turnwise_arena run relay --players listen,listen,random --order BAC --rounds 6 --seed 297 --json`.

Use Left/Right to step through observations, public actions and outcomes, or move the round slider. Home/End jump to either end. Tab and Enter activate buttons. The chart has a score table. In the comparison, track an identity and move the slider to compare six orders for one group of matched draws.

**Privacy boundary.** A single-seat document embeds only the verified observation/result pairs for that seat. Publicly revealed actions and outcomes for the entire match are included, even for later rounds. Use it for post-match review. For live blind decisions use `play`. A comparison contains identity scores and group statistics without raw seeds or private draws. It re-runs built-in batches and rejects external-policy summaries because those lack the decisions needed for verification. Verification establishes consistency at export time and cannot authenticate a modified HTML file.

Optional macOS smoke test with Swift and WebKit: `python3 tests/check_webkit.py`. This checks the packaged views at 320, 390 and 1024 CSS pixels, including phase navigation, scoring and seat selection.

## Rules

All three seats act simultaneously. A, B and C identify the policies in `--players` order. `--order CAB` puts C in seat 0, A in 1 and B in 2. Vectors in match logs follow physical seats. Each round starts with public state, one private draw per seat, the player's score and the previous public actions and outcome plus their own feedback. The actions are the strings `"0"`, `"1"` and `"2"`. They are revealed together after all decisions. The first seat for round *t* is *(t − 1) mod 3*, starting at 0.

### Sluice · allocate a shared stock

The stock starts at 7. Each round adds a uniform 2–5 units of rain and spills any excess over 12. Everyone sees the available stock. Each seat privately draws a uniform unit value *v* from 1–3 and asks for *a* units. Starting from the first seat, serve every first unit in cyclic order, then every second unit in the same order, stopping at empty. The remainder carries forward.

If a seat gets *g* units, it earns **v × g − 2 × (a − g)** plus 2 for everyone if at least 4 units remain (`safe`). With only two units and seat 2 first, requests [2,2,2] receive [1,0,1].

Default A/B/C policies are `reserve` (divide surplus above 4 in service order, capped at 2 each), `select` (request *v − 1*) and `reach` (always request 2).

### Relay · estimate a hidden digit

The true digit is uniform over 0, 1, 2. Independently given the truth, the sensors at seats 0, 1, 2 are correct with probabilities 5/6, 4/6, 3/6. A miss shows one of the two other digits uniformly. Each seat sees only its signal and votes for a digit. Majority wins. If the votes are all distinct, the first seat breaks the tie. Reveal the truth after voting.

Everyone earns **4 if the group is right**, plus **1 for a correct individual vote**. `hit` counts group successes. In [the four-round fixture](examples/relay.json), the second round has votes [2,1,0], chair 1 and truth 2. The group misses, and only seat 0 earns a point.

Defaults are `listen` (vote the signal), `echo` (vote the previous truth, initially 0) and `anchor` (always vote 0).

### Lattice · maintain a collective benefit

Charge *c* starts at 0. Each seat privately draws a uniform cost *k* from 1–3 and contributes effort *a*. The group lights the lattice (`lit`) when total effort reaches **3 − c**. Success raises charge by 1, failure lowers it by 1, always within 0–2. Each seat earns **4 × lit − k × a**, even paying the cost when the group fails.

Defaults are `rota` (the first *3 − c* seats in cyclic order contribute 1, others 0), `thrifty` (contribute *3 − k*) and `rest` (always 0).

All scenarios also support `random`, a uniform legal action. World draws use the seat, and random policy draws use the identity. They have separate named streams so changing one strategy cannot shift future weather or signals. Earlier actions can still change future public stock or charge.

## Reading a comparison

- Defaults are seed 7, 12 rounds and 10 consecutive seeds for `batch`. It runs all six permutations per seed, including when policies repeat. Each identity visits each seat twice. Reported scores are sums over a match.
- For each seed, average each identity's six scores, then compute the mean, population SD, minimum and maximum across those seed averages. Paired gaps subtract two identities **within** the same seed before summarizing. The SD describes the specified seeds. With one seed it is zero by construction.
- `seat_means` pools the two appearances per seat per seed. `event_rate` summarizes the fraction of successful rounds per seed over all six orders. `matches` in JSON contains the underlying identity scores, event counts, seed, order and fallback counts. Summaries round to six decimals in JSON.
- The six orders share draws. Treating them as independent trials inflates the evidence. Identity scores depend on teammates, opponents, horizon and seeds. Compare policies within a scenario and report the lineup, rule version and failure settings.

## Custom policies and limits

[Protocol details and runnable Python examples](PROTOCOL.md) cover single matches, batch adapters and newline-delimited JSON. The CLI accepts names from a fixed list. It never imports a file supplied as a policy. A Python callable runs in your process and must be trusted. External controllers should enforce their own deadlines.

The seed range is 0–4294967295. One match has 1–500 rounds. A batch has 1–1000 seeds with at most 120,000 total rounds including seat permutations. Record input is capped at 1 MiB and a response line at 1024 bytes. The default action error policy aborts. `play --failure fallback` records a reason and uses `"0"`.

## Test and package

```sh
python3 -m unittest discover -v
python3 pack.py
python3 dist/turnwise.pyz replay examples/relay.json
```

The single-file app uses Python and includes the MIT license. For the optional `turnwise` command, in an environment with pip, setuptools ≥58 and wheel already available, install offline with `python3 -m pip install --no-index --no-deps --no-build-isolation .`. The CI workflow tests the source and packaged app on Linux with Python 3.9, 3.12 and 3.14.
