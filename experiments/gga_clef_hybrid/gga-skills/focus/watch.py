"""Watch one game being played: a local page shows the screen and each decision.

  python watch.py --harness DIR --game apple_catch --programs picks.json

Then open http://127.0.0.1:8911. The game runs headless in real time; the page
only mirrors it. With no --programs (or --explorer) the no-model explorer plays.
"""

import argparse
import base64
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import time
from typing import Any

from code_player import CodePlayer
from explorer import Action, Frame, Profile
from fixer import FixingPlayer
import llm_writer
import public_games
import sandbox
import template_study

STATE: dict[str, Any] = {}

PAGE = """<!doctype html><meta charset="utf-8"><title>Ajanı izle</title>
<style>
body{font:14px system-ui;background:#111;color:#eee;margin:16px;display:flex;gap:16px}
canvas{max-width:70vw;max-height:92vh;background:#000} aside{width:340px}
h1{font-size:16px} #who{font-size:20px;font-weight:600} pre{white-space:pre-wrap;color:#9ad}
li{color:#bbb;font-family:ui-monospace;font-size:12px;list-style:none}
ul{padding:0}
</style>
<canvas id="c"></canvas>
<aside><h1 id="game"></h1><div id="who"></div><div id="act"></div>
<p id="counts"></p><h1>Modelin seçimi</h1><pre id="pick"></pre>
<p>Kutular: kodun gördüğü nesneler. Sarı kalın kutu: “bu benim”. Kırmızı halka: tıklanan yer.</p>
<h1>Son hamleler</h1><ul id="log"></ul></aside>
<script>
const $=id=>document.getElementById(id), c=$('c'), g=c.getContext('2d'), img=new Image();
let s=null;
img.onload=()=>{c.width=s.size[0];c.height=s.size[1];g.drawImage(img,0,0,c.width,c.height);
 for(const t of s.things){g.lineWidth=t.me?5:1.5;g.strokeStyle=t.me?'#ff0':'#0f8';
  g.strokeRect((t.x-t.w/2)*c.width,(t.y-t.h/2)*c.height,t.w*c.width,t.h*c.height)}
 for(const p of s.clicks){g.lineWidth=5;g.strokeStyle='#f33';g.beginPath();g.arc(p[0],p[1],22,0,7);g.stroke()}};
async function tick(){try{const n=await(await fetch('/state')).json();
 if(n.step && (!s || n.step!==s.step)){s=n;img.src='data:image/jpeg;base64,'+s.image;
  $('game').textContent=s.game+' · '+s.seconds+' sn'+(s.done?' · bitti':'');
  $('who').textContent=s.who;$('act').textContent=s.action;$('pick').textContent=s.pick;
  $('counts').textContent='Karar: '+s.step+' · beceriden: '+s.used;
  $('log').replaceChildren(...s.log.map(x=>{const l=document.createElement('li');l.textContent=x;return l}))}
 else if(n.done&&s){$('game').textContent=s.game+' · bitti · puan '+n.score}}catch(e){}
 setTimeout(tick,150)}
tick();
</script>"""


def describe(action: Action) -> tuple[str, list[tuple[int, int]]]:
    """The input in words, and where it clicks."""
    tool, params = action
    if tool == "press_key":
        return f"tuş {params['key']}", []
    if tool == "click":
        return f"tıkla ({params['x']}, {params['y']})", [(params["x"], params["y"])]
    steps = params.get("steps", [])
    keys = sorted({key for step in steps for key in step.get("keys", [])})
    spots = [(step["x"], step["y"]) for step in steps if "x" in step and step.get("buttons")]
    parts = [f"tuş {'+'.join(keys)}"] if keys else []
    parts += [f"tıkla ×{len(spots)}"] if spots else []
    return ", ".join(parts) or "bekle", spots


