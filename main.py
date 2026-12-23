#!/usr/bin/env python3
"""Corgi Astronaut Slurping Ramen in Zero Gravity.

Pure-stdlib program: rasterizes an original cartoon scene (supersampled 2x,
scanline polygon fills) and writes a 1024x1024 PNG to /output/entry.png
(or ./entry.png when /output is not writable, for local runs).
"""
import math
import os
import random
import struct
import zlib

W = H = 1024
SS = 2                      # supersampling factor
SW, SH = W * SS, H * SS
buf = bytearray(SW * SH * 3)
CLIP = None                 # (cx, cy, r) in output coords, or None
INK = (26, 32, 54)          # outline colour


def _span(y, x0, x1, col):
    """Fill horizontal span on supersampled row y (inclusive-ish)."""
    if y < 0 or y >= SH:
        return
    if CLIP is not None:
        cx, cy, r = CLIP[0] * SS, CLIP[1] * SS, CLIP[2] * SS
        dy = y - cy
        if abs(dy) >= r:
            return
        half = math.sqrt(r * r - dy * dy)
        x0 = max(x0, int(cx - half))
        x1 = min(x1, int(cx + half))
    x0 = max(0, x0)
    x1 = min(SW - 1, x1)
    if x1 < x0:
        return
    i = (y * SW + x0) * 3
    buf[i:i + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)


