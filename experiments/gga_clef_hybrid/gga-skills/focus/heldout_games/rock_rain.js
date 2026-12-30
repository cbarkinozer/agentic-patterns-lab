// Held-out game: survive falling rocks. Left and right arrows. Score is seconds alive.
const c = document.getElementById("c"), g = c.getContext("2d");
const h = (globalThis.__h = { state: "menu", score: 0 });
const held = {};
let x = 400, rocks = [], alive = 0, spawn = 0, last;
addEventListener("keydown", (e) => {
  held[e.code] = true;
  if (h.state === "menu" && e.code === "Enter") {
    h.state = "playing"; h.score = 0; x = 400; rocks = []; alive = 0; spawn = 0;
  }
  e.preventDefault();
});
addEventListener("keyup", (e) => (held[e.code] = false));
function frame(t) {
  const dt = Math.min(0.1, (t - (last ?? t)) / 1000); last = t;
  g.fillStyle = "#1c1917"; g.fillRect(0, 0, 800, 600);
  g.textAlign = "center";
  if (h.state === "menu") {
    g.fillStyle = "#fde68a"; g.font = "48px sans-serif"; g.fillText("ROCK RAIN", 400, 220);
    g.font = "24px sans-serif"; g.fillText("press enter to begin", 400, 320);
    g.fillText("last score " + h.score, 400, 370);
  } else {
    alive += dt; h.score = Math.floor(alive);
    x = Math.max(20, Math.min(780, x + ((held.ArrowRight ? 1 : 0) - (held.ArrowLeft ? 1 : 0)) * 320 * dt));
    spawn -= dt;
    if (spawn <= 0) {
      spawn = 0.45;
      // every third rock is aimed at the player, so standing still loses
      const aimed = Math.random() < 0.34;
      rocks.push({ x: aimed ? x : 30 + Math.random() * 740, y: -30, r: 24, v: 220 + Math.random() * 90 });
    }
    g.fillStyle = "#a8a29e";
    for (const r of rocks) {
      r.y += r.v * dt;
      g.beginPath(); g.arc(r.x, r.y, r.r, 0, 7); g.fill();
      if (Math.hypot(r.x - x, r.y - 560) < r.r + 16) h.state = "menu";
    }
    rocks = rocks.filter((r) => r.y < 640);
    g.fillStyle = "#38bdf8"; g.fillRect(x - 18, 542, 36, 36);
    g.fillStyle = "#fde68a"; g.font = "22px sans-serif"; g.fillText("time " + h.score, 60, 30);
  }
  requestAnimationFrame(frame);
}
requestAnimationFrame(frame);
