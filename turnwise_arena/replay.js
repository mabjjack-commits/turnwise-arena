const views = data.views;
const own = views.length === 1;
const focus = views[0][0].view.seat;
const total = views[0].length;
const game = views[0][0].view.game;
const phases = ["Observe", "Actions", "Outcome"];
const choices = new Map();
let round = 0;
let phase = 0;

intro(game, own ? "Match replay · seat " + focus : "Match replay · seed " + data.seed);
const nav = navigatorBar("Round", total, i => { round = i; phase = 0; paint(); });
const stages = group("stages");
stages.setAttribute("role", "group");
stages.setAttribute("aria-label", "Round phase");
const tabs = phases.map((name, i) => button((i + 1) + "  " + name, () => move(i)));
stages.append(...tabs);
const live = el("p", "sr");
live.setAttribute("role", "status");
const event = group("panel event");
const seats = group("seats");
const plot = group("panel plot");
const trail = group("panel trail");
const control = button("Continue", () => {
  if (phase === 2 && round === total - 1) { choices.clear(); nav.jump(0); }
  else advance(1);
}, "primary");
const lesson = group("panel lesson");
const guessButtons = ["0", "1", "2"].map(digit =>
  button(digit, () => {
    choices.set(round, digit);
    move(2);
    control.focus({preventScroll: true});
  }));
guessButtons.forEach(b => b.setAttribute("aria-label", "Vote " + b.textContent));
const clear = button("Reset calls", () => { choices.clear(); nav.jump(0); nav.track.focus(); });
const hint = el("p", "muted help", "← / → step through phases · Home / End jump to start or finish");
const bottom = group("lower", plot, trail);
app.append(stages, live, event, seats, lesson, group("continue", hint, control), bottom);

function move(next) {
  phase = next;
  paint();
}

function advance(direction) {
  const index = 3 * round + phase + direction;
  if (index < 0 || index >= 3 * total) return;
  if (Math.floor(index / 3) !== round) nav.jump(Math.floor(index / 3));
  move(index % 3);
}

function describe(p, result) {
  const out = result.outcome;
  if (game === "relay") {
    if (phase === 0) return ["Read your signal", "Chair " + p.chair + " breaks a split vote",
      "Sensor accuracy by seat · " + p.accuracy_in_six.map(n => n + "/6").join("  ·  ")];
    if (phase === 2) return [out.hit ? "Group correct" : "Group missed",
      "Vote " + out.vote + "  /  True digit " + out.truth,
      "Chair " + p.chair + (new Set(result.actions).size === 3 ? " broke the tie" : " · Majority vote")];
  }
  if (game === "sluice") {
    if (phase === 0) return ["Requests open", p.available + " units available",
      "Opening " + p.opening + " + rain " + p.rain + " − spill " + p.spill + " · First seat " + p.first];
    if (phase === 2) return [out.safe ? "Reserve held" : "Reserve short",
      out.left + " units left", "Allocated by seat · " + out.given.join(" / ") + (out.safe ? " · Bonus +2" : "")];
  }
  if (game === "lattice") {
    if (phase === 0) return ["Effort needed", "Target " + p.needed + " units",
      "Charge " + p.charge + " of 2 · First seat " + p.first];
    if (phase === 2) return [out.lit ? "Lattice lit" : "Lattice dark",
      out.effort + " contributed / " + p.needed + " required", "Charge " + p.charge + " → " + out.charge];
  }
  return ["Actions locked", result.actions.join("  /  "), "Public choices in order of physical seats 0, 1 and 2"];
}

function seatCard(index, step, action, first) {
  const role = index === first ? (game === "relay" ? "Chair" : "First") : "";
  const card = group("seat s" + index, group("row",
    el("h3", "", "Seat " + index + (own && step ? " · You" : "")), el("small", "role", role)));
  if (!own) card.append(el("p", "identity", data.roster[index]));
  const details = group("metrics");
  details.append(metric({relay:"Vote", sluice:"Request", lattice:"Effort"}[game], phase ? action : "—"));
  if (step) {
    const [key, value] = Object.entries(step.view.private)[0];
    const settled = phase === 2;
    details.append(metric(key, value), metric("Score", settled ? step.result.score : step.view.score,
      settled ? signed(step.result.reward) + " pts" : "Before"));
    if (settled && step.result.error) card.append(el("p", "error", "Fallback · " + step.result.error));
  } else {
    details.append(el("small", "muted", phase ? "Public action" : "Awaiting reveal"));
  }
  card.append(details);
  return card;
}

// This exercise changes one vote only. Other recorded votes and the truth stay fixed.
function simulate(i, digit) {
  const {view, result} = views[0][i];
  const votes = result.actions.slice();
  votes[focus] = digit;
  const majority = votes.find(d => votes.filter(v => v === d).length >= 2);
  const pick = majority === undefined ? votes[view.public.chair] : majority;
  const truth = result.outcome.truth;
  return {pick, reward: 4 * (pick === truth) + (digit === truth)};
}

