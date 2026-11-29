"""Draw the site mark: a rim-orange basketball on a deep steel tile, tilted
like the football on cfbroot's, the same as static/icon.svg.

Run ``python tools/icons.py`` to rewrite every icon the pages ask for. Each
PNG is drawn at eight times its size and shrunk, so edges stay clean. A
maskable icon is cropped to a circle by the phone, so the ball shrinks to
stay inside the middle and the tile runs to the edges.
"""
import math
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

OUT = Path(__file__).resolve().parents[1] / "src" / "cbbroot" / "web" / "static"
TILE = (0x23, 0x3a, 0x4e)
RIM = (0xdd, 0x65, 0x19)
TILT = math.radians(-24)
# The seams on a ball of radius 23.5 in a 64 tile, as in icon.svg.
R = 23.5
SEAMS = [[(-25, 0), (25, 0)], [(0, -25), (0, 25)]]
for side in (-1, 1):
    a, q, b = (side * 15.2, -18.4), (side * 4.5, 0.0), (side * 15.2, 18.4)
    SEAMS.append([((1 - t) ** 2 * a[0] + 2 * (1 - t) * t * q[0] + t * t * b[0],
                   (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * q[1] + t * t * b[1])
                  for t in (i / 40 for i in range(41))])


def mark(size: int, maskable: bool = False) -> Image.Image:
    k = 8
    s = size * k
    u = s / 64                                # one unit of the SVG's 64
    scale = 0.78 if maskable else 1.0
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if maskable:
        d.rectangle([0, 0, s, s], fill=TILE)
    else:
        d.rounded_rectangle([0, 0, s - 1, s - 1], radius=14 * u, fill=TILE)
    c = s / 2
    r = R * u * scale
    ball = Image.new("L", (s, s), 0)
    ImageDraw.Draw(ball).ellipse([c - r, c - r, c + r, c + r], fill=255)
    seams = Image.new("L", (s, s), 0)
    sd = ImageDraw.Draw(seams)
    w = round(3.2 * u * scale)
    cos, sin = math.cos(TILT), math.sin(TILT)
    for line in SEAMS:
        pts = [(c + u * scale * (x * cos - y * sin), c + u * scale * (x * sin + y * cos)) for x, y in line]
        sd.line(pts, fill=255, width=w, joint="curve")
        for p in (pts[0], pts[-1]):
            sd.ellipse([p[0] - w / 2, p[1] - w / 2, p[0] + w / 2, p[1] + w / 2], fill=255)
    img.paste(RIM, mask=ImageChops.subtract(ball, seams))
    return img.resize((size, size), Image.Resampling.LANCZOS)


def main() -> None:
    for n in (32, 48, 96, 180, 192, 512):
        mark(n).save(OUT / f"icon-{n}.png")
    mark(180).save(OUT / "apple-touch-icon.png")
    mark(512, maskable=True).save(OUT / "icon-maskable-512.png")
    mark(48).save(OUT / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    print("icons written to", OUT)


if __name__ == "__main__":
    main()
