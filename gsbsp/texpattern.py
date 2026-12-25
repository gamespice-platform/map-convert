"""Lost pattern: a drawn set far flatter, at the size a player sees, than the original texture it stands for.

The texture gate compares average colours only, so surf_rebel_resistance_final3's crooked bright and dark plates passed as a
nearly flat dark sheet. `contrast` is the luminance deviation over its mean with one sample per CELL metres of wall, so
pixel noise and what a repeat's size does to it both count as they do in the game.
"""

CELL = 0.05          # metres a sample covers: a plate or a joint shows, film grain does not
SHOWS = 0.1          # an original under this is itself nearly plain
LOST = 0.5           # the share of the original's contrast under which its pattern is gone


def contrast(image, metres):
    """Luminance deviation over mean of a PIL `image` whose width covers `metres`, sampled once per CELL."""
    from PIL import Image, ImageStat
    w = max(4, min(image.size[0], round(metres / CELL)))
    h = max(4, min(image.size[1], round(metres * image.size[1] / image.size[0] / CELL)))
    st = ImageStat.Stat(image.convert("RGB").convert("L").resize((w, h), Image.BOX))
    return st.stddev[0] / max(st.mean[0], 4.0)


def lost(original, drawn):
    """True when `drawn` (a contrast) keeps under LOST of an `original` contrast that shows."""
    return original >= SHOWS and drawn < LOST * original


def audit(doc, original, drawn, min_share=0.01):
    """[(material, area share, original contrast, drawn contrast, free key)] of the lost patterns of a world manifest,
    largest first. `original(material)` and `drawn(free key)` give a contrast, or None where there is no image."""
    area, free = {}, {}
    for s in doc.get("surfaces", []):
        mat = str(s.get("material") or "").lower()
        a = float(s.get("area") or 0.0)
        area[mat] = area.get(mat, 0.0) + a
        free.setdefault(mat, s.get("free"))
    total = sum(area.values()) or 1.0
    out = []
    for mat in sorted(area, key=lambda m: (-area[m], m)):
        if area[mat] / total < min_share or not str(free[mat]).startswith("pbr:"):
            continue
        o, d = original(mat), drawn(free[mat])
        if o is not None and d is not None and lost(o, d):
            out.append((mat, area[mat] / total, o, d, free[mat]))
    return out
