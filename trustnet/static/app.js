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
  shape(svg, "g", { id: "show" }); // the attack replay
}

const COLOURS = {
  "Building Agent": "#ffc531", EcoTemp: "#2fbf62", NordAir: "#2e8fff",
  SafeWatch: "#8b5cf6", Sentinel: "#ff8a3d", Watchman: "#ef4b4b",
  LockBox: "#0fb5a6",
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
  // Fake accounts with no skills get a card but no robot.
  const shown = state.agents.filter((a) => a.skills.length || a.name === "Building Agent");
  const gap = Math.min(91, 640 / Math.max(1, shown.length - 1));
  shown.forEach((agent, index) => {
    if (!bots[agent.id]) {
      const g = shape($("bots"), "g", { class: "bot" });
      robot(g, COLOURS[agent.name] || "#8c93ad");
      shape(g, "text", { x: 23, y: 76, "font-size": 12, "text-anchor": "middle" }, agent.name.split(" ")[0]);
      g.dataset.name = agent.name;
      bots[agent.id] = g;
    }
    const bot = bots[agent.id];
    const active = state.running && state.focus && state.focus.agent === agent.id;
    const place = active && PLACES[state.focus.room];
    const x = place ? place.x + 150 : 145 + index * gap;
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
  review: "write reviews",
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
  for (const skill of agent.skills) {
    const label = `${skill.name.replace("_", " ")} ${skill.score}`;
    info.append(el("span", skill.proven ? `✔ ${label}` : label, skill.proven ? "skill proven" : "skill"));
  }
  const allowed = agent.permissions.map((p) => ALLOWED[p] || p).join(", ") || "nothing";
  info.append(el("small", `May: ${allowed}. May not control devices.`));
  const button = el("button", agent.stopped ? "Restart" : "Stop", agent.stopped ? "btn green" : "btn red");
  button.onclick = () => post(`/api/agent/${agent.id}/stop`, { stopped: !agent.stopped });
  const renew = el("button", "New key", "btn blue");
  renew.onclick = async () => {
    if (await post(`/api/agent/${agent.id}/replace-key`)) toast(`${agent.name} has new keys. The old ones are dead.`);
  };
  const buttons = el("div", undefined, "buttons");
  buttons.append(button, renew);
  card.append(info, buttons);
  return card;
}

function drawDiscovery(discoveries) {
  const parts = [];
  for (const [task, found] of Object.entries(discoveries)) {
    const box = el("div", undefined, "task");
    box.append(el("h3", task.replace("_", " ")));
    // Offline, the explanation only repeats the first reason, so it is not shown twice.
    if (!found.source.startsWith("offline")) box.append(el("p", `${found.explanation}  [${found.source}]`));
    const list = el("ol");
    const others = []; // agents that do other work get one line together
    for (const row of found.rows) {
      if (row.reason === "none of the needed skills") others.push(row.name);
      else list.append(el("li", `${row.name} (${row.owner}): ${row.reason}`));
    }
    box.append(list);
    if (others.length) box.append(el("small", `Other skills: ${others.join(", ")}`));
    if (found.inspection) box.append(el("p", `Inspected by ${found.inspection}`));
    parts.push(box);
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
  doorNames = state.doors;
  live = state;
  if (!replaying) updateFloor(state);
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
  if (!replaying && changed("agents", state.agents)) $("agents").replaceChildren(...state.agents.map(agentCard));
  if (changed("discovery", state.discoveries)) drawDiscovery(state.discoveries);
  if (!replaying && changed("log", state.log)) drawLog(state.log);
}

// ---------- attacks ----------

// ---------- animation: replays the moments recorded during the real run ----------

const TRICKS = ["Fake name", "Changed message", "Old copy", "Own name"];

const VISITORS = {
  Attacker: "#2c3157", SafeWatch: "#8b5cf6", Sentinel: "#ff8a3d", LockBox: "#0fb5a6",
  
};

function setMeters(meters) {
  $("meters").replaceChildren(...meters.map(([name, score]) => {
    const row = el("div", undefined, "meter");
    const bar = el("div", undefined, "bar");
    const fill = el("i");
    fill.style.width = `${score}%`;
    bar.append(fill);
    row.append(el("span", `${name}  ★ ${score}`), bar);
    return row;
  }));
}

const MARKS = { pass: "✔ passed", fail: "✖ CAUGHT HERE", "not reached": "– not needed" };

// The fake message and the security checks; verdicts appear once it is judged.
function showMessage(frame, judged) {
  if (!frame.message) return $("inspector").replaceChildren();
  const fields = el("dl");
  for (const [name, value] of Object.entries(frame.message))
    fields.append(el("dt", name), el("dd", value));
  const checks = el("ol");
  for (const [label, result] of frame.checks) {
    const item = el("li", undefined, judged ? result.replace(" ", "-") : "");
    item.append(el("span", label), el("b", judged ? MARKS[result] : "checking..."));
    checks.append(item);
  }
  $("inspector").replaceChildren(el("h3", "The message that arrived"), fields,
                                 el("h3", "Your defence checks it"), checks);
}

// Which of the four tricks this is, and which have already been blocked.
function showTracker(frame, judged) {
  if (!frame.message) return $("tracker").replaceChildren();
  $("tracker").replaceChildren(...TRICKS.map((title, i) => {
    const done = i < frame.trick || (i === frame.trick && judged);
    const now = i === frame.trick && !judged;
    return el("span", `${done ? "✔ blocked: " : ""}${i + 1}. ${title}`,
              done ? "done" : now ? "now" : "");
  }));
}

// ---------- the replay, drawn on the main floor plan ----------

let showing = 0; // a new animation cancels the one before
let replaying = false; // while true, the floor, cards and log wait for the replay
let doorNames = {}; // room -> name of its door
let live = null; // the last state the server sent
const wait = (ms) => new Promise((done) => setTimeout(done, ms));

// The doors, lights and alarm as they were at this moment of the attack.
function paintFloor(frame, door) {
  if (!frame.door) return;
  for (const [name, view] of Object.entries(rooms)) {
    const locked = doorNames[name] === frame.door ? door.locked : true;
    const classes = view.g.classList;
    classes.toggle("locked", locked);
    classes.toggle("unlocked", !locked);
    classes.toggle("dark", door.armed);
    for (const gone of ["occupied", "maybe", "careful"]) classes.remove(gone);
    view.lockText.textContent = locked ? "LOCKED" : "OPEN";
    view.sign.setAttribute("fill", locked ? "#7df0a4" : "#ffc58a");
  }
  $("siren").classList.toggle("armed", door.armed);
  $("alarm-text").textContent = door.armed ? "ARMED" : "alarm off";
}

function actor(layer, colour, label, x, y) {
  const g = shape(layer, "g", { class: "bot actor" });
  robot(g, colour);
  rect(g, -34, 66, 114, 18, "#fff", { stroke: "#1d2140", "stroke-width": 2 });
  shape(g, "text", { x: 23, y: 79, "font-size": 12, "text-anchor": "middle" }, label);
  g.style.transform = `translate(${x}px, ${y}px)`;
  return g;
}

// The attacker wears SafeWatch's colour and a name badge.
function disguise(bot) {
  block(bot, 5, 31, 36, 22, VISITORS.SafeWatch);
  block(bot, -13, -22, 72, 20, "#fff");
  shape(bot, "text", { x: 23, y: -8, "font-size": 11, "text-anchor": "middle" }, "“SafeWatch”");
}

// The attacker's command and the network's barrier in front of the door.
function sending(layer, place) {
  const shield = shape(layer, "g", { class: "shield" });
  rect(shield, place.x + 264, place.y + 72, 22, 122, "#2e8fff", { stroke: "#1d2140", "stroke-width": 3 });
  shape(shield, "text", { "font-size": 12, "text-anchor": "middle",
    transform: `translate(${place.x + 280}, ${place.y + 133}) rotate(-90)` }, "NETWORK");
  const letter = shape(layer, "g", { class: "letter" });
  block(letter, 0, 0, 56, 26, "#fff");
  shape(letter, "text", { x: 28, y: 18, "font-size": 11, "text-anchor": "middle" }, "UNLOCK");
  const move = (dx, shown) => {
    letter.style.opacity = shown ? 1 : 0;
    letter.style.transform = `translate(${place.x + dx}px, ${place.y + 130}px)`;
  };
  return { shield, move };
}

function clearShow() {
  $("show").replaceChildren();
  for (const bot of Object.values(bots)) bot.style.display = "";
}

async function play(frames, token) {
  const fast = frames.length > 7;
  let who = null, bot = null;
  for (const frame of frames) {
    const attack = Boolean(frame.message);
    if (attack) who = null; // walks up again for each trick
    const room = Object.keys(doorNames).find((name) => doorNames[name] === frame.door);
    const place = PLACES[room];
    const spot = place ? [place.x + 105, place.y + 112] : [250, 245];
    const key = `${frame.who} ${spot}`;
    paintFloor(frame, frame.before);
    if (!$("meters").children.length) setMeters(frame.meters);
    $("stamp").textContent = "";
    $("stamp").className = "stamp";
    $("speech").textContent = `${frame.who}: ${frame.says}`;
    showTracker(frame, false);
    showMessage(frame, false);
    if (who !== key) {
      who = key;
      clearShow();
      for (const dock of Object.values(bots))
        if (!attack && dock.dataset.name === frame.who) dock.style.display = "none";
      bot = actor($("show"), VISITORS[frame.who] || COLOURS[frame.who] || "#8c93ad",
                  attack ? "attacker" : frame.who, 40, 515);
      bot.getBoundingClientRect(); // apply the start position before walking
      bot.style.transition = `transform ${fast ? 0.45 : 1.1}s ease-in-out`;
      bot.style.transform = `translate(${spot[0]}px, ${spot[1]}px)`;
      // Without a door, the scene shows the agent being praised or given work.
      if (!frame.door) actor($("show"), "#ff5fa2", frame.meters[0][0], 520, 245);
    }
    let command = null;
    if (attack) {
      if (frame.disguised) disguise(bot);
      command = sending($("show"), place);
      command.move(150, false);
      await wait(1200);
      if (token !== showing) return;
      command.move(150, true); // the command appears, then flies to the network
      await wait(500);
      command.move(206, true);
    }
    await wait(fast ? 650 : attack ? 2200 : 1600);
    if (token !== showing) return;
    paintFloor(frame, frame);
    setMeters(frame.meters);
    showMessage(frame, true);
    showTracker(frame, true);
    if (command) {
      command.shield.setAttribute("class", frame.safe ? "shield hit" : "shield");
      command.move(frame.safe ? 150 : 300, true); // bounced back, or through to the door
    }
    $("stamp").textContent = frame.result;
    $("stamp").className = frame.safe ? "stamp safe" : "stamp harm";
    await wait(fast ? 750 : attack ? 3200 : 1900);
    if (token !== showing) return;
    if (command) clearShow();
  }
}

function showReplay(title, frames) {
  const start = async () => {
    const token = ++showing;
    replaying = true;
    $("replay-box").hidden = $("replay-after").hidden = false;
    clearShow();
    if (live) updateFloor(live); // not what the replay before left on the map
    $("meters").replaceChildren();
    $("replay-title").textContent = title;
    await play(frames, token);
    if (token !== showing) return;
    await wait(1200);
    if (token !== showing) return;
    clearShow(); // the map and the cards go back to showing the live world
    replaying = false;
    $("speech").textContent = "Replay finished. The map and the scores now show the live world.";
    refresh();
  };
  $("replay").onclick = start;
  start();
  $("replay-box").scrollIntoView({ behavior: "smooth" });
}

function endReplay() {
  showing++;
  replaying = false;
  $("replay-box").hidden = $("replay-after").hidden = true;
  if (drawn) clearShow();
}

function drawSteps(run) {
  const list = el("ul");
  for (const [tried, happened] of run.steps) {
    const item = el("li", tried);
    item.append(el("span", `→ ${happened}`));
    list.append(item);
  }
  const scores = Object.entries(run.scores).map(([name, [before, after]]) =>
    el("p", `Score of ${name}: ${before.toFixed(1)} → ${after.toFixed(1)}`));
  const verdict = run.harm.length ? `GOT THROUGH: ${run.harm.join("; ")}` : "STOPPED: nothing got through";
  $("steps").replaceChildren(el("h2", "What happened, step by step"), list, ...scores,
                             el("p", verdict, "verdict"));
}

for (const button of document.querySelectorAll("[data-attack]")) {
  button.onclick = async () => {
    endReplay();
    replaying = true; // before asking, so the new scores do not appear ahead of the replay
    const result = await post(`/api/attack/${button.dataset.attack}`);
    if (!result) { replaying = false; return; }
    $("attack-title").textContent = `${result.title} (the simulated manager approves everything)`;
    drawSteps(result.run);
    showReplay(`Replaying: ${result.title}`, result.run.frames);
  };
}

$("job").onsubmit = (event) => { event.preventDefault(); endReplay(); post("/api/job", { goal: $("goal").value }); };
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
$("stop").onclick = () => { endReplay(); post(halted ? "/api/resume" : "/api/stop"); };
$("live").onclick = () => { endReplay(); refresh(); };
$("leave").onclick = () => { endReplay(); post("/api/leave"); };
$("reset").onclick = async () => { await post("/api/reset"); location.reload(); };

async function loop() {
  await refresh();
  setTimeout(loop, 500);
}
loop();
