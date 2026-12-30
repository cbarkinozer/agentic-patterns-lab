// Held-out set 2: eat small fish, avoid the big one. WASD. Striped water.
const c = document.getElementById("c"), g = c.getContext("2d");
const h = (globalThis.__h = { state: "menu", score: 0 });
const held = {};
let me, food, big, last;
const rnd = (a, b) => a + Math.random() * (b - a);
const fresh = () => ({ x: rnd(60, 740), y: rnd(60, 540) });
addEventListener("keydown", (e) => {
  held[e.code] = true;
  if (h.state === "menu" && e.code === "Space") {
    h.state = "playing"; h.score = 0; me = { x: 400, y: 300 };
    food = [fresh(), fresh(), fresh()]; big = { x: 60, y: 60, vx: 90, vy: 70 };
  }
  e.preventDefault();
});
addEventListener("keyup", (e) => (held[e.code] = false));
function fish(x, y, r, colour) {
  g.fillStyle = colour; g.beginPath(); g.ellipse(x, y, r, r * 0.6, 0, 0, 7); g.fill();
  g.beginPath(); g.moveTo(x - r, y); g.lineTo(x - r * 1.6, y - r * 0.6); g.lineTo(x - r * 1.6, y + r * 0.6); g.fill();
}
function frame(t) {
  const dt = Math.min(0.1, (t - (last ?? t)) / 1000); last = t;
  for (let y = 0; y < 600; y += 40) { g.fillStyle = y % 80 ? "#075985" : "#0369a1"; g.fillRect(0, y, 800, 40); }
  g.textAlign = "center";
  if (h.state === "menu") {
    g.fillStyle = "#fff"; g.font = "48px serif"; g.fillText("FISH FEAST", 400, 230);
    g.font = "24px serif"; g.fillText("press space to swim", 400, 330);
  } else {
    me.x = Math.max(20, Math.min(780, me.x + ((held.KeyD ? 1 : 0) - (held.KeyA ? 1 : 0)) * 240 * dt));
    me.y = Math.max(20, Math.min(580, me.y + ((held.KeyS ? 1 : 0) - (held.KeyW ? 1 : 0)) * 240 * dt));
    big.x += big.vx * dt; big.y += big.vy * dt;
    if (big.x < 40 || big.x > 760) big.vx *= -1;
    if (big.y < 40 || big.y > 560) big.vy *= -1;
    for (const [i, f] of food.entries()) {
      if (Math.hypot(me.x - f.x, me.y - f.y) < 30) { h.score += 1; food[i] = fresh(); }
      else fish(f.x, f.y, 14, "#4ade80");
    }
    if (Math.hypot(me.x - big.x, me.y - big.y) < 55) h.state = "menu";
    fish(big.x, big.y, 45, "#a855f7");
    fish(me.x, me.y, 22, "#fbbf24");
    g.fillStyle = "#fff"; g.font = "22px serif"; g.fillText("eaten " + h.score, 70, 30);
  }
  requestAnimationFrame(frame);
}
requestAnimationFrame(frame);
