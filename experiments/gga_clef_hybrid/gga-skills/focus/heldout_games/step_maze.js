// Held-out game: turn-based grid. Walk round the walls to the exit. Arrow keys.
const c = document.getElementById("c"), g = c.getContext("2d");
const h = (globalThis.__h = { state: "menu", score: 0 });
const W = 10, H = 7, S = 70, OX = 50, OY = 70;
const STEPS = { ArrowUp: [0, -1], ArrowDown: [0, 1], ArrowLeft: [-1, 0], ArrowRight: [1, 0] };
let me, exit, walls;
const key = (x, y) => x + "," + y;
function reachable() {
  const seen = new Set([key(me.x, me.y)]), todo = [me];
  while (todo.length) {
    const p = todo.pop();
    for (const [dx, dy] of Object.values(STEPS)) {
      const x = p.x + dx, y = p.y + dy, k = key(x, y);
      if (x >= 0 && x < W && y >= 0 && y < H && !walls.has(k) && !seen.has(k)) { seen.add(k); todo.push({ x, y }); }
    }
  }
  return seen.has(key(exit.x, exit.y));
}
function level() {
  do {
    walls = new Set();
    me = { x: 0, y: Math.floor(Math.random() * H) };
    exit = { x: W - 1, y: Math.floor(Math.random() * H) };
    for (let i = 0; i < 16; i++) walls.add(key(1 + Math.floor(Math.random() * (W - 2)), Math.floor(Math.random() * H)));
  } while (!reachable());
}
function draw() {
  g.fillStyle = "#052e16"; g.fillRect(0, 0, 800, 600);
  g.textAlign = "center";
  if (h.state === "menu") {
    g.fillStyle = "#ecfccb"; g.font = "48px sans-serif"; g.fillText("STEP MAZE", 400, 240);
    g.font = "24px sans-serif"; g.fillText("press any key", 400, 330);
    return;
  }
  for (let x = 0; x < W; x++) for (let y = 0; y < H; y++) {
    g.fillStyle = walls.has(key(x, y)) ? "#78716c" : "#14532d";
    g.fillRect(OX + x * S + 2, OY + y * S + 2, S - 4, S - 4);
  }
  g.fillStyle = "#22d3ee"; g.fillRect(OX + exit.x * S + 12, OY + exit.y * S + 12, S - 24, S - 24);
  g.fillStyle = "#f97316"; g.beginPath(); g.arc(OX + me.x * S + S / 2, OY + me.y * S + S / 2, 22, 0, 7); g.fill();
  g.fillStyle = "#ecfccb"; g.font = "24px sans-serif"; g.fillText("exits " + h.score, 80, 40);
}
addEventListener("keydown", (e) => {
  e.preventDefault();
  if (h.state === "menu") { h.state = "playing"; h.score = 0; level(); draw(); return; }
  const step = STEPS[e.code];
  if (!step) return;
  const x = me.x + step[0], y = me.y + step[1];
  if (x < 0 || x >= W || y < 0 || y >= H || walls.has(key(x, y))) return;
  me = { x, y };
  if (x === exit.x && y === exit.y) { h.score += 1; level(); }
  draw();
});
function frame() { draw(); requestAnimationFrame(frame); }
requestAnimationFrame(frame);
