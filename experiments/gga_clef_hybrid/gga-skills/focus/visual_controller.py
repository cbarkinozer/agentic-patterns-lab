"""New image-only line-following reference; not an inherited competition solver.

This controller is a separate ablation from the neural actor. It uses visible
colored components and a short collision forecast, never game object state.
"""
import numpy as np


def components(mask):
    """Connected color regions; particles smaller than an object are discarded."""
    unseen = set(zip(*np.nonzero(mask)))
    boxes = []
    while unseen:
        y, x = unseen.pop()
        stack = [(y, x)]
        x0 = x1 = x
        y0 = y1 = y
        count = 0
        while stack:
            yy, xx = stack.pop()
            count += 1
            x0, x1 = min(x0, xx), max(x1, xx)
            y0, y1 = min(y0, yy), max(y1, yy)
            for point in ((yy-1, xx), (yy+1, xx), (yy, xx-1), (yy, xx+1)):
                if point in unseen:
                    unseen.remove(point)
                    stack.append(point)
        if count >= 60:
            boxes.append(tuple(int(value) for value in (x0, y0, x1+1, y1+1)))
    return boxes


def route(position, hazards, potions, line_x, velocity, health, step=12.0):
    """Receding-horizon lattice planning, inspired by the supplied notebook's
    Off Line DP solver. This independently measured ablation is not neural.
    """
    reach, horizon = 12, 20
    n = reach*2+1
    offsets = (np.arange(n)-reach)*step
    x = np.clip(position[0]+offsets[None, :], 80, 560)*np.ones((n, 1))
    y = np.clip(position[1]+offsets[:, None], 80, 560)*np.ones((1, n))
    moves = [(0, 0), (-1, 0), (1, 0), (0, -1), (0, 1)]
    weight = 32/max(health, 3)
    costs = []
    for t in range(horizon):
        fall = velocity*(.2+(t+1)*.05)
        cost = (abs(x-line_x) >= 18.5)*(.6*weight+.7) + np.maximum(0, 528-y)*.004
        for a, b, c, d in hazards:
            hit = (x > a-18) & (x < c+18) & (y > b+fall-18) & (y < d+fall+18)
            cost = cost+hit*(3*weight*1.5)
        for a, b, c, d in potions:
            got = (x > a-16) & (x < c+16) & (y > b+fall-16) & (y < d+fall+16)
            cost = cost-got*(min(8, max(0, 32-health))*weight*.12)
        costs.append(cost)
    value = np.zeros((n, n))
    policies = []
    for t in range(horizon-1, -1, -1):
        candidates = []
        for dx, dy in moves:
            candidate = np.full((n, n), 1e8)
            src_y = slice(max(0, -dy), n-max(0, dy))
            dst_y = slice(max(0, dy), n-max(0, -dy))
            src_x = slice(max(0, -dx), n-max(0, dx))
            dst_x = slice(max(0, dx), n-max(0, -dx))
            candidate[src_y, src_x] = (costs[t]+value)[dst_y, dst_x]
            candidates.append(candidate+.03*(abs(dx)+abs(dy)))
        candidates = np.stack(candidates)
        policies.append(candidates.argmin(axis=0))
        value = candidates.min(axis=0)
    iy = ix = reach
    plan = []
    for policy in reversed(policies):
        dx, dy = moves[int(policy[iy, ix])]
        plan.append((dx, dy))
        ix, iy = min(n-1, max(0, ix+dx)), min(n-1, max(0, iy+dy))
    return plan


