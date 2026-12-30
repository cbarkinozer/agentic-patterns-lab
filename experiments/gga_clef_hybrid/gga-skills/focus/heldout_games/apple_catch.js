// Held-out set 2: catch apples, not bombs. Left and right arrows.
const c = document.getElementById("c"), g = c.getContext("2d");
const h = (globalThis.__h = { state: "menu", score: 0 });
const held = {};
let x = 400, drops = [], spawn = 0, lives = 3, last;
addEventListener("keydown", (e) => {
  held[e.code] = true;
  if (h.state === "menu" && e.code === "Enter") { h.state = "playing"; h.score = 0; x = 400; drops = []; spawn = 0; lives = 3; }
  e.preventDefault();
});
addEventListener("keyup", (e) => (held[e.code] = false));
function frame(t) {
  const dt = Math.min(0.1, (t - (last ?? t)) / 1000); last = t;
  g.fillStyle = "#f5f5f4"; g.fillRect(0, 0, 800, 600);
  g.textAlign = "center";
  if (h.state === "menu") {
    g.fillStyle = "#292524"; g.font = "48px sans-serif"; g.fillText("APPLE CATCH", 400, 230);
    g.font = "24px sans-serif"; g.fillText("press enter to play", 400, 330);
  } else {
    x = Math.max(50, Math.min(750, x + ((held.ArrowRight ? 1 : 0) - (held.ArrowLeft ? 1 : 0)) * 340 * dt));
    spawn -= dt;
    if (spawn <= 0) { spawn = 1.3; drops.push({ x: 60 + Math.random() * 680, y: -20, bomb: Math.random() < 0.3 }); }
    for (const d of drops) {
      d.y += 190 * dt;
      if (!d.done && d.y > 535 && d.y < 570 && Math.abs(d.x - x) < 62) {
        d.done = true;
        if (d.bomb) lives -= 1; else h.score += 1;
      }
      if (!d.done) {
        g.fillStyle = d.bomb ? "#171717" : "#dc2626";
        g.beginPath(); g.arc(d.x, d.y, 18, 0, 7); g.fill();
        g.fillStyle = d.bomb ? "#f59e0b" : "#15803d"; g.fillRect(d.x - 3, d.y - 28, 6, 12);
      }
    }
    drops = drops.filter((d) => !d.done && d.y < 640);
    if (lives <= 0) h.state = "menu";
    g.fillStyle = "#854d0e"; g.fillRect(x - 50, 550, 100, 26);
    g.fillStyle = "#292524"; g.font = "22px sans-serif"; g.fillText("apples " + h.score + "  lives " + lives, 100, 30);
  }
  requestAnimationFrame(frame);
}
requestAnimationFrame(frame);
