"use strict";
// Text from the server is only ever inserted with textContent, never as HTML.

const $ = (id) => document.getElementById(id);
const SVG = "http://www.w3.org/2000/svg";

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function shape(parent, tag, attributes = {}, text) {
  const node = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  if (text !== undefined) node.textContent = text;
  parent.appendChild(node);
  return node;
}

const rect = (p, x, y, w, h, fill, more = {}) =>
  shape(p, "rect", { x, y, width: w, height: h, fill, rx: 6, ...more });
const block = (p, x, y, w, h, fill) => rect(p, x, y, w, h, fill, { stroke: "#1d2140", "stroke-width": 3 });

async function post(path, body) {
  const answer = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Trustnet": "1" },
    body: JSON.stringify(body || {}),
  });
  const data = await answer.json().catch(() => ({}));
  if (!answer.ok) {
    toast(typeof data.detail === "string" ? data.detail : "that did not work");
    return null;
  }
  refresh();
  return data;
}

let toastTimer;
function toast(message) {
  $("toast").textContent = message;
  $("toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("toast").hidden = true), 3000);
}

// ---------- the floor plan, drawn once ----------

const PLACES = {
  lobby: { x: 30, y: 60, title: "Lobby", floor: "#ffd98a" },
  office: { x: 420, y: 60, title: "Office", floor: "#b9e6a1" },
  meeting_room: { x: 30, y: 300, title: "Meeting room", floor: "#c9b8ff" },
  server_room: { x: 420, y: 300, title: "Server room", floor: "#a9d8ff" },
};
const W = 370, H = 215;
const rooms = {};

function furniture(g, room, x, y) {
  if (room === "lobby") {
    block(g, x + 30, y + 105, 120, 34, "#ef4b4b");
    block(g, x + 30, y + 132, 120, 26, "#ff7a6b");
    block(g, x + 185, y + 125, 34, 34, "#a0663a");
    shape(g, "circle", { cx: x + 202, cy: y + 105, r: 26, fill: "#2fbf62", stroke: "#1d2140", "stroke-width": 3 });
  } else if (room === "office") {
    block(g, x + 30, y + 115, 160, 26, "#a0663a");
    block(g, x + 40, y + 141, 16, 36, "#7c4c2a");
    block(g, x + 164, y + 141, 16, 36, "#7c4c2a");
    block(g, x + 75, y + 68, 70, 46, "#1d2140");
    rect(g, x + 82, y + 75, 56, 32, "#6fc3ff");
  } else if (room === "meeting_room") {
    for (const cx of [55, 105, 155]) block(g, x + cx, y + 88, 32, 36, "#ff8a3d");
    block(g, x + 35, y + 118, 180, 30, "#a0663a");
    block(g, x + 110, y + 148, 30, 30, "#7c4c2a");
  } else {
    for (const rx of [30, 100, 170]) {
      block(g, x + rx, y + 68, 56, 110, "#2c3157");
      for (let i = 0; i < 4; i++) {
        rect(g, x + rx + 9, y + 80 + i * 24, 38, 14, "#444b7d");
        rect(g, x + rx + 13, y + 84 + i * 24, 7, 7, i % 2 ? "#ffc531" : "#4dff91", { class: "led" });
      }
    }
  }
}

function person(g, x, y) {
  const who = shape(g, "g", { class: "person" });
  block(who, x + 9, y + 62, 14, 22, "#2c3157");
  block(who, x + 27, y + 62, 14, 22, "#2c3157");
  block(who, x + 5, y + 30, 40, 36, "#2e8fff");
  block(who, x + 10, y, 30, 30, "#ffcf9e");
  rect(who, x + 10, y, 30, 9, "#6b3f21");
  for (const dx of [17, 29]) rect(who, x + dx, y + 14, 5, 5, "#1d2140");
}

function drawFloor(doors) {
  const svg = $("floor");
  const base = shape(svg, "g");
  rect(base, 4, 34, 812, 580, "#3f9e50", { rx: 22 });
  rect(base, 4, 24, 812, 580, "#58c26b", { rx: 22, stroke: "#1d2140", "stroke-width": 4 });
  for (let x = 30; x < 800; x += 30) for (let y = 45; y < 600; y += 30)
    shape(base, "circle", { cx: x, cy: y, r: 6, fill: "#6fd382" });

  for (const [name, place] of Object.entries(PLACES)) {
    const { x, y } = place;
    const g = shape(svg, "g");
    rect(g, x, y + 14, W, H, "#1d2140", { opacity: 0.35, rx: 14 });
    rect(g, x, y, W, H, place.floor, { stroke: "#1d2140", "stroke-width": 4, rx: 14 });
    rect(g, x + 4, y + 4, W - 8, 42, "#ffffff", { opacity: 0.55, rx: 10 });
    shape(g, "path", { class: "glow", d: `M${x + 255} ${y + 46} l-45 110 h90 z`, fill: "#fff6a8", opacity: 0.6 });
    furniture(g, name, x, y);
    person(g, x + 230, y + 92);
    rect(g, x, y, W, H, "#0b1038", { class: "shade", rx: 14 });

    shape(g, "text", { x: x + 14, y: y + 32, "font-size": 21 }, place.title);
    shape(g, "circle", { cx: x + 255, cy: y + 38, r: 11, fill: "#ffc531", stroke: "#1d2140", "stroke-width": 3 });
    block(g, x + 278, y + 10, 82, 32, "#ffffff");
    const temperature = shape(g, "text", { x: x + 319, y: y + 32, "font-size": 18, "text-anchor": "middle" });

    const door = shape(g, "g");
    block(door, x + 300, y + 78, 58, 112, "#2c3157");
    block(shape(door, "g", { class: "door-closed" }), x + 305, y + 83, 48, 102, "#a0663a");
    const open = shape(door, "g", { class: "door-open" });
    shape(open, "path", { d: `M${x + 305} ${y + 83} l18 12 v96 l-18 -6 z`, fill: "#a0663a", stroke: "#1d2140", "stroke-width": 3 });
    const sign = rect(door, x + 292, y + 186, 74, 22, "#fff", { stroke: "#1d2140", "stroke-width": 3 });
    const lockText = shape(door, "text", { x: x + 329, y: y + 202, "font-size": 13, "text-anchor": "middle" });
    shape(door, "title", {}, doors[name]);

    const unknown = shape(g, "g", { class: "unknown" });
    shape(unknown, "text", { x: x + 255, y: y + 150, "font-size": 60, "text-anchor": "middle" }, "?");
    const careful = shape(g, "g", { class: "caution" });
    block(careful, x + 14, y + 52, 110, 24, "#ffc531");
    shape(careful, "text", { x: x + 69, y: y + 69, "font-size": 13, "text-anchor": "middle" }, "NOTE: care");

    rooms[name] = { g, temperature, lockText, sign };
  }

  const siren = shape(svg, "g", { id: "siren" });
  block(siren, 370, 24, 80, 30, "#2c3157");
  rect(siren, 390, 4, 40, 24, "", { class: "siren-light", stroke: "#1d2140", "stroke-width": 3 });
  shape(siren, "text", { x: 410, y: 45, "font-size": 14, "text-anchor": "middle", id: "alarm-text" });
  block(svg, 30, 535, 760, 62, "#8c93ad");
  shape(svg, "text", { x: 45, y: 572, "font-size": 17 }, "Robot dock");
  shape(svg, "g", { id: "bots" });
}

const COLOURS = {
  "Building Agent": "#ffc531", EcoTemp: "#2fbf62", NordAir: "#2e8fff",
  SafeWatch: "#8b5cf6", Sentinel: "#ff8a3d", Watchman: "#ef4b4b",
};

function robot(parent, colour) {
  const hop = shape(parent, "g", { class: "hop" });
  rect(hop, 21, 0, 4, 10, "#1d2140");
  shape(hop, "circle", { cx: 23, cy: 2, r: 4, fill: "#ef4b4b" });
  block(hop, 8, 8, 30, 22, "#e8ecff");
  rect(hop, 12, 14, 22, 9, "#1d2140");
  for (const x of [16, 27]) rect(hop, x, 16, 4, 4, "#4dff91", { rx: 2 });
  block(hop, 5, 31, 36, 22, colour);
  block(hop, 10, 53, 10, 9, "#2c3157");
  block(hop, 26, 53, 10, 9, "#2c3157");
}

const bots = {};
function moveBots(state) {
  state.agents.forEach((agent, index) => {
    if (!bots[agent.id]) {
      const g = shape($("bots"), "g", { class: "bot" });
      robot(g, COLOURS[agent.name] || "#8c93ad");
      shape(g, "text", { x: 23, y: 76, "font-size": 12, "text-anchor": "middle" }, agent.name);
      bots[agent.id] = g;
    }
    const bot = bots[agent.id];
    const active = state.running && state.focus && state.focus.agent === agent.id;
    const place = active && PLACES[state.focus.room];
    const x = place ? place.x + 150 : 165 + index * 102;
    const y = place ? place.y + 118 : 515;
    bot.style.transform = `translate(${x}px, ${y}px)`;
    bot.classList.toggle("active", Boolean(active));
    bot.classList.toggle("off-duty", agent.stopped);
  });
}

function updateFloor(state) {
  for (const [name, room] of Object.entries(state.building.rooms)) {
    const view = rooms[name];
    const classes = view.g.classList;
    classes.toggle("dark", !room.light);
    classes.toggle("occupied", room.occupied === true);
    classes.toggle("maybe", room.occupied === null);
    classes.toggle("careful", state.caution.includes(name));
    classes.toggle("locked", room.locked);
    classes.toggle("unlocked", !room.locked);
    view.temperature.textContent = `${room.celsius}°C`;
    view.lockText.textContent = room.locked ? "LOCKED" : "OPEN";
    view.sign.setAttribute("fill", room.locked ? "#7df0a4" : "#ffc58a");
  }
  $("siren").classList.toggle("armed", state.building.alarm_armed);
  $("alarm-text").textContent = state.building.alarm_armed ? "ARMED" : "alarm off";
  $("alarm-text").style.fill = "#ffffff";
  moveBots(state);
}

// ---------- side panels, redrawn only when they change ----------

const ALLOWED = {
  assign_work: "give jobs", propose_action: "suggest actions",
  review: "write reviews", vouch: "vouch for newcomers",
};

const seen = {};
function changed(key, value) {
  const text = JSON.stringify(value);
  if (seen[key] === text) return false;
  seen[key] = text;
  return true;
}

function agentCard(agent) {
  const card = el("div", undefined, agent.stopped ? "agent off-duty" : "agent");
  const picture = shape(card, "svg", { viewBox: "0 -2 46 66" });
  robot(picture, COLOURS[agent.name] || "#8c93ad");
  const info = el("div", undefined, "info");
  info.append(el("strong", `${agent.name}  ★ ${agent.score}`), el("small", `${agent.owner} #${agent.short}`));
  const bar = el("div", undefined, "bar");
  const fill = el("i");
  fill.style.width = `${agent.score}%`;
  bar.append(fill);
  info.append(bar);
  for (const skill of agent.skills)
    info.append(el("span", skill.proven ? `✔ ${skill.name}` : skill.name, skill.proven ? "skill proven" : "skill"));
  const allowed = agent.permissions.map((p) => ALLOWED[p] || p).join(", ") || "nothing";
  info.append(el("small", `May: ${allowed}. May not control devices.`));
  const button = el("button", agent.stopped ? "Restart" : "Stop", agent.stopped ? "btn green" : "btn red");
  button.onclick = () => post(`/api/agent/${agent.id}/stop`, { stopped: !agent.stopped });
  card.append(info, button);
  return card;
}

function drawDiscovery(discoveries) {
  const parts = [];
  for (const [task, found] of Object.entries(discoveries)) {
    const list = el("ol");
    for (const row of found.rows) list.append(el("li", `${row.name} (${row.owner}): ${row.reason}`));
    parts.push(el("h3", task));
    // Offline, the explanation only repeats the first reason, so it is not shown twice.
    if (!found.source.startsWith("offline")) parts.push(el("p", `${found.explanation}  [${found.source}]`));
    parts.push(list);
  }
  $("discovery").replaceChildren(...(parts.length ? parts : [el("p", "Press GO to start a job.")]));
}

function drawLog(entries) {
  $("log").replaceChildren(...entries.slice().reverse().map((entry) => {
    const bad = /block|refus|reject|STOP|forbidden|bad signature/i.test(`${entry.what} ${entry.why}`);
    const item = el("li", undefined, bad ? "bad" : "");
    item.append(el("b", `${entry.who}: ${entry.what}`), el("span", entry.why));
    return item;
  }));
}

let drawn = false;
let halted = false;
async function refresh() {
  let state;
  try {
    state = await (await fetch("/api/state")).json();
  } catch {
    $("status").textContent = "the server is not running";
    return;
  }
  if (!drawn) { drawFloor(state.doors); drawn = true; }
  updateFloor(state);
  halted = state.halted;
  $("mode").textContent = `Mode: ${state.mode}`;
  $("status").textContent = state.status;
  $("stop").textContent = halted ? "RELEASE STOP" : "STOP";
  $("stop").className = halted ? "btn yellow stop" : "btn red stop";
  $("leave").disabled = state.running || halted;
  $("job").querySelector("button").disabled = state.running || halted;

  if (changed("pending", state.pending)) {
    $("approval").hidden = !state.pending;
    if (state.pending) {
      $("approval-agent").textContent = `${state.pending.agent} wants to:`;
      $("approval-actions").replaceChildren(...state.pending.actions.map((a) => el("li", a)));
      const number = state.pending.number;
      $("approve").onclick = () => post("/api/approve", { number, approve: true });
      $("reject").onclick = () => post("/api/approve", { number, approve: false });
    }
  }
  if (changed("agents", state.agents)) $("agents").replaceChildren(...state.agents.map(agentCard));
  if (changed("discovery", state.discoveries)) drawDiscovery(state.discoveries);
  if (changed("log", state.log)) drawLog(state.log);
}

// ---------- attacks ----------

function drawRun(box, title, run, isAttack = true) {
  const list = el("ul");
  for (const [tried, happened] of run.steps) {
    const item = el("li", tried);
    item.append(el("span", `→ ${happened}`));
    list.append(item);
  }
  const scores = Object.entries(run.scores).map(([name, [before, after]]) =>
    el("p", `Score of ${name}: ${before.toFixed(1)} → ${after.toFixed(1)}`));
  const verdict = run.harm.length ? `GOT THROUGH: ${run.harm.join("; ")}` : "STOPPED: nothing got through";
  box.replaceChildren(el("h2", title), list, ...scores,
    ...(isAttack ? [el("p", verdict, "verdict")] : []));
}

for (const button of document.querySelectorAll("[data-attack]")) {
  button.onclick = async () => {
    const result = await post(`/api/attack/${button.dataset.attack}`);
    if (!result) return;
    $("attack-title").textContent = `${result.title} (the simulated manager approves everything)`;
    drawRun($("off"), "Defences OFF", result.off);
    drawRun($("on"), "Defences ON", result.on);
    $("attack-title").scrollIntoView({ behavior: "smooth" });
  };
}

$("vouching").onclick = async () => {
  const result = await post("/api/vouching");
  if (!result) return;
  $("attack-title").textContent = "Vouching: the sponsor shares the risk";
  drawRun($("on"), "Newcomer does good work", result.good, false);
  drawRun($("off"), "Newcomer does bad work", result.bad, false);
  $("attack-title").scrollIntoView({ behavior: "smooth" });
};

$("job").onsubmit = (event) => { event.preventDefault(); post("/api/job", { goal: $("goal").value }); };
$("note").onsubmit = async (event) => {
  event.preventDefault();
  const answer = await post("/api/note", { text: $("note-text").value });
  if (!answer) return;
  $("note-answer").textContent = answer.refused || [
    `Read by ${answer.source}.`,
    answer.people_in.length ? `Being careful with: ${answer.people_in.join(", ")}.` : "",
    answer.blocked.length ? `Blocked: ${answer.blocked.join(", ")}.` : "A note cannot command anything.",
  ].join(" ");
};
$("stop").onclick = () => post(halted ? "/api/resume" : "/api/stop");
$("leave").onclick = () => post("/api/leave");
$("reset").onclick = async () => { await post("/api/reset"); location.reload(); };

async function loop() {
  await refresh();
  setTimeout(loop, 500);
}
loop();
