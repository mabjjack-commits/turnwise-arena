const labels = ["A", "B", "C"];
const count = data.groups.length;
let current = 0;
let selected = "A";
const eventName = {lit:"Lattice lit", safe:"Reserve held", hit:"Group correct"}[data.event];

intro(data.game, count + " matched seeds · 6 orders each · " + data.rounds + " rounds");
const tiles = group("seats");
const controls = labels.map((id, i) => {
  const player = data.players[id];
  const choice = button("Track " + id + " · " + player.policy, () => {
    selected = id;
    paint();
  });
  const stats = group("metrics", metric("Mean", fixed(player.score.mean)),
    metric("SD", fixed(player.score.sd)), metric("Range", fixed(player.score.min) + " to " + fixed(player.score.max)));
  tiles.append(group("seat s" + i, choice, stats));
  return choice;
});

const context = group("intro", el("h2", "", "Matched rotations"),
  el("p", "rules", "Each row uses the same random events. Orders list identities at seats 0, 1 and 2."));
app.append(tiles, context);
const nav = navigatorBar("Seed group", count, i => { current = i; paint(); });
const live = el("p", "sr");
live.setAttribute("role", "status");
const scores = group("panel");
const seats = group("panel");
const gaps = group("panel");
const hints = el("p", "muted help", "← / → change seed group · Home / End jump to first or last");
app.append(live, scores, hints, group("lower", seats, gaps),
  el("p", "muted notes", "Means, population SD and ranges use the six-order average for each seed. " +
    "Paired gaps subtract within each seed. Orders share draws and are not independent trials. " +
    "The comparison omits the original seed numbers."));

function paint() {
  const groupRows = data.groups[current];
  controls.forEach((c, i) => c.setAttribute("aria-pressed", String(labels[i] === selected)));
  const grid = table(["Order", ...labels, data.event], "Match points by identity and successful rounds");
  const body = grid.createTBody();
  const bySeat = [0, 0, 0];
  let events = 0;
  groupRows.forEach(match => {
    const seat = match.order.indexOf(selected);
    bySeat[seat] += match.scores[selected] / 2;
    events += match.events;
    const row = body.insertRow();
    const order = el("th");
    order.scope = "row";
    [...match.order].forEach(id => order.append(el("span", id === selected ? "tracked" : "", id)));
    row.append(order);
    labels.forEach(id => {
      const cell = row.insertCell();
      cell.textContent = match.scores[id];
      if (id === selected) cell.className = "tracked";
    });
    row.insertCell().textContent = match.events;
  });
  const average = bySeat.reduce((a,b) => a + b) / 3;
  const title = selected + " · " + data.players[selected].policy + " averaged " + fixed(average) + " pts";
  live.textContent = "Seed group " + (current + 1) + ". " + title;
  scores.replaceChildren(group("row summary", el("h2", "", title),
    el("p", "muted", eventName + " · " + pct(events / (6 * data.rounds)) + " of rounds")), grid);
  const seatTable = table(["Seat", "This group", "All groups"], "Means at each seat");
  const seatRows = seatTable.createTBody();
  bySeat.forEach((v, i) => {
    const row = seatRows.insertRow();
    row.insertCell().textContent = i;
    row.insertCell().textContent = fixed(v);
    row.insertCell().textContent = fixed(data.players[selected].seat_means[i]);
  });
  seats.replaceChildren(el("h2", "", "Seat effects · " + selected), seatTable,
    el("p", "muted notes", "Two appearances per seat in each group."));
  const pairs = table(["Pair", "Mean", "SD"], "Paired score differences across all groups");
  const pairedRows = pairs.createTBody();
  Object.entries(data.gaps).forEach(([pair, values]) => {
    const row = pairedRows.insertRow();
    row.insertCell().textContent = pair;
    row.insertCell().textContent = fixed(values.mean);
    row.insertCell().textContent = fixed(values.sd);
  });
  gaps.replaceChildren(el("h2", "", "Paired gaps · all groups"), pairs,
    el("p", "muted notes", eventName + " · " + pct(data.rate.mean) + " overall"));
}

shortcuts(() => nav.jump(current - 1), () => nav.jump(current + 1),
  () => nav.jump(0), () => nav.jump(count - 1));
nav.jump(0);
