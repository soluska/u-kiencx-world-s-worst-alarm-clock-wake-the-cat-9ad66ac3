#!/usr/bin/env python3
"""World's worst alarm clock vs. an impossibly sleepy orange cat.

One caption-free 1024x1024 PNG, drawn procedurally with a tiny scanline
rasterizer in pure Python stdlib (no assets, no network, deterministic).
Rendered at 2x and box-downsampled for clean anti-aliased edges.
Writes /output/entry.png, falling back to ./entry.png.
"""
import math
import os
import struct
import zlib

S = 2            # supersample factor
W = 1024 * S     # canvas edge in device pixels

INK = (59, 35, 20)        # warm dark-brown outline
CAT = (245, 154, 60)      # orange
CAT_D = (217, 111, 30)    # stripe orange
CREAM = (255, 238, 214)
PINK = (244, 141, 160)
RED = (214, 48, 49)       # clock body
RED_D = (160, 32, 38)
SILVER = (198, 210, 220)
TEAL = (38, 138, 138)
TEAL_D = (27, 105, 108)
GOLD = (250, 199, 84)
WHITE = (255, 252, 245)
SWEAT = (110, 200, 240)


class Canvas:
    def __init__(self):
        self.buf = bytearray(W * W * 3)

    def span(self, y, x0, x1, color, alpha=1.0):
        if y < 0 or y >= W:
            return
        x0 = max(0, int(x0))
        x1 = min(W - 1, int(x1))
        if x1 < x0:
            return
        base = (y * W + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 1.0:
            self.buf[base:base + n * 3] = bytes(color) * n
        else:
            b = self.buf
            r, g, bl = color
            ia = 1.0 - alpha
            for i in range(base, base + n * 3, 3):
                b[i] = int(b[i] * ia + r * alpha)
                b[i + 1] = int(b[i + 1] * ia + g * alpha)
                b[i + 2] = int(b[i + 2] * ia + bl * alpha)

    def ellipse(self, cx, cy, rx, ry, color, rot=0.0, alpha=1.0):
        cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
        th = math.radians(rot)
        c, s = math.cos(th), math.sin(th)
        ext = math.sqrt((rx * c) ** 2 + (ry * s) ** 2)
        exty = math.sqrt((rx * s) ** 2 + (ry * c) ** 2)
        # (u/rx)^2 + (v/ry)^2 <= 1 with u = x c + y s, v = -x s + y c
        A = (c / rx) ** 2 + (s / ry) ** 2
        for yi in range(int(cy - exty), int(cy + exty) + 1):
            y = yi - cy
            B = 2.0 * y * s * c * (1.0 / rx ** 2 - 1.0 / ry ** 2)
            C = (y * s / rx) ** 2 + (y * c / ry) ** 2 - 1.0
            disc = B * B - 4.0 * A * C
            if disc < 0:
                continue
            root = math.sqrt(disc)
            x0 = cx + (-B - root) / (2.0 * A)
            x1 = cx + (-B + root) / (2.0 * A)
            self.span(yi, x0, x1, color, alpha)

    def oellipse(self, cx, cy, rx, ry, color, rot=0.0, w=7.0, alpha=1.0):
        self.ellipse(cx, cy, rx + w, ry + w, INK, rot, alpha)
        self.ellipse(cx, cy, rx, ry, color, rot, alpha)

    def polygon(self, pts, color, alpha=1.0):
        pts = [(x * S, y * S) for x, y in pts]
        ys = [p[1] for p in pts]
        for yi in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
                if (y0 <= yi < y1) or (y1 <= yi < y0):
                    xs.append(x0 + (yi - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(yi, xs[i], xs[i + 1], color, alpha)

    def opolygon(self, pts, color, w=7.0):
        # fat ink underlay: polygon plus ink capsules along every edge
        self.polygon(pts, INK)
        for a, b in zip(pts, pts[1:] + pts[:1]):
            self.capsule(a, b, w, INK)
        self.polygon(pts, color)

    def capsule(self, p1, p2, width, color, alpha=1.0):
        (x1, y1), (x2, y2) = p1, p2
        dx, dy = x2 - x1, y2 - y1
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln * width / 2.0, dx / ln * width / 2.0
        self.polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                      (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color, alpha)
        self.ellipse(x1, y1, width / 2.0, width / 2.0, color, alpha=alpha)
        self.ellipse(x2, y2, width / 2.0, width / 2.0, color, alpha=alpha)

    def ocapsule(self, p1, p2, width, color, w=7.0):
        self.capsule(p1, p2, width + 2 * w, INK)
        self.capsule(p1, p2, width, color)

    def polyline(self, pts, width, color, alpha=1.0):
        for a, b in zip(pts, pts[1:]):
            self.capsule(a, b, width, color, alpha)

    def arc(self, cx, cy, r, a0, a1, width, color, alpha=1.0):
        steps = max(8, int(abs(a1 - a0) / 6))
        pts = [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / steps)),
                cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / steps)))
               for i in range(steps + 1)]
        self.polyline(pts, width, color, alpha)

    def drop(self, cx, cy, r, color, rot=0.0):
        """Teardrop: circle plus a tapered tip."""
        self.ellipse(cx, cy, r, r, color)
        th = math.radians(rot)
        tip = (cx + math.sin(th) * r * 2.1, cy - math.cos(th) * r * 2.1)
        side = (math.cos(th) * r * 0.82, math.sin(th) * r * 0.82)
        self.polygon([(cx - side[0], cy - side[1]), tip,
                      (cx + side[0], cy + side[1])], color)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def draw(cv):
    # ---- dawn background -------------------------------------------------
    top, mid, bot = (255, 224, 178), (255, 201, 163), (247, 168, 128)
    for y in range(W):
        t = y / W
        col = lerp(top, mid, t * 2) if t < 0.5 else lerp(mid, bot, t * 2 - 1)
        cv.span(y, 0, W - 1, col)
    # sun with soft rays, top-left: it is morning, somebody should be up
    for i in range(8):
        a = math.radians(i * 45 + 12)
        a2 = a + math.radians(13)
        cv.polygon([(150, 140),
                    (150 + 330 * math.cos(a), 140 + 330 * math.sin(a)),
                    (150 + 330 * math.cos(a2), 140 + 330 * math.sin(a2))],
                   (255, 214, 130), alpha=0.35)
    cv.oellipse(150, 140, 74, 74, GOLD, w=6)
    cv.ellipse(150, 140, 58, 58, (255, 220, 120))
    # sleepy sun face: even the sun is barely awake
    cv.arc(122, 132, 13, 15, 165, 7, INK)
    cv.arc(178, 132, 13, 15, 165, 7, INK)
    cv.ellipse(150, 168, 12, 9, INK)
    # floor + rug
    for y in range(int(792 * S), W):
        cv.span(y, 0, W - 1, (232, 146, 104))
    cv.oellipse(520, 838, 468, 128, TEAL, w=7)
    cv.ellipse(520, 838, 408, 100, TEAL_D)
    cv.ellipse(520, 838, 330, 74, TEAL)

    # ---- the alarm clock, trapped and panicking --------------------------
    # splayed legs
    cv.ocapsule((160, 782), (118, 842), 20, SILVER, w=6)
    cv.ocapsule((272, 782), (318, 838), 20, SILVER, w=6)
    cv.oellipse(112, 848, 30, 15, RED_D, w=6)
    cv.oellipse(324, 844, 30, 15, RED_D, w=6)
    # bells, bent from ringing so hard
    cv.ocapsule((172, 606), (120, 552), 18, SILVER, w=6)
    cv.ocapsule((260, 606), (316, 558), 18, SILVER, w=6)
    cv.oellipse(102, 540, 60, 41, SILVER, rot=-32, w=7)
    cv.ellipse(102, 540, 42, 26, (224, 233, 242), rot=-32)
    cv.oellipse(334, 546, 60, 41, SILVER, rot=38, w=7)
    cv.ellipse(334, 546, 42, 26, (224, 233, 242), rot=38)
    # hammer between the bells, mid-flail
    cv.ocapsule((216, 600), (250, 536), 13, SILVER, w=5)
    cv.oellipse(256, 528, 19, 19, RED, w=6)
    # ringing motion arcs
    for r in (82, 112):
        cv.arc(102, 540, r, 145, 240, 11, RED)
        cv.arc(334, 546, r, -60, 35, 11, RED)
    # body + face
    cv.oellipse(216, 692, 126, 126, RED, w=8)
    cv.ellipse(216, 692, 102, 102, CREAM)
    # tick marks only (no numerals, no text anywhere)
    for i in range(12):
        a = math.radians(i * 30)
        r0 = 82 if i % 3 == 0 else 88
        cv.capsule((216 + r0 * math.cos(a), 692 + r0 * math.sin(a)),
                   (216 + 95 * math.cos(a), 692 + 95 * math.sin(a)),
                   9 if i % 3 == 0 else 6, INK)
    # panicked eyes looking up at the cat, screaming mouth
    cv.oellipse(180, 652, 17, 21, WHITE, w=5)
    cv.oellipse(246, 652, 17, 21, WHITE, w=5)
    cv.ellipse(185, 643, 7, 9, INK)
    cv.ellipse(251, 643, 7, 9, INK)
    cv.capsule((160, 618), (196, 630), 9, INK)   # worried brows
    cv.capsule((266, 618), (230, 630), 9, INK)
    cv.oellipse(213, 726, 21, 27, (120, 30, 36), w=6)
    cv.ellipse(213, 742, 13, 9, PINK)
    # clock hands gone limp, drooping straight down in defeat
    cv.polyline([(216, 692), (196, 714), (182, 726)], 12, INK)
    cv.polyline([(216, 692), (238, 712), (252, 722)], 10, INK)
    cv.oellipse(216, 692, 11, 11, RED_D, w=4)
    # sweat flying off
    for (x, y, r, rot) in [(52, 640, 13, -38), (44, 722, 11, -55),
                           (392, 640, 12, 40), (404, 722, 10, 58),
                           (70, 462, 11, -25), (372, 462, 11, 25)]:
        cv.drop(x, y, r, SWEAT, rot)

    # left arm held high: megaphone blasted straight at the cat's ear
    cv.ocapsule((104, 700), (80, 498), 24, RED, w=6)
    cv.opolygon([(58, 428), (188, 362), (218, 470), (84, 500)], RED, w=7)
    cv.oellipse(204, 416, 27, 58, RED_D, rot=16, w=6)
    cv.ellipse(204, 416, 15, 43, (90, 22, 28), rot=16)
    cv.oellipse(66, 464, 17, 34, RED_D, rot=16, w=5)
    for r in (44, 76, 108):   # sound waves rolling toward the ear
        cv.arc(218, 410, r, -48, 36, 12, RED)

    # ---- the cat: enormous, blissful, utterly unmoved --------------------
    # body sprawled on its side/back
    cv.oellipse(668, 648, 340, 212, CAT, rot=-7, w=8)
    cv.ellipse(692, 700, 246, 142, CREAM, rot=-7)          # belly
    for (x, y, rot) in [(748, 468, -6), (842, 492, 10), (912, 540, 24)]:
        cv.capsule((x - 26, y), (x + 26, y + 8), 21, CAT_D)  # back stripes
    # tail curled over the right flank, striped, cream tip
    tail = [(872, 824), (956, 764), (976, 652), (938, 556), (872, 512)]
    cv.polyline(tail, 56 + 14, INK)
    cv.polyline(tail, 56, CAT)
    for p in [(968, 706), (962, 606), (912, 536)]:
        cv.ellipse(p[0], p[1], 25, 15, CAT_D, rot=55)
    cv.ellipse(872, 512, 28, 28, CAT_D)
    # hind leg kicked out, toe beans on show
    cv.ocapsule((806, 724), (916, 786), 96, CAT, w=8)
    cv.oellipse(936, 792, 62, 52, CAT, rot=18, w=8)
    cv.ellipse(944, 800, 26, 20, PINK, rot=18)
    for (x, y) in [(908, 762), (940, 752), (968, 766)]:
        cv.ellipse(x, y, 12, 10, PINK)
    # one front paw flopped limp into the air
    cv.ocapsule((712, 520), (806, 404), 78, CAT, w=8)
    cv.oellipse(818, 386, 52, 48, CAT, rot=20, w=8)
    cv.ellipse(824, 392, 22, 17, PINK, rot=20)
    for (x, y) in [(792, 358), (822, 350), (850, 362)]:
        cv.ellipse(x, y, 10, 9, PINK)

    # head, cheek squashing down toward the clock
    cv.opolygon([(392, 424), (420, 292), (514, 380)], CAT, w=8)   # left ear
    cv.polygon([(418, 396), (432, 330), (484, 382)], PINK)
    cv.opolygon([(620, 386), (696, 290), (712, 432)], CAT, w=8)   # right ear
    cv.polygon([(646, 390), (684, 334), (692, 414)], PINK)
    cv.oellipse(548, 522, 190, 162, CAT, rot=-6, w=8)
    cv.ellipse(548, 600, 116, 74, CREAM, rot=-6)                  # muzzle
    for (x, y) in [(490, 386), (554, 374), (618, 386)]:           # forehead stripes
        cv.capsule((x, y), (x + 4, y + 40), 20, CAT_D)
    # blissfully shut eyes
    cv.arc(470, 506, 34, 18, 162, 13, INK)
    cv.arc(624, 506, 34, 18, 162, 13, INK)
    # nose + tiny contented mouth, one fang of pure smugness
    cv.opolygon([(528, 560), (568, 560), (548, 586)], PINK, w=5)
    cv.arc(524, 586, 25, 8, 150, 10, INK)
    cv.arc(574, 586, 25, 30, 172, 10, INK)
    cv.polygon([(508, 600), (524, 600), (515, 628)], WHITE)
    cv.ellipse(414, 572, 34, 20, PINK, rot=-8)                    # blush
    cv.ellipse(684, 572, 34, 20, PINK, rot=8)
    # whiskers, not even twitching
    for (a, b) in [((454, 580), (354, 560)), ((456, 600), (362, 606)),
                   ((642, 580), (744, 560)), ((640, 600), (736, 606))]:
        cv.capsule(a, b, 6, INK)
    # a drool drop of deep, deep sleep
    cv.drop(502, 648, 11, SWEAT, rot=180)

    # front paw flopped down on top of the clock, pinning it in place
    cv.ocapsule((556, 700), (452, 664), 88, CAT, w=8)
    cv.ocapsule((452, 664), (356, 612), 82, CAT, w=8)
    cv.oellipse(334, 604, 56, 48, CAT, rot=-18, w=8)
    for dx in (-28, 0, 28):
        cv.capsule((334 + dx, 578), (334 + dx, 606), 7, CAT_D)

    # right arm of the clock: feather tickling the cat's nose, zero effect
    cv.ocapsule((306, 762), (440, 640), 22, RED, w=6)
    cv.oellipse(446, 634, 17, 17, RED, w=5)
    cv.capsule((446, 634), (484, 588), 8, (150, 110, 70))
    cv.oellipse(496, 556, 18, 40, (140, 210, 230), rot=24, w=6)
    cv.capsule((486, 590), (508, 526), 6, TEAL_D)
    for i in range(4):
        y = 542 + i * 16
        cv.capsule((502, y), (524, y - 12), 5, TEAL_D)
        cv.capsule((500, y), (480, y - 10), 5, TEAL_D)

    # evidence of earlier failures: a dented trumpet abandoned on the rug
    cv.ocapsule((96, 884), (238, 856), 20, GOLD, w=6)
    cv.opolygon([(238, 856), (312, 818), (322, 884), (252, 884)], GOLD, w=6)
    cv.oellipse(318, 851, 16, 36, (214, 158, 44), rot=6, w=6)
    cv.capsule((150, 874), (150, 838), 13, GOLD)
    cv.capsule((186, 868), (186, 832), 13, GOLD)
    cv.ellipse(150, 834, 13, 9, SILVER)
    cv.ellipse(186, 828, 13, 9, SILVER)
    cv.arc(120, 906, 26, 200, 330, 9, INK)   # dent


def downsample(buf):
    """Box-average the 2x canvas to 1024x1024 RGB bytes."""
    out = bytearray(1024 * 1024 * 3)
    stride = W * 3
    for y in range(1024):
        r0 = y * 2 * stride
        r1 = r0 + stride
        o = y * 1024 * 3
        for x in range(1024):
            i0 = r0 + x * 6
            i1 = r1 + x * 6
            j = o + x * 3
            out[j] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3] + 2) // 4
            out[j + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4] + 2) // 4
            out[j + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5] + 2) // 4
    return bytes(out)


def write_png(path, rgb):
    raw = b"".join(b"\x00" + rgb[y * 3072:(y + 1) * 3072] for y in range(1024))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    cv = Canvas()
    draw(cv)
    rgb = downsample(cv.buf)
    out = "/output/entry.png"
    try:
        os.makedirs("/output", exist_ok=True)
        size = write_png(out, rgb)
    except OSError:
        out = os.path.join(os.getcwd(), "entry.png")
        size = write_png(out, rgb)
    print(f"wrote {out} ({size} bytes, 1024x1024)")


if __name__ == "__main__":
    main()