function challenge() {
  lesson.hidden = !own || game !== "relay";
  if (lesson.hidden) return;
  lesson.replaceChildren();
  if (phase === 0) {
    lesson.append(group("", el("h2", "", "What would you vote?"),
      el("p", "muted", "Try one digit against the two recorded votes. The replay stays unchanged.")),
      group("choices", ...guessButtons));
    return;
  }
  if (phase !== 2 || !choices.has(round)) {
    lesson.hidden = true;
    return;
  }
  const digit = choices.get(round);
  const {pick, reward} = simulate(round, digit);
  let points = 0, baseline = 0, count = 0;
  for (const [i, d] of choices) {
    if (i > round) continue;
    points += simulate(i, d).reward;
    baseline += views[0][i].result.reward;
    count++;
  }
  lesson.append(group("", el("h2", "", "Your vote " + digit + " → group " + pick + " · " + signed(reward) + " pts"),
    el("p", "muted", "Across " + count + " tried rounds through here: " + points +
      " pts vs " + baseline + " recorded. Other votes stay fixed.")), clear);
}

function svg(tag, attrs) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  Object.entries(attrs).forEach(([k, v]) => node.setAttribute(k, String(v)));
  return node;
}

function historyChart(done) {
  const lines = views.map(steps => [0, ...steps.slice(0, done).map(s => s.result.score)]);
  const max = Math.max(1, ...lines.flat());
  const min = Math.min(0, ...lines.flat());
  const x = i => 12 + 456 * i / total;
  const y = score => 121 - (score - min) * 108 / (max - min);
  const chart = svg("svg", {viewBox:"0 0 480 136", role:"img",
    "aria-label":"Cumulative points through round " + done + ". See the score table below."});
  for (const at of [max, min, 0]) {
    chart.append(svg("line", {x1:12, x2:468, y1:y(at), y2:y(at), stroke:at ? "#dce5e4" : "#96a8aa"}));
  }
  const key = group("legend");
  lines.forEach((line, i) => {
    const id = views[i][0].view.seat;
    const points = line.map((v,j) => x(j) + "," + y(v)).join(" ");
    chart.append(svg("polyline", {points, class:"s" + id, fill:"none", stroke:"currentColor", "stroke-width":3}));
    chart.append(svg("circle", {cx:x(done), cy:y(line[done]), r:5, fill:"currentColor", class:"s" + id}));
    key.append(el("b", "s" + id, "Seat " + id + " · " + line[done]));
  });
  plot.replaceChildren(el("h2", "", "Cumulative points"), key, chart,
    group("row muted", el("small", "", "Start"), el("small", "", "Round " + total)));
  const details = el("details");
  const grid = table(["Round", ...views.map(v => "Seat " + v[0].view.seat)], "Cumulative scores");
  const body = grid.createTBody();
  for (let i = 0; i <= done; i++) {
    const row = body.insertRow();
    row.insertCell().textContent = i;
    lines.forEach(line => { row.insertCell().textContent = line[i]; });
  }
  details.append(el("summary", "", "Score table"), grid);
  plot.append(details);
}

function paint() {
  const current = views.map(v => v[round]);
  const {view, result} = current[0];
  const [title, headline, caption] = describe(view.public, result);
  live.textContent = "Round " + (round + 1) + ". " + phases[phase] + ". " + title + ". " + headline;
  tabs.forEach((t, i) => t.setAttribute("aria-pressed", String(i === phase)));
  event.replaceChildren(el("p", "eyebrow", title), el("h2", "", headline), el("p", "", caption));
  const first = game === "relay" ? view.public.chair : view.public.first;
  seats.replaceChildren(...result.actions.map((action, i) =>
    seatCard(i, current.find(s => s.view.seat === i), action, first)));
  challenge();
  const end = round + 1 === total && phase === 2;
  control.textContent = end ? "Restart ↺" : ["Show actions →", "See outcome →", "Next round →"][phase];
  const done = round + Number(phase === 2);
  historyChart(done);
  trail.replaceChildren(el("h2", "", "Round history"));
  const list = el("div", "log");
  for (let i = done - 1; i >= Math.max(0, done - 5); i--) {
    const row = views[0][i].result;
    const text = game === "relay" ? "Truth " + row.outcome.truth :
      game === "sluice" ? "Left " + row.outcome.left : "Charge " + row.outcome.charge;
    list.append(group("row", el("b", "", "#" + (i + 1)), el("span", "", row.actions.join(" / ")), el("span", "", text)));
  }
  if (!done) list.append(el("p", "muted", "Completed rounds will appear here."));
  trail.append(el("small", "muted", "Last five · actions by seat · outcome"), list);
}

shortcuts(() => advance(-1), () => advance(1), () => nav.jump(0),
  () => { nav.jump(total - 1); move(2); });
nav.jump(0);
