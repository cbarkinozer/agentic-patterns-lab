// Held-out game: click balloons before they float away. Mouse only.
const c = document.getElementById("c"), g = c.getContext("2d");
const h = (globalThis.__h = { state: "menu", score: 0 });
let balloons = [], lost = 0, spawn = 0, last;
const COLOURS = ["#e11d48", "#2563eb", "#16a34a", "#9333ea"];
c.addEventListener("mousedown", (e) => {
  const box = c.getBoundingClientRect();
  const x = e.clientX - box.left, y = e.clientY - box.top;
  if (h.state === "menu") {
    if (Math.abs(x - 400) < 90 && Math.abs(y - 340) < 30) {
      h.state = "playing"; h.score = 0; lost = 0; balloons = []; spawn = 0;
    }
    return;
  }
  const i = balloons.findIndex((b) => Math.hypot(x - b.x, y - b.y) < b.r);
  if (i >= 0) { balloons.splice(i, 1); h.score += 1; }
});
function frame(t) {
  const dt = Math.min(0.1, (t - (last ?? t)) / 1000); last = t;
  g.fillStyle = "#e0f2fe"; g.fillRect(0, 0, 800, 600);
  g.textAlign = "center";
  if (h.state === "menu") {
    g.fillStyle = "#0f172a"; g.font = "48px sans-serif"; g.fillText("BALLOON POP", 400, 220);
    g.strokeStyle = "#0f172a"; g.lineWidth = 2; g.strokeRect(310, 310, 180, 60);
    g.font = "26px sans-serif"; g.fillText("START", 400, 349);
    g.fillText("last score " + h.score, 400, 430);
  } else {
    spawn -= dt;
    if (spawn <= 0) {
      spawn = 0.9;
      balloons.push({ x: 60 + Math.random() * 680, y: 640, r: 34, v: 70 + Math.random() * 60,
                      colour: COLOURS[Math.floor(Math.random() * 4)] });
    }
    for (const b of balloons) {
      b.y -= b.v * dt;
      g.fillStyle = b.colour; g.beginPath(); g.ellipse(b.x, b.y, b.r * 0.85, b.r, 0, 0, 7); g.fill();
      g.strokeStyle = "#475569"; g.beginPath(); g.moveTo(b.x, b.y + b.r); g.lineTo(b.x, b.y + b.r + 30); g.stroke();
    }
    const before = balloons.length;
    balloons = balloons.filter((b) => b.y > -40);
    lost += before - balloons.length;
    if (lost >= 5) h.state = "menu";
    g.fillStyle = "#0f172a"; g.font = "22px sans-serif";
    g.fillText("popped " + h.score + "   missed " + lost + "/5", 110, 30);
  }
  requestAnimationFrame(frame);
}
requestAnimationFrame(frame);