@dataclass
class Watched(CodePlayer):
    """A CodePlayer that publishes what it saw and did after every decision."""

    game: str = ""
    pick: str = ""
    log: list[str] = field(default_factory=list[str])
    _played: bool = False
    _start: float = 0.0
    _step: int = 0

    def _play(
        self,
        image: bytes,
        info: dict[str, Any],
        brief: Profile,
        before: Frame,
        frame: Frame,
        changed: float,
    ) -> Action:
        self._played = True
        return super()._play(image, info, brief, before, frame, changed)

    def step(self, image: bytes, info: dict[str, Any]) -> Action:
        self._played, used = False, self.used
        action = super().step(image, info)
        self._start = self._start or time.monotonic()
        self._step += 1
        if self.used > used:
            who = "Beceri oynuyor"
        else:
            who = "Kâşif oynuyor" if self._played else "Kâşif menü deniyor"
        words, clicks = describe(action)
        seconds = round(time.monotonic() - self._start)
        self.log = [f"{seconds:>4} sn  {who}: {words}", *self.log][:18]
        screen = self.screen if self._played else None
        things = [
            {"x": t.x, "y": t.y, "w": t.w, "h": t.h, "me": t is screen.me}
            for t in (screen.things if screen else [])
        ]
        STATE.update(
            game=self.game, seconds=seconds, step=self._step, used=self.used, who=who,
            action=words, clicks=clicks, things=things, pick=self._story(), log=self.log,
            size=[int(info["width"]), int(info["height"])],
            image=base64.b64encode(image).decode(), done=False,
        )
        return action

    def _story(self) -> str:
        return self.pick


@dataclass
class WatchedFixing(Watched, FixingPlayer):
    """The same, while the served model repairs the skill."""

    def _story(self) -> str:
        fixes = len(self.versions) - 1
        why = self.complaints[-1] if self.complaints else "henüz hata yok"
        code = self.versions[-1].code if self.versions else ""
        problem = self.versions[-1].problem if self.versions else ""
        lines = [f"{name}: {value}" for name, value in self.notes.items()]
        lines += [code, f"Model sürümü: {fixes} · olduğu gibi bıraktı: {self.kept}"]
        lines += [f"Sonraki bakış: {max(0, self.patience - self._since) // 5} sn", f"Son şikâyet: {why}"]
        lines += [f"Yüklenemedi: {problem}"] if problem else []
        lines += ["Model şu an yazıyor…"] if self._thread is not None else []
        return "\n".join(lines)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        state = self.path == "/state"
        body = (json.dumps(STATE) if state else PAGE).encode()
        self.send_response(200)
        kind = "application/json" if state else "text/html; charset=utf-8"
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        pass


def main() -> None:
    games = [game for suite in template_study.SUITES.values() for game in suite]
    parser = argparse.ArgumentParser()
    parser.add_argument("--harness", type=Path, required=True)
    parser.add_argument("--game", choices=games, required=True)
    parser.add_argument("--programs", type=Path, help="saved model picks")
    parser.add_argument("--fix", action="store_true", help="the served model repairs the skill")
    parser.add_argument("--learn", action="store_true", help="read the game, write, repair")
    parser.add_argument("--explorer", action="store_true", help="play with no skill")
    parser.add_argument("--minutes", type=float, default=2)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--port", type=int, default=8911)
    args = parser.parse_args()
    output = Path(tempfile.mkdtemp(prefix="watch-"))
    template_study.prepare(args.harness, output, held=args.game not in template_study.SUITES["public"])
    program, pick = None, "Model yok: yalnızca kâşif."
    if args.programs and not args.explorer:
        reply = json.loads(args.programs.read_text())[f"{args.game}|quick"]
        program = sandbox.after(sandbox.load(reply["reply"]), int(reply["seconds"] * 5))
        pick = f"{reply['reply']}\n(kayıtlı cevap, {reply['seconds']} sn gecikmeyle başlar)"
    learner = None
    if args.learn:
        learner = WatchedFixing(
            args.seed, game=args.game, writer=llm_writer.write, reader=llm_writer.read_game,
        )
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"http://127.0.0.1:{args.port}", flush=True)
    player: Watched = Watched(args.seed, program=program, game=args.game, pick=pick)
    if args.fix and program is not None:
        player = WatchedFixing(
            args.seed, program=program, game=args.game, writer=llm_writer.write,
            code=sandbox.code_block(reply["reply"]), grace=int(reply["seconds"] * 5),
        )
    player = learner or player
    result = public_games.episode(
        args.game, "template", args.seed, args.minutes, output, generic=player
    )
    STATE.update(done=True, score=round(result["normalized_score"], 3))
    print("RESULT", json.dumps(result), flush=True)
    print("Sayfa açık kalıyor; kapatmak için Ctrl+C.", flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    main()
