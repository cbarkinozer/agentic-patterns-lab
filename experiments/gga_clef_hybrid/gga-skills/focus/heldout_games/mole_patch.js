// Held-out set 2: click the mole before it hides. Mouse only.
const c = document.getElementById("c"), g = c.getContext("2d");
const h = (globalThis.__h = { state: "menu", score: 0 });
const HOLES = [];
for (let row = 0; row < 3; row++) for (let col = 0; col < 4; col++) HOLES.push({ x: 140 + col * 175, y: 170 + row * 160 });
let up = 0, timer = 0, missed = 0, last;
c.addEventListener("mousedown", (e) => {
  const box = c.getBoundingClientRect();
  const x = e.clientX - box.left, y = e.clientY - box.top;
  if (h.state === "menu") {
    if (Math.abs(x - 400) < 110 && Math.abs(y - 380) < 35) { h.state = "playing"; h.score = 0; missed = 0; timer = 0; }
    return;
  }
  if (up >= 0 && Math.hypot(x - HOLES[up].x, y - HOLES[up].y) < 42) { h.score += 1; up = -1; timer = 0.3; }
});
function frame(t) {
  const dt = Math.min(0.1, (t - (last ?? t)) / 1000); last = t;
  g.fillStyle = "#65a30d"; g.fillRect(0, 0, 800, 600);
  g.textAlign = "center";
  if (h.state === "menu") {
    g.fillStyle = "#1c1917"; g.font = "48px sans-serif"; g.fillText("MOLE PATCH", 400, 240);
    g.fillStyle = "#fef9c3"; g.fillRect(290, 345, 220, 70);
    g.fillStyle = "#1c1917"; g.font = "28px sans-serif"; g.fillText("PLAY", 400, 390);
  } else {
    timer -= dt;
    if (timer <= 0) {
      if (up >= 0) missed += 1;
      up = Math.floor(Math.random() * HOLES.length); timer = 1.6;
    }
    for (const [i, p] of HOLES.entries()) {
      g.fillStyle = "#3f2d20"; g.beginPath(); g.ellipse(p.x, p.y + 18, 55, 24, 0, 0, 7); g.fill();
      if (i === up) {
        g.fillStyle = "#b45309"; g.beginPath(); g.arc(p.x, p.y, 36, 0, 7); g.fill();
        g.fillStyle = "#111"; g.fillRect(p.x - 16, p.y - 12, 8, 8); g.fillRect(p.x + 8, p.y - 12, 8, 8);
        g.fillStyle = "#fda4af"; g.beginPath(); g.arc(p.x, p.y + 6, 9, 0, 7); g.fill();
      }
    }
    if (missed >= 6) h.state = "menu";
    g.fillStyle = "#1c1917"; g.font = "22px sans-serif"; g.fillText("whacked " + h.score + "  missed " + missed + "/6", 130, 34);
  }
  requestAnimationFrame(frame);
}
requestAnimationFrame(frame);