def poly(pts, col):
    """Scanline-fill a polygon given in output coordinates."""
    p = [(x * SS, y * SS) for x, y in pts]
    ys = [q[1] for q in p]
    y0, y1 = max(0, int(min(ys))), min(SH - 1, int(max(ys)))
    n = len(p)
    for y in range(y0, y1 + 1):
        yc = y + 0.5
        xs = []
        for i in range(n):
            x1, yy1 = p[i]
            x2, yy2 = p[(i + 1) % n]
            if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                xs.append(x1 + (yc - yy1) * (x2 - x1) / (yy2 - yy1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _span(y, int(math.ceil(xs[i] - 0.5)), int(math.floor(xs[i + 1] - 0.5)), col)


def ellipse(cx, cy, rx, ry, col, rot=0.0, n=72):
    a = math.radians(rot)
    ca, sa = math.cos(a), math.sin(a)
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        ex, ey = rx * math.cos(t), ry * math.sin(t)
        pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
    poly(pts, col)


def circle(cx, cy, r, col):
    ellipse(cx, cy, r, r, col, n=64)


def ring(cx, cy, r, wdt, col, a0=0.0, a1=360.0):
    steps = max(8, int(abs(a1 - a0) / 3))
    pts = []
    for i in range(steps + 1):
        t = math.radians(a0 + (a1 - a0) * i / steps)
        pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
    path(pts, wdt, col)


def line(p1, p2, wdt, col):
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    ln = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / ln * wdt / 2, dx / ln * wdt / 2
    poly([(p1[0] + nx, p1[1] + ny), (p2[0] + nx, p2[1] + ny),
          (p2[0] - nx, p2[1] - ny), (p1[0] - nx, p1[1] - ny)], col)
    circle(p1[0], p1[1], wdt / 2, col)
    circle(p2[0], p2[1], wdt / 2, col)


def path(pts, wdt, col):
    for i in range(len(pts) - 1):
        line(pts[i], pts[i + 1], wdt, col)


def bez(p0, p1, p2, p3, n=40):
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        out.append((u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]))
    return out


def rrect(cx, cy, w, h, r, col, rot=0.0):
    pts = []
    for ccx, ccy, a0 in ((cx + w/2 - r, cy - h/2 + r, -90), (cx + w/2 - r, cy + h/2 - r, 0),
                         (cx - w/2 + r, cy + h/2 - r, 90), (cx - w/2 + r, cy - h/2 + r, 180)):
        for i in range(9):
            t = math.radians(a0 + 90 * i / 8)
            pts.append((ccx + r * math.cos(t), ccy + r * math.sin(t)))
    if rot:
        a = math.radians(rot)
        ca, sa = math.cos(a), math.sin(a)
        pts = [(cx + (x - cx) * ca - (y - cy) * sa, cy + (x - cx) * sa + (y - cy) * ca)
               for x, y in pts]
    poly(pts, col)


def blob(cx, cy, r, col, seed=1, wob=0.28, rot=0.0):
    rnd = random.Random(seed)
    ph = [rnd.uniform(0, 6.28) for _ in range(3)]
    pts = []
    for i in range(48):
        t = 2 * math.pi * i / 48
        rr = r * (1 + wob * 0.5 * math.sin(3 * t + ph[0]) + wob * 0.35 * math.sin(5 * t + ph[1]))
        pts.append((cx + rr * math.cos(t), cy + rr * 0.72 * math.sin(t)))
    poly(pts, col)


def star4(cx, cy, r, col):
    pts = []
    for i in range(8):
        t = math.pi / 4 * i - math.pi / 2
        rr = r if i % 2 == 0 else r * 0.32
        pts.append((cx + rr * math.cos(t), cy + rr * math.sin(t)))
    poly(pts, col)


def heart(cx, cy, s, col):
    pts = []
    for i in range(40):
        t = 2 * math.pi * i / 40
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append((cx + x * s / 16, cy - y * s / 16))
    poly(pts, col)


def vgrad(y0, y1, c0, c1, x0=0, x1=W):
    global CLIP
    for y in range(int(y0), int(y1)):
        t = (y - y0) / max(1, (y1 - y0))
        col = tuple(int(c0[i] + (c1[i] - c0[i]) * t) for i in range(3))
        for sy in range(y * SS, (y + 1) * SS):
            _span(sy, x0 * SS, x1 * SS - 1, col)


# ---------------------------------------------------------------- scene
def draw():
    global CLIP
    rnd = random.Random(42)

    # --- station wall
    vgrad(0, H, (44, 58, 92), (24, 33, 58))
    for x in (128, 896):                       # panel seams
        line((x, 0), (x, H), 4, (30, 40, 68))
    line((0, 918), (W, 918), 5, (30, 40, 68))
    for x in (64, 960):                        # rivets
        for y in range(70, 1000, 150):
            circle(x, y, 7, (86, 104, 140))
            circle(x - 2, y - 2, 3, (150, 168, 200))
    rrect(512, 34, 560, 26, 13, (255, 214, 130))       # ceiling light strip
    rrect(512, 34, 560, 26, 13, (255, 236, 180))
    # little wall stickers / gauge, left side
    circle(92, 300, 42, INK); circle(92, 300, 37, (232, 238, 248))
    ring(92, 300, 27, 5, (70, 160, 190))
    line((92, 300), (112, 282), 6, (226, 59, 59)); circle(92, 300, 6, INK)
    rrect(96, 716, 96, 64, 10, INK); rrect(96, 716, 88, 56, 8, (250, 196, 84))
    heart(96, 720, 20, (226, 59, 59))
    path(bez((30, 60), (120, 130), (60, 210), (140, 250)), 7, (70, 88, 124))  # cable

    # --- porthole window over Earth
    wx, wy, wr = 648, 408, 342
    circle(wx, wy, wr + 14, INK)
    circle(wx, wy, wr, (178, 192, 214))
    circle(wx, wy, wr - 26, (120, 138, 168))
    circle(wx, wy, wr - 40, (16, 26, 54))
    for i in range(12):                        # rim bolts
        t = 2 * math.pi * i / 12 + 0.26
        bx, by = wx + (wr - 13) * math.cos(t), wy + (wr - 13) * math.sin(t)
        circle(bx, by, 10, (96, 112, 142)); circle(bx - 3, by - 3, 4, (210, 222, 240))

    CLIP = (wx, wy, wr - 40)
    vgrad(wy - wr, wy + wr, (8, 16, 44), (24, 52, 104), wx - wr, wx + wr)
    for _ in range(130):                       # stars
        sx = rnd.uniform(wx - wr, wx + wr); sy = rnd.uniform(wy - wr, wy + wr)
        if math.hypot(sx - wx, sy - wy) < wr - 48:
            circle(sx, sy, rnd.uniform(1.2, 3.2), (235, 242, 255))
    star4(452, 210, 15, (255, 240, 190)); star4(852, 168, 12, (255, 240, 190))
    star4(890, 330, 10, (200, 228, 255))
    circle(858, 250, 26, (226, 232, 242)); circle(848, 242, 6, (190, 200, 218))  # moon
    circle(868, 262, 5, (190, 200, 218))
    # Earth: big arc across the bottom of the window
    ex, ey, er = wx - 30, wy + 468, 470
    circle(ex, ey, er, (38, 110, 205))
    circle(ex, ey, er - 26, (52, 132, 226))
    blob(478, 618, 92, (84, 182, 104), seed=3)
    blob(756, 648, 78, (76, 172, 98), seed=7)
    blob(620, 726, 66, (96, 192, 112), seed=11)
    blob(420, 712, 52, (76, 172, 98), seed=5)
    blob(856, 566, 62, (84, 182, 104), seed=13)
    blob(884, 512, 44, (248, 252, 255), seed=14, wob=0.2)
    for cx, cy, r, sd in ((470, 618, 58, 2), (700, 622, 66, 4), (590, 690, 52, 6),
                          (820, 700, 48, 8), (380, 676, 40, 9)):
        blob(cx, cy, r, (248, 252, 255), seed=sd, wob=0.2)
    ring(ex, ey, er + 4, 9, (140, 205, 255), 195, 345)     # atmosphere glow
    CLIP = None
    ring(wx, wy, wr - 40, 6, INK)
    path(bez((430, 180), (520, 120), (640, 110), (740, 150)), 12, (255, 255, 255))  # glass shine

    # --- corgi astronaut (floating, tilted, head up-right)
    # backpack
    rrect(268, 588, 150, 220, 42, INK, rot=18)
    rrect(268, 588, 138, 208, 38, (64, 168, 196), rot=18)
    rrect(252, 540, 92, 62, 16, (44, 128, 156), rot=18)
    circle(300, 648, 17, (255, 214, 92)); ring(300, 648, 17, 5, INK)
    path(bez((300, 500), (350, 452), (420, 452), (452, 492)), 15, (120, 138, 168))  # hose
    path(bez((300, 500), (350, 452), (420, 452), (452, 492)), 7, (196, 210, 230))

    # stubby legs in suit boots, kicking
    for (lx, ly, rot) in ((330, 742, 32), (452, 776, -14)):
        ellipse(lx, ly, 66, 42, INK, rot=rot)
        ellipse(lx, ly, 59, 36, (244, 247, 251), rot=rot)
        ellipse(lx - 28, ly + 16, 36, 27, INK, rot=rot)          # boot
        ellipse(lx - 28, ly + 16, 30, 22, (226, 59, 59), rot=rot)
        ellipse(lx - 38, ly + 8, 12, 8, (255, 150, 140), rot=rot)
    # tail nub
    circle(282, 664, 34, INK); circle(282, 664, 28, (255, 243, 224))

    # suit torso
    ellipse(408, 622, 168, 138, INK, rot=-16)
    ellipse(408, 622, 160, 130, (244, 247, 251), rot=-16)
    ellipse(448, 656, 104, 84, (222, 232, 246), rot=-16)         # belly shade
    ellipse(430, 640, 86, 66, (255, 252, 246), rot=-16)
    rrect(392, 592, 104, 74, 16, INK, rot=-16)                   # chest pack
    rrect(392, 592, 96, 66, 13, (64, 168, 196), rot=-16)
    circle(362, 580, 13, (226, 59, 59)); circle(398, 574, 13, (255, 196, 64))
    circle(430, 596, 13, (84, 200, 120))
    rrect(396, 614, 62, 14, 7, (28, 90, 112), rot=-16)
    # mission patch
    circle(488, 712, 27, INK); circle(488, 712, 23, (36, 64, 140))
    star4(488, 706, 13, (255, 214, 92))
    path(bez((470, 728), (488, 718), (506, 728), (506, 728)), 6, (120, 200, 255))

    # left arm waving / paddling
    path(bez((330, 560), (262, 512), (238, 452), (262, 404)), 62, INK)
    path(bez((330, 560), (262, 512), (238, 452), (262, 404)), 50, (244, 247, 251))
    circle(264, 396, 40, INK); circle(264, 396, 34, (232, 155, 74))   # paw
    for dx, dy in ((-16, -14), (2, -20), (18, -10)):
        ellipse(264 + dx, 396 + dy, 10, 13, (255, 243, 224))
    ellipse(264, 408, 15, 11, (255, 243, 224))

    # --- head inside helmet bubble
    hx, hy = 492, 430
    # ears (big corgi triangles, rounded)
    for (exx, flip) in ((hx - 92, -1), (hx + 78, 1)):
        pts = bez((exx - 44 * flip, hy - 62), (exx - 52 * flip, hy - 168),
                  (exx + 6 * flip, hy - 214), (exx + 34 * flip, hy - 150)) + \
              bez((exx + 34 * flip, hy - 150), (exx + 48 * flip, hy - 96),
                  (exx + 40 * flip, hy - 66), (exx - 44 * flip, hy - 62))
        poly([(x, y) for x, y in pts], INK)
        inner = [(hx + (x - hx) * 0.86, hy - 40 + (y - hy + 40) * 0.86) for x, y in pts]
        poly(inner, (232, 155, 74))
        inner2 = [(hx + (x - hx) * 0.58, hy - 52 + (y - hy + 52) * 0.58) for x, y in pts]
        poly(inner2, (255, 183, 168))
    ellipse(hx, hy, 128, 112, INK, rot=-6)
    ellipse(hx, hy, 121, 105, (238, 164, 82), rot=-6)
    ellipse(hx - 66, hy + 44, 52, 42, (250, 186, 110), rot=-6)   # cheek shade
    ellipse(hx + 30, hy + 52, 78, 58, (255, 243, 224), rot=-6)   # muzzle / blaze
    ellipse(hx + 6, hy - 58, 34, 52, (255, 243, 224), rot=-10)   # forehead blaze
    # nose + slurping mouth
    ellipse(hx + 62, hy + 30, 27, 20, INK, rot=-8)
    ellipse(hx + 54, hy + 22, 10, 6, (120, 130, 160), rot=-8)
    ellipse(hx + 52, hy + 74, 30, 24, INK, rot=-6)               # open O mouth
    ellipse(hx + 52, hy + 76, 23, 18, (122, 44, 52), rot=-6)
    ellipse(hx + 66, hy + 88, 17, 10, (255, 128, 150), rot=18)   # tongue peek
    # happy eyes looking down-right at the noodles
    for exx in (hx - 52, hx + 44):
        ellipse(exx, hy - 16, 21, 26, INK)
        circle(exx + 7, hy - 26, 8, (255, 255, 255))
        circle(exx - 6, hy - 4, 4, (255, 255, 255))
    path(bez((hx - 78, hy - 58), (hx - 56, hy - 72), (hx - 34, hy - 70), (hx - 26, hy - 56)), 9, INK)
    path(bez((hx + 22, hy - 66), (hx + 46, hy - 80), (hx + 68, hy - 76), (hx + 74, hy - 60)), 9, INK)
    ellipse(hx - 92, hy + 34, 26, 15, (255, 158, 150))           # blush
    ellipse(hx + 96, hy + 44, 22, 13, (255, 158, 150))
    # helmet bubble
    ring(hx + 4, hy - 6, 168, 10, (168, 216, 246))
    ring(hx + 4, hy - 6, 168, 4, (235, 248, 255))
    path(bez((hx - 118, hy - 96), (hx - 84, hy - 142), (hx - 30, hy - 162), (hx + 22, hy - 158)),
         13, (255, 255, 255))
    ring(hx + 4, hy - 6, 168, 20, INK, 28, 152)                  # helmet base ring
    ring(hx + 4, hy - 6, 168, 13, (178, 192, 214), 28, 152)

    # --- ramen cup floating free, noodles escaping in zero-G
    cx, cy = 762, 618
    # noodle strands from cup up to the mouth (drawn before cup/chopsticks)
    mouth = (hx + 72, hy + 70)
    for k, (ox, oy, wdt, col) in enumerate((
            (0, -34, 11, (255, 216, 115)), (-18, -16, 9, (255, 196, 84)),
            (18, -12, 9, (255, 228, 150)), (-34, 6, 8, (255, 206, 96)),
            (34, 8, 8, (255, 216, 115)), (-6, -52, 8, (255, 228, 150)))):
        pts = []
        for i in range(41):
            t = i / 40
            x = (cx - 58 + ox) * (1 - t) + mouth[0] * t + math.sin(t * 13 + k * 1.7) * 26 * math.sin(t * math.pi) * (1 - t * 0.55)
            y = (cy - 84 + oy) * (1 - t) + mouth[1] * t - math.sin(t * math.pi) * 58
            pts.append((x, y))
        path(pts, wdt + 5, (196, 132, 44))
        path(pts, wdt, col)
    # a runaway noodle loop + shrimp + peas drifting
    loop = [(856 + (46 - i * 1.6) * math.cos(i * 0.55), 404 + (34 - i * 1.2) * math.sin(i * 0.55)) for i in range(20)]
    path(loop, 11, (196, 132, 44)); path(loop, 7, (255, 216, 115))
    path(bez((884, 486), (922, 458), (950, 490), (926, 524)), 28, INK)
    path(bez((884, 486), (922, 458), (950, 490), (926, 524)), 19, (255, 150, 128))
    for sx, sy in ((906, 472), (928, 482), (938, 502)):
        line((sx - 8, sy - 8), (sx + 8, sy + 8), 5, (255, 226, 210))
    for px, py in ((668, 372), (706, 330), (884, 606), (640, 700), (918, 452)):
        circle(px, py, 13, INK); circle(px, py, 10, (96, 200, 110))
        circle(px - 3, py - 3, 4, (190, 240, 190))
    for px, py, r in ((700, 452, 9), (646, 500, 7), (820, 528, 8), (596, 612, 7), (876, 372, 6)):
        circle(px, py, r, (255, 196, 110)); circle(px - 2, py - 2, 3, (255, 240, 210))

    # cup body (tilted trapezoid)
    cup = [(cx - 104, cy - 84), (cx + 104, cy - 104), (cx + 78, cy + 108), (cx - 74, cy + 116)]
    poly([(cx + (x - cx) * 1.06, cy + (y - cy) * 1.05) for x, y in cup], INK)
    poly(cup, (226, 59, 59))
    poly([(cx - 96, cy - 18), (cx + 96, cy - 36), (cx + 88, cy + 34), (cx - 88, cy + 44)],
         (255, 243, 224))                                        # label band
    heart(cx, cy + 2, 34, (226, 59, 59))
    ellipse(cx, cy - 94, 106, 30, INK, rot=-5)                   # rim
    ellipse(cx, cy - 94, 99, 25, (255, 176, 92), rot=-5)         # broth
    for bx, by, br in ((-58, -8, 26), (-8, -14, 30), (46, -6, 24), (8, 2, 22)):
        ellipse(cx + bx, cy - 94 + by, br, br * 0.5, (255, 216, 115), rot=-5)
    ellipse(cx + 52, cy - 104, 26, 17, (255, 252, 246), rot=-8)  # egg
    circle(cx + 52, cy - 104, 10, (255, 170, 40))
    rrect(cx - 66, cy - 112, 40, 34, 6, (38, 84, 60), rot=-14)   # nori
    # steam hearts
    heart(700, 462, 17, (255, 158, 170)); heart(828, 470, 13, (255, 183, 196))

    # right arm + paw gripping chopsticks into the noodle bundle
    path(bez((512, 640), (596, 636), (640, 600), (652, 556)), 64, INK)
    path(bez((512, 640), (596, 636), (640, 600), (652, 556)), 52, (244, 247, 251))
    line((640, 560), (716, 442), 14, INK); line((640, 560), (716, 442), 9, (150, 96, 52))
    line((668, 574), (756, 478), 14, INK); line((668, 574), (756, 478), 9, (176, 116, 64))
    circle(654, 556, 38, INK); circle(654, 556, 32, (232, 155, 74))
    for dx, dy in ((-14, -12), (4, -17), (18, -6)):
        ellipse(654 + dx, 556 + dy, 9, 12, (255, 243, 224))
    ellipse(654, 568, 14, 10, (255, 243, 224))

    # --- speech bubble: SLURP!
    bx, by = 210, 158
    poly([(bx + 96, by + 52), (bx + 168, by + 118), (bx + 58, by + 66)], INK)
    poly([(bx + 94, by + 50), (bx + 158, by + 108), (bx + 58, by + 62)], (255, 252, 246))
    ellipse(bx, by, 172, 84, INK); ellipse(bx, by, 165, 77, (255, 252, 246))
    draw_text("SLURP!", bx, by + 4, 9, (226, 59, 59))

    # sparkles + motion arcs
    star4(150, 470, 16, (255, 214, 92)); star4(922, 760, 18, (255, 214, 92))
    star4(560, 880, 14, (168, 216, 246)); star4(120, 852, 13, (168, 216, 246))
    ring(408, 622, 238, 7, (120, 150, 200), 118, 168)
    ring(408, 622, 262, 7, (120, 150, 200), 128, 162)
    heart(884, 842, 20, (255, 128, 150))
    line((742, 884), (820, 812), 13, INK); line((742, 884), (820, 812), 8, (178, 192, 214))
    ellipse(838, 796, 30, 21, INK, rot=-42); ellipse(838, 796, 24, 15, (214, 226, 242), rot=-42)
    for px, py, r in ((300, 880, 8), (352, 916, 6), (660, 920, 7), (180, 800, 6)):
        circle(px, py, r, (255, 196, 110)); circle(px - 2, py - 2, 3, (255, 240, 210))


FONT = {
    "S": ["01110", "10001", "10000", "01110", "00001", "10001", "01110"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "!": ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
}


def draw_text(text, cx, cy, cell, col):
    w = len(text) * 6 * cell - cell
    x0, y0 = cx - w / 2, cy - 3.5 * cell
    for i, ch in enumerate(text):
        glyph = FONT[ch]
        for r, row in enumerate(glyph):
            for c, bit in enumerate(row):
                if bit == "1":
                    circle(x0 + (i * 6 + c) * cell + cell / 2,
                           y0 + r * cell + cell / 2, cell * 0.62, col)


def write_png(path):
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        r0 = (2 * y) * SW * 3
        r1 = (2 * y + 1) * SW * 3
        for x in range(W):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            raw.append((buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2)
            raw.append((buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4]) >> 2)
            raw.append((buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5]) >> 2)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    draw()
    out = "/output/entry.png"
    try:
        os.makedirs("/output", exist_ok=True)
        size = write_png(out)
    except OSError:
        out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "entry.png")
        size = write_png(out)
    print(f"wrote {out} ({size} bytes, {W}x{H})")


if __name__ == "__main__":
    main()
