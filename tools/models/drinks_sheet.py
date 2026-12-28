"""The painted sheet of the fxdrinksmachine stand-in (fixtures.py): the whole front on the left half, one side on the right.

Drawn here from shapes and Pillow's built-in font (Aileron, CC0), so the model stays CC0 and carries no brand. 1024 x 1024 px; the
front is 512 px for 0.92 m and the full height 1.82 m, so a pixel is 1.8 mm both ways.
"""
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

SIZE = 1024
FRONT = 512  # px across the 0.92 m front
SIDE = 423  # px across the 0.76 m side, starting at FRONT
LIT = (34, 48, 392, 652)  # the back-lit panel: left, top, right, bottom in sheet px
BAY = (70, 724, 356, 868)  # the delivery bay
PAY = (408, 250, 484, 640)  # the coin and button plate
RED, DEEP, CREAM, INK = (170, 34, 32), (112, 20, 22), (240, 236, 224), (24, 26, 30)
FLAVOURS = [((186, 36, 34), CREAM), ((34, 112, 62), (236, 220, 90)), ((222, 140, 30), CREAM), ((44, 78, 156), CREAM), ((226, 226, 220), (186, 36, 34))]


def _can(w, h, base, band):
    """One can, lit as a cylinder."""
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lip = h // 14
    d.rounded_rectangle((0, lip, w - 1, h - lip), w // 7, fill=base + (255,))
    d.polygon([(0, h * 0.62), (w, h * 0.34), (w, h * 0.56), (0, h * 0.84)], fill=band + (255,))
    d.ellipse((w * 0.3, h * 0.2, w * 0.7, h * 0.2 + w * 0.4), fill=band + (255,))
    d.rounded_rectangle((w * 0.08, 0, w * 0.92, lip * 1.6), lip // 2, fill=(188, 190, 194, 255))
    d.rounded_rectangle((w * 0.08, h - lip * 1.6, w * 0.92, h - 1), lip // 2, fill=(150, 152, 156, 255))
    px = im.load()
    for x in range(w):
        u = (x + 0.5) / w * 2 - 1
        k = 0.42 + 0.62 * (1 - u * u) ** 0.5 + (0.28 if -0.5 < u < -0.3 else 0)
        for y in range(h):
            r, g, b, a = px[x, y]
            px[x, y] = (min(255, int(r * k)), min(255, int(g * k)), min(255, int(b * k)), a)
    return im


def _wear(im, seed):
    """Fine speckle, runs down the paint and dirt gathering at the foot."""
    rnd = random.Random(seed)
    w, h = im.size
    small = Image.new("L", (w // 4, h // 4))
    small.putdata([rnd.randint(214, 255) for _ in range(small.width * small.height)])
    mask = small.resize((w, h), Image.BICUBIC)
    runs = Image.new("L", (w, h), 255)
    d = ImageDraw.Draw(runs)
    for _ in range(46):
        x, y = rnd.randrange(w), rnd.randrange(h)
        d.line((x, y, x + rnd.randint(-2, 2), y + rnd.randint(40, 260)), fill=rnd.randint(196, 236), width=rnd.randint(1, 4))
    for y in range(h - 150, h):
        t = (y - (h - 150)) / 150
        d.line((0, y, w, y), fill=int(255 - 120 * t * t))
    runs = runs.filter(ImageFilter.GaussianBlur(2.5))
    mask = ImageChops.multiply(mask, runs)
    out = ImageChops.multiply(im, Image.merge("RGB", (mask, mask, mask)))
    d = ImageDraw.Draw(out)
    for _ in range(60):  # chips to the primer
        x, y = rnd.randrange(w), int(h * (1 - rnd.random() ** 2 * 0.6))
        d.line((x, y, x + rnd.randint(-7, 7), y + rnd.randint(-3, 3)), fill=(128, 116, 108))
    return out


def _front():
    w, h = FRONT, SIZE
    im = Image.new("RGB", (w, h), RED)
    d = ImageDraw.Draw(im)
    d.polygon([(0, 700), (w, 610), (w, 672), (0, 772)], fill=CREAM)
    d.polygon([(0, 784), (w, 684), (w, 700), (0, 804)], fill=CREAM)
    d.rectangle((0, 0, w - 1, h - 1), outline=DEEP, width=8)
    d.rectangle((20, 20, w - 21, h - 40), outline=DEEP, width=2)  # the door seam
    # pay side
    l, t, r, b = PAY
    d.rounded_rectangle(PAY, 6, fill=(172, 174, 176), outline=(92, 94, 98), width=2)
    d.rectangle((l + 8, t + 10, r - 8, t + 38), fill=(14, 22, 18))
    d.text((l + 38, t + 24), "1.00", font=ImageFont.load_default(20), fill=(96, 236, 130), anchor="mm")
    for i in range(8):
        y = t + 52 + i * 27
        c = FLAVOURS[i % 5][0]
        d.rounded_rectangle((l + 10, y, r - 10, y + 20), 4, fill=c, outline=(60, 62, 66), width=2)
        d.rectangle((l + 16, y + 8, r - 30, y + 11), fill=CREAM)
    d.rounded_rectangle((l + 12, b - 112, r - 12, b - 84), 4, fill=(50, 52, 56))  # notes
    d.rectangle((l + 18, b - 100, r - 18, b - 96), fill=(4, 4, 4))
    d.rounded_rectangle((l + 28, b - 70, r - 28, b - 40), 4, fill=(120, 122, 126), outline=(60, 62, 66))  # coins
    d.rectangle((l + 36, b - 64, l + 39, b - 46), fill=(4, 4, 4))
    d.rounded_rectangle((l + 14, b - 30, r - 14, b - 8), 3, fill=(40, 42, 46))  # change
    # delivery bay
    l, t, r, b = BAY
    d.rounded_rectangle(BAY, 8, fill=(18, 19, 22), outline=(150, 152, 156), width=6)
    for y in range(t + 14, b - 14):
        k = int(26 + 58 * (y - t) / (b - t))
        d.line((l + 16, y, r - 16, y), fill=(k, k + 2, k + 5))
    d.text(((l + r) / 2, (t + b) / 2 + 6), "PUSH", font=ImageFont.load_default(34), fill=(196, 198, 202), anchor="mm")
    for i in range(6):  # louvres
        d.rectangle((60, 914 + i * 14, w - 60, 919 + i * 14), fill=(44, 12, 14))
    im = _wear(im, 5)
    # back-lit panel, clean behind its plastic
    l, t, r, b = LIT
    pw, ph = r - l, b - t
    lit = Image.new("RGB", (pw, ph))
    ld = ImageDraw.Draw(lit)
    for y in range(ph):
        k = 1 - 0.22 * abs(y / ph * 2 - 1) ** 2
        ld.line((0, y, pw, y), fill=(int(236 * k), int(242 * k), int(246 * k)))
    ld.rectangle((0, 0, pw, 138), fill=RED)
    ld.polygon([(0, 138), (0, 118), (pw, 84), (pw, 138)], fill=CREAM)
    ld.polygon([(0, 150), (0, 138), (pw, 104), (pw, 118)], fill=(44, 78, 156))
    ld.text((pw / 2, 34), "ICE COLD", font=ImageFont.load_default(38), fill=(250, 224, 120), anchor="mm")
    ld.text((pw / 2, 78), "DRINKS", font=ImageFont.load_default(56), fill=CREAM, anchor="mm", stroke_width=2, stroke_fill=DEEP)
    cw, ch = 56, 106
    for row in range(3):
        base = 280 + row * 142
        ld.rectangle((0, base, pw, base + 9), fill=(150, 154, 160))
        ld.rectangle((0, base + 9, pw, base + 14), fill=(196, 202, 208))
        for i in range(5):
            x = 19 + i * 66
            ld.ellipse((x - 4, base - 9, x + cw + 4, base + 5), fill=(170, 176, 182))
            can = _can(cw, ch, *FLAVOURS[(i + row * 2) % 5])
            lit.paste(can, (x, base - ch), can)
            ld.rounded_rectangle((x + 10, base + 14, x + cw - 10, base + 28), 2, fill=INK)
            ld.text((x + cw / 2, base + 21), "%s%d" % ("ABC"[row], i + 1), font=ImageFont.load_default(12), fill=CREAM, anchor="mm")
    im.paste(lit, (l, t))
    ImageDraw.Draw(im).rectangle((l - 5, t - 5, r + 4, b + 4), outline=INK, width=5)
    return im


def _side():
    w, h = SIDE, SIZE
    im = Image.new("RGB", (w, h), RED)
    d = ImageDraw.Draw(im)
    d.polygon([(0, 610), (w, 536), (w, 598), (0, 672)], fill=CREAM)
    d.polygon([(0, 684), (w, 610), (w, 626), (0, 700)], fill=CREAM)
    d.rectangle((0, 0, w - 1, h - 1), outline=DEEP, width=6)
    d.line((46, 0, 46, h), fill=DEEP, width=4)  # the door's edge
    for i in range(9):
        d.rounded_rectangle((w - 210, 830 + i * 15, w - 50, 836 + i * 15), 3, fill=(50, 12, 14))
    for y in (24, 500, 990):
        for x in (66, w - 20):
            d.ellipse((x - 4, y - 4, x + 4, y + 4), fill=(140, 134, 130))
    return _wear(im, 9)


def draw():
    im = Image.new("RGB", (SIZE, SIZE), RED)
    im.paste(_front(), (0, 0))
    side = _side()
    im.paste(side, (FRONT, 0))
    im.paste(side.crop((SIDE - 8, 0, SIDE, SIZE)).resize((SIZE - FRONT - SIDE, SIZE)), (FRONT + SIDE, 0))
    return im


if __name__ == "__main__":
    import sys
    draw().save(sys.argv[1])
