"""Move a coarse guess onto the nearest distinct object.

The zoom locator answers in cells wider than most targets. Anything that stands
out from the background near the guess is a better place to aim.
"""

import numpy as np
from PIL import Image

WIDE = 160  # analysis width; enough to separate objects, cheap to flood fill
CONTRAST = 60  # summed RGB difference from the background colour
LARGEST = 0.05  # a blob covering more of the screen than this is scenery

Point = tuple[float, float]


def snap(picture: Image.Image, guess: Point, reach: float = 0.15) -> Point:
    """The centre of the nearest blob within reach of the guess, else the guess."""
    small = picture.convert("RGB").resize((WIDE, max(1, picture.height * WIDE // picture.width)))
    pixels = np.asarray(small, dtype=np.int16)
    colours, counts = np.unique((pixels // 16).reshape(-1, 3), axis=0, return_counts=True)
    background = colours[int(np.argmax(counts))] * 16 + 8
    height, width = pixels.shape[:2]
    rows, cols = np.nonzero(np.abs(pixels - background).sum(axis=2) > CONTRAST)
    todo = set(zip(rows.tolist(), cols.tolist(), strict=True))
    best, nearest = guess, reach * reach
    while todo:
        stack = [todo.pop()]
        members = list(stack)
        while stack:
            row, col = stack.pop()
            for near in ((row + 1, col), (row - 1, col), (row, col + 1), (row, col - 1)):
                if near in todo:
                    todo.remove(near)
                    stack.append(near)
                    members.append(near)
        if not 4 <= len(members) <= LARGEST * width * height:
            continue
        x = (sum(c for _, c in members) / len(members) + 0.5) / width
        y = (sum(r for r, _ in members) / len(members) + 0.5) / height
        distance = (x - guess[0]) ** 2 + (y - guess[1]) ** 2
        if distance < nearest:
            best, nearest = (x, y), distance
    return best
