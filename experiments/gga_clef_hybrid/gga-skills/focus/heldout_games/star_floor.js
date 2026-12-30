// Held-out set 2: turn-based tiles, step on stars, keep off lava. WASD.
const c = document.getElementById("c"), g = c.getContext("2d");
const h = (globalThis.__h = { state: "menu", score: 0 });
const N = 8, S = 68, OX = 128, OY = 44;
const STEPS = { KeyW: [0, -1], KeyS: [0, 1], KeyA: [-1, 0], KeyD: [1, 0] };
let me, star, lava;
const cell = () => ({ x: Math.floor(Math.random() * N), y: Math.floor(Math.random() * N) });
const same = (a, b) => a.x === b.x && a.y === b.y;
function free() { let p; do p = cell(); while (same(p, me) || lava.some((l) => same(l, p))); return p; }
function draw() {
  g.fillStyle = "#1e1b4b"; g.fillRect(0, 0, 800, 600);
  g.textAlign = "center";
  if (h.state === "menu") {
    g.fillStyle = "#e0e7ff"; g.font = "48px sans-serif"; g.fillText("STAR FLOOR", 400, 250);
    g.font = "24px sans-serif"; g.fillText("press any key", 400, 340);
    return;
  }
  for (let x = 0; x < N; x++) for (let y = 0; y < N; y++) {
    g.fillStyle = (x + y) % 2 ? "#3730a3" : "#4338ca"; g.fillRect(OX + x * S, OY + y * S, S, S);
  }
  g.fillStyle = "#ef4444";
  for (const l of lava) g.fillRect(OX + l.x * S + 8, OY + l.y * S + 8, S - 16, S - 16);
  const sx = OX + star.x * S + S / 2, sy = OY + star.y * S + S / 2;
  g.fillStyle = "#fde047"; g.beginPath();
  for (let i = 0; i < 10; i++) {
    const r = i % 2 ? 11 : 26, a = (i * Math.PI) / 5 - Math.PI / 2;
    g.lineTo(sx + r * Math.cos(a), sy + r * Math.sin(a));
  }
  g.fill();
  g.fillStyle = "#f8fafc"; g.beginPath(); g.arc(OX + me.x * S + S / 2, OY + me.y * S + S / 2, 21, 0, 7); g.fill();
  g.fillStyle = "#e0e7ff"; g.font = "22px sans-serif"; g.fillText("stars " + h.score, 62, 30);
}
addEventListener("keydown", (e) => {
  e.preventDefault();
  if (h.state === "menu") {
    h.state = "playing"; h.score = 0; me = { x: 0, y: 0 }; lava = [];
    for (let i = 0; i < 6; i++) lava.push(free());
    star = free(); draw(); return;
  }
  const step = STEPS[e.code];
  if (!step) return;
  const x = me.x + step[0], y = me.y + step[1];
  if (x < 0 || x >= N || y < 0 || y >= N) return;
  me = { x, y };
  if (lava.some((l) => same(l, me))) h.state = "menu";
  else if (same(me, star)) { h.score += 1; star = free(); }
  draw();
});
function frame() { draw(); requestAnimationFrame(frame); }
requestAnimationFrame(frame);
