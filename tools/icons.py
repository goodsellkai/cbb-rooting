"""Draw the site mark: a rim-orange ball on a steel tile, the same as
static/icon.svg.

Run ``python tools/icons.py`` to rewrite every icon the pages ask for. Each
PNG is drawn at eight times its size and shrunk, so edges stay clean. A
maskable icon is cropped to a circle by the phone, so the ball shrinks to
stay inside the middle and the tile runs to the edges.
"""
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / "src" / "cbbroot" / "web" / "static"
STEEL = (0x4e, 0x6a, 0x82)
RIM = (0xdd, 0x65, 0x19)


def mark(size: int, maskable: bool = False) -> Image.Image:
    k = 8
    s = size * k
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if maskable:
        d.rectangle([0, 0, s, s], fill=STEEL)
    else:
        d.rounded_rectangle([0, 0, s - 1, s - 1], radius=s * 7 / 32, fill=STEEL)
    scale = 0.8 if maskable else 1.0
    c = s / 2
    r = s * 9.5 / 32 * scale
    w = max(k, round(s * 2.6 / 32 * scale))
    d.ellipse([c - r, c - r, c + r, c + r], outline=RIM, width=w)
    lw = max(k, round(s * 2.0 / 32 * scale))
    d.line([c - r, c, c + r, c], fill=RIM, width=lw)
    d.line([c, c - r, c, c + r], fill=RIM, width=lw)
    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    for n in (32, 48, 96, 180, 192, 512):
        mark(n).save(OUT / f"icon-{n}.png")
    mark(180).save(OUT / "apple-touch-icon.png")
    mark(512, maskable=True).save(OUT / "icon-maskable-512.png")
    mark(48).save(OUT / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    print("icons written to", OUT)


if __name__ == "__main__":
    main()
