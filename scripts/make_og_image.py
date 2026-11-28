"""Render the 1200×630 social preview image (site/assets/og-image.png) with Pillow.

The card shows only the product identity — no statistics — so it never goes stale or
misrepresents data. Run: pip install pillow && python scripts/make_og_image.py
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
W, H, S = 1200, 630, 2  # render at 2x then downsample for smooth edges

SERIF = ["/System/Library/Fonts/NewYork.ttf", "/System/Library/Fonts/Supplemental/Georgia.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"]
SANS = ["/System/Library/Fonts/HelveticaNeue.ttc", "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
SANS_B = ["/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]


def font(cands, size):
    for c in cands:
        if Path(c).exists():
            return ImageFont.truetype(c, size * S)
    return ImageFont.load_default()


NAVY, INK, MUTED, FAINT, TEAL, LINE = "#0B1626", "#ECE8DF", "#C9D2DE", "#7D8BA0", "#19B39B", "#1B2A40"
img = Image.new("RGB", (W * S, H * S), NAVY)
d = ImageDraw.Draw(img)

# radar rings (right side)
cx, cy = (W + 120) * S, (H // 2) * S
for r, a in [(360, 60), (270, 80), (180, 110), (90, 140)]:
    col = tuple(int(int(NAVY[i:i + 2], 16) + (int(MUTED[i:i + 2], 16) - int(NAVY[i:i + 2], 16)) * a / 255) for i in (1, 3, 5))
    d.ellipse([cx - r * S, cy - r * S, cx + r * S, cy + r * S], outline=col, width=2 * S)
d.pieslice([cx - 360 * S, cy - 360 * S, cx + 360 * S, cy + 360 * S], 200, 232, fill="#0F2B33")
d.line([cx, cy, cx - 300 * S, cy - 196 * S], fill=TEAL, width=4 * S)
d.ellipse([cx - 9 * S, cy - 9 * S, cx + 9 * S, cy + 9 * S], fill=TEAL)
for px, py, c in [(-205, -250, TEAL), (-330, 110, FAINT), (-120, 220, FAINT)]:
    d.ellipse([cx + px * S - 6 * S, cy + py * S - 6 * S, cx + px * S + 6 * S, cy + py * S + 6 * S], fill=c)

x = 80 * S
d.text((x, 86 * S), "NIGERIAN PAYMENT GATEWAY INTELLIGENCE", font=font(SANS_B, 20), fill=TEAL, spacing=4)
d.text((x - 4 * S, 140 * S), "Pricing Radar", font=font(SERIF, 104), fill=INK)
d.text((x, 290 * S), "Intelligence behind every transaction.", font=font(SANS, 34), fill=MUTED)
d.line([x, 520 * S, (W - 80) * S, 520 * S], fill=LINE, width=2 * S)
d.text((x, 545 * S), "Ese HQ — Marketing, Engineered.", font=font(SANS_B, 21), fill=INK)
f = font(SANS, 20)
label = "Independent research project"
tw = d.textlength(label, font=f)
d.text(((W - 80) * S - tw, 547 * S), label, font=f, fill=FAINT)

out = ROOT / "site" / "assets" / "og-image.png"
img.resize((W, H), Image.LANCZOS).save(out, optimize=True)
print(out)
