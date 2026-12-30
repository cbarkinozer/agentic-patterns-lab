// Held-out game: collect gems, dodge hunters. Arrow keys.
const c = document.getElementById("c"), g = c.getContext("2d");
const h = (globalThis.__h = { state: "menu", score: 0 });
const held = {};
let me, gem, hunters, last;
const rnd = (a, b) => a + Math.random() * (b - a);
function place() { return { x: rnd(40, 760), y: rnd(40, 560) }; }
function start() {
  me = { x: 400, y: 300 }; gem = place(); h.score = 0; h.state = "playing";
  hunters = [{ x: 40, y: 40 }, { x: 760, y: 560 }];
}
addEventListener("keydown", (e) => {
  held[e.code] = true;
  if (h.state === "menu" && e.code === "Space") start();
  e.preventDefault();
});
addEventListener("keyup", (e) => (held[e.code] = false));
function frame(t) {
  const dt = Math.min(0.1, (t - (last ?? t)) / 1000); last = t;
  g.fillStyle = "#101828"; g.fillRect(0, 0, 800, 600);
  g.textAlign = "center";
  if (h.state === "menu") {
    g.fillStyle = "#fff"; g.font = "48px sans-serif"; g.fillText("GEM RUN", 400, 220);
    g.font = "24px sans-serif"; g.fillText("press space to start", 400, 320);
    g.fillText("last score " + h.score, 400, 370);
  } else {
    me.x = Math.max(15, Math.min(785, me.x + ((held.ArrowRight ? 1 : 0) - (held.ArrowLeft ? 1 : 0)) * 260 * dt));
    me.y = Math.max(15, Math.min(585, me.y + ((held.ArrowDown ? 1 : 0) - (held.ArrowUp ? 1 : 0)) * 260 * dt));
    if (Math.hypot(me.x - gem.x, me.y - gem.y) < 28) { h.score += 1; gem = place(); }
    for (const [i, e] of hunters.entries()) {
      const d = Math.hypot(me.x - e.x, me.y - e.y) || 1, v = 70 + 25 * i;
      e.x += ((me.x - e.x) / d) * v * dt; e.y += ((me.y - e.y) / d) * v * dt;
      if (d < 28) h.state = "menu";
    }
    g.fillStyle = "#facc15";
    g.beginPath(); g.moveTo(gem.x, gem.y - 14); g.lineTo(gem.x + 14, gem.y);
    g.lineTo(gem.x, gem.y + 14); g.lineTo(gem.x - 14, gem.y); g.fill();
    g.fillStyle = "#ef4444";
    for (const e of hunters) { g.beginPath(); g.arc(e.x, e.y, 15, 0, 7); g.fill(); }
    g.fillStyle = "#fff"; g.fillRect(me.x - 14, me.y - 14, 28, 28);
    g.font = "22px sans-serif"; g.fillText("gems " + h.score, 60, 30);
  }
  requestAnimationFrame(frame);
}
requestAnimationFrame(frame);
