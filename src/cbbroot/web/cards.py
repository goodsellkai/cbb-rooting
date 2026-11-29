"""The pictures a shared link shows: one for the site and one per team.

1200 by 630, the size every network crops to. The site's own palette, the
team's logo, its chance of making the field in the condensed face, and its
bracket path as the line it climbs. Logos come from ESPN's image server and
are kept on disk, so a build after the first fetches none.
"""

from __future__ import annotations

import hashlib
import io
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from ..config import CACHE_DIR

MARK = Path(__file__).parent / "static" / "icon-96.png"

HERE = Path(__file__).resolve().parent
FONT = HERE / "static" / "fonts" / "archivo-latin.woff2"
W, H = 1200, 630
MIST, PAPER, STEEL, STEEL3, INK, MUTED, RIM = (
    (233, 238, 242), (244, 247, 249), (78, 106, 130), (203, 214, 223), (27, 39, 50),
    (92, 109, 124), (221, 101, 25))
STEPS = [("make_field", "Field"), ("reach_r32", "R32"), ("reach_s16", "Sweet 16"),
         ("reach_e8", "Elite Eight"), ("reach_f4", "Final Four"), ("win_title", "Title")]


def font(size: int, width: float = 100, weight: float = 600):
    f = ImageFont.truetype(str(FONT), size)
    try:
        f.set_variation_by_axes([weight, width])
    except (OSError, AttributeError):
        pass
    return f


def _logo(url: str) -> Image.Image | None:
    if not url:
        return None
    path = CACHE_DIR / "logos" / (hashlib.sha1(url.encode()).hexdigest()[:16] + ".png")
    try:
        if not path.exists():
            req = urllib.request.Request(url, headers={"User-Agent": "cbbroot/0.1"})
            with urllib.request.urlopen(req, timeout=20) as r:
                data = r.read()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        return Image.open(io.BytesIO(path.read_bytes())).convert("RGBA")
    except Exception:  # noqa: BLE001 - a card without a logo beats no card
        return None


def _pct(p: float) -> str:
    if p < 0.00005:
        return "<0.01%"
    if p > 0.99995 and p < 1:
        return ">99.99%"
    return f"{100 * p:.2f}%"


def _base() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", (W, H), MIST)
    d = ImageDraw.Draw(img)
    d.rectangle([0, H - 78, W, H], fill=PAPER)
    d.line([0, H - 78, W, H - 78], fill=STEEL3, width=2)
    mark = Image.open(MARK).convert("RGBA").resize((44, 44), Image.Resampling.LANCZOS)
    img.paste(mark, (56, H - 62), mark)
    d.text((110, H - 40), "CBB Rooting Guide", font=font(30, 72, 800), fill=INK, anchor="lm")
    return img, d


def _path(d, h: dict, x0: int, y0: int, width: int) -> None:
    """The bracket path: a line per step, each a rise above the last."""
    step = width / len(STEPS)
    for i, (m, label) in enumerate(STEPS):
        x = x0 + i * step
        y = y0 - i * 22
        d.line([x, y, x + step, y], fill=STEEL, width=6)
        if i < len(STEPS) - 1:
            d.line([x + step, y, x + step, y - 22], fill=STEEL, width=6)
        d.text((x + 4, y - 60), label, font=font(22, 90, 600), fill=MUTED, anchor="ls")
        d.text((x + 4, y - 12), _pct(h[m]["p"]), font=font(38, 70, 800), fill=INK, anchor="ls")


def team_card(team, payload, year: int, out: Path) -> str:
    img, d = _base()
    h = payload["headline"]
    logo = _logo(team.logo)
    if logo:
        logo.thumbnail((150, 150))
        img.paste(logo, (60, 54), logo)
    name_font = font(86, 68, 840)
    d.text((236, 92), team.school, font=name_font, fill=INK, anchor="lt")
    d.text((240, 196), f"{team.conference}, {year} NCAA tournament odds",
           font=font(28, 90, 500), fill=MUTED, anchor="lt")
    _path(d, h, 60, 470, 1080)
    d.rectangle([60, 470, 60 + 1080 / len(STEPS), 476], fill=RIM)
    d.text((W - 60, H - 40), "Who to root for, every game", font=font(26, 88, 600),
           fill=MUTED, anchor="rm")
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, "PNG", optimize=True)
    return str(out)


def site_card(top: list[tuple[str, float]], year: int, out: Path) -> str:
    img, d = _base()
    d.text((60, 60), "Who to root for,", font=font(84, 68, 840), fill=INK, anchor="lt")
    d.text((60, 150), "all the way to March.", font=font(84, 68, 840), fill=INK, anchor="lt")
    d.text((62, 262), f"Every team's {year} NCAA tournament odds", font=font(30, 90, 500),
           fill=MUTED, anchor="lt")
    y = 330
    top_p = max(p for _, p in top) or 1
    for name, p in top[:5]:
        d.text((60, y), name, font=font(30, 86, 650), fill=INK, anchor="lm")
        d.rectangle([330, y - 8, 330 + int(620 * p / top_p), y + 8], fill=STEEL)
        d.text((W - 60, y), _pct(p), font=font(30, 76, 760), fill=INK, anchor="rm")
        y += 44
    d.text((W - 60, H - 40), "National title odds", font=font(26, 88, 600), fill=MUTED, anchor="rm")
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, "PNG", optimize=True)
    return str(out)