class LineController:
    def __init__(self, planner="greedy"):
        self.planner = planner
        self.position = (320, 528)
        self.previous = None
        self.velocity = 240.0
        self.pixel_step = 12.0
        self.pending_dx = 0.0
        self.pending_dy = 0.0

    def act(self, image, elapsed):
        a = np.asarray(image.convert("RGB")).astype(np.int16)
        r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
        blue = (b > 160) & (b > r+65) & (g > 70) & (g < 200)
        orange = (r > 220) & (g > 100) & (g < 205) & (b < 70)
        black = (r < 40) & (g < 40) & (b < 40)
        green = (g > r+20) & (g > b+30) & (g > 120)
        # An actual line spans most of the canvas; menu text does not.
        counts = green.sum(axis=0)
        active = int(counts.max()) > 220
        if not active:
            slate = (b > r+20) & (r > 55) & (r < 155) & (g < 145)
            counts = slate.sum(axis=0)
            active = int(counts.max()) > 220
        if not active:
            self.position = (image.width/2, image.height-112)
            self.previous = None
            self.pending_dx = 0.0
            self.pending_dy = 0.0
            return {"steps": [{"keys": ["Space"], "duration_frames": 1},
                              {"keys": [], "duration_frames": 3}]}, {"mode": "menu"}
        line_x = float(np.flatnonzero(counts > 220).mean())
        dark_boxes = [box for box in components(black)
                      if 26 <= box[2]-box[0] <= 42 and 2 <= box[3]-box[1] <= 42]
        player_boxes = dark_boxes or [box for box in components(blue)
                                      if 26 <= box[2]-box[0] <= 42 and 4 <= box[3]-box[1] <= 42]
        if not player_boxes:
            return {"steps": [{"keys": [], "duration_frames": 4}]}, {"mode": "player_lost"}
        box = min(player_boxes, key=lambda z: ((z[0]+z[2])/2-self.position[0])**2
                  + ((z[1]+z[3])/2-self.position[1])**2)
        px = (box[0]+box[2])/2
        py = box[1]+16 if dark_boxes else box[3]-16
        self.position = (px, py)
        # GGA's screenshot precedes the previous reply's input at its grid
        # point. That already scheduled movement runs before our new reply.
        execution_x = min(image.width-80, max(80, px+self.pending_dx))
        execution_y = min(image.height-80, max(80, py+self.pending_dy))
        hazards = [o for o in components(orange) if o[2]-o[0] >= 12 and o[3]-o[1] >= 12]
        potions = [o for o in components(blue) if 10 <= o[2]-o[0] <= 20 and 10 <= o[3]-o[1] <= 20]
        if self.previous:
            old_t, old_objects = self.previous
            dt = elapsed-old_t
            speeds = []
            if 0 < dt <= 1:
                for o in hazards:
                    matches = [p for p in old_objects if abs(o[0]-p[0]) < 4 and 0 < o[1]-p[1] < 400*dt]
                    if matches:
                        p = min(matches, key=lambda z: abs((o[1]-z[1])/dt-self.velocity))
                        speeds.append((o[1]-p[1])/dt)
            if speeds:
                self.velocity = .8*self.velocity+.2*float(np.median(speeds))
        self.previous = (elapsed, hazards)

        if self.planner == "horizon":
            health = max(0, 32*(1-(box[3]-box[1])/(box[2]-box[0]))) if dark_boxes else 32
            plan = route((execution_x, execution_y), hazards, potions, line_x, self.velocity, health,
                         step=self.pixel_step)
            self.pending_dx = sum(dx for dx, _ in plan[:4])*self.pixel_step
            self.pending_dy = sum(dy for _, dy in plan[:4])*self.pixel_step
            keys = {(0, 0): [], (-1, 0): ["ArrowLeft"], (1, 0): ["ArrowRight"],
                    (0, -1): ["ArrowUp"], (0, 1): ["ArrowDown"]}
            steps = []
            for move in plan:
                if steps and steps[-1]["keys"] == keys[move]:
                    steps[-1]["duration_frames"] += 1
                else:
                    steps.append({"keys": keys[move], "duration_frames": 1})
            steps.append({"keys": [], "duration_frames": 0})
            return {"steps": steps}, {"mode": "horizon", "player": [px, py], "health": health,
                                      "execution": [execution_x, execution_y], "velocity": self.velocity,
                                      "hazards": hazards, "potions": potions}

        def risk(x):
            total = 0.0
            for o in hazards:
                # Include arrival latency and the next decision interval.
                if o[1] <= py+20 and o[3]+self.velocity*.45 >= py-20:
                    if o[0]-20 < x < o[2]+20:
                        total += 100
            return total

        candidates = [line_x, px, line_x-48, line_x+48, line_x-72, line_x+72]
        candidates.extend((p[0]+p[2])/2 for p in potions
                          if p[1] <= py+16 and p[3]+self.velocity*.4 >= py-16)

        def cost(x):
            value = risk(x) + abs(x-line_x)*.15 + abs(x-execution_x)*.04
            for p in potions:
                if p[1] <= py+16 and p[3]+self.velocity*.35 >= py-16:
                    if abs(x-(p[0]+p[2])/2) < 20:
                        value -= 12
            return value

        target = min(candidates, key=cost)
        delta = target-execution_x
        frames = min(4, max(0, round(abs(delta)/self.pixel_step)))
        keys = ["ArrowRight" if delta > 0 else "ArrowLeft"] if frames else []
        self.pending_dx = frames*self.pixel_step*(1 if delta > 0 else -1)
        steps = [{"keys": keys, "duration_frames": frames}]
        if frames < 4:
            steps.append({"keys": [], "duration_frames": 4-frames})
        steps.append({"keys": [], "duration_frames": 0})
        return {"steps": steps}, {"mode": "follow", "player": [px, py], "line_x": line_x,
                                  "execution_x": execution_x, "target_x": target, "hazards": hazards, "potions": potions,
                                  "velocity": self.velocity}
