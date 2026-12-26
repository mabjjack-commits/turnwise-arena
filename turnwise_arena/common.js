"use strict";
const data = JSON.parse(document.getElementById("payload").textContent);
const app = document.getElementById("app");
const names = {relay: "Relay", sluice: "Sluice", lattice: "Lattice"};
const rules = {
  relay: "Vote for a digit. The majority wins, with the chair breaking a three-way tie. Earn 4 for a correct group vote and 1 for a correct personal vote.",
  sluice: "Request 0–2 units. Serve first units before seconds, in priority order. Earn value per unit, lose 2 per shortage and gain 2 if at least 4 remain.",
  lattice: "Contribute 0–2 units. Earn 4 when the group meets the target. Always pay your private cost per unit. Success raises charge, failure lowers it."
};

function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
}

function group(cls, ...children) {
  const node = el("div", cls);
  node.append(...children);
  return node;
}

function button(text, handler, cls = "") {
  const node = el("button", cls, text);
  node.type = "button";
  node.addEventListener("click", handler);
  return node;
}

function intro(game, caption) {
  app.append(group("intro", group("", el("p", "eyebrow", caption), el("h1", "", names[game])),
    el("p", "rules", rules[game])));
}

function metric(label, value, hint) {
  const block = group("metric", el("span", "muted", label), el("strong", "", value));
  if (hint !== undefined) block.append(el("small", "", hint));
  return block;
}

const signed = n => (n > 0 ? "+" : "") + n;
const pct = n => (n * 100).toFixed(1) + "%";
const fixed = n => n.toFixed(2);

function navigatorBar(label, count, onChange) {
  let current = 0;
  const readout = el("b");
  const track = el("input");
  track.type = "range";
  track.min = "1";
  track.max = String(count);
  track.setAttribute("aria-label", label);
  track.addEventListener("input", () => jump(Number(track.value) - 1));
  const prev = button("←", () => jump(current - 1));
  const next = button("→", () => jump(current + 1));
  prev.setAttribute("aria-label", "Previous " + label.toLowerCase());
  next.setAttribute("aria-label", "Next " + label.toLowerCase());

  function jump(index) {
    if (index < 0 || index >= count) return;
    current = index;
    track.value = String(index + 1);
    readout.textContent = label + " " + (index + 1) + " / " + count;
    track.setAttribute("aria-valuetext", readout.textContent);
    prev.disabled = index === 0;
    next.disabled = index === count - 1;
    onChange(index);
  }

  const row = group("nav", readout, prev, track, next);
  app.append(row);
  return {jump, track};
}

function shortcuts(back, forward, first, last) {
  document.addEventListener("keydown", event => {
    if (event.altKey || event.metaKey || event.ctrlKey || event.shiftKey ||
        event.target.matches("input,select,textarea")) return;
    const run = {ArrowLeft: back, ArrowRight: forward, Home: first, End: last}[event.key];
    if (typeof run === "function") {
      event.preventDefault();
      run();
    }
  });
}

function table(columns, caption) {
  const grid = el("table");
  grid.append(el("caption", "sr", caption));
  const header = grid.createTHead().insertRow();
  columns.forEach(name => {
    const th = el("th", "", name);
    th.scope = "col";
    header.append(th);
  });
  return grid;
}
