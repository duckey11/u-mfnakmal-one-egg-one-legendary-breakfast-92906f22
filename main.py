#!/usr/bin/env python3
"""The Golden Yolk Crown - one egg, stretched into a feast.

Pure-stdlib renderer: draws a 1024x1024 breakfast plate (one sunny-side-up
egg on garlic toast, with rosti, spinach, roast tomatoes, mushrooms and
scallions) and writes it as a PNG to <outdir>/entry.png.

Deterministic: no time, no unseeded randomness, no environment, no network,
no files read. PNG encoder written by hand on top of zlib.
"""

import math
import os
import struct
import sys
import zlib

W = 1024
H = 1024

# ---------------------------------------------------------------- palette
WOOD_TOP = (176, 122, 72)
WOOD_BOT = (128, 84, 46)
WOOD_DARK = (96, 60, 30)
WOOD_LINE = (104, 66, 34)
NAPKIN = (238, 228, 205)
NAPKIN_LINE = (214, 198, 168)
PLATE_SHADOW = (52, 30, 14)
PLATE_RIM = (246, 238, 220)
PLATE_INNER = (252, 246, 232)
PLATE_RING = (222, 205, 178)
TOAST_CRUST = (146, 84, 32)
TOAST = (214, 158, 74)
TOAST_DARK = (178, 118, 46)
WHITE = (255, 253, 245)
WHITE_EDGE = (238, 196, 110)
CRISP = (196, 128, 44)
YOLK_HI = (252, 205, 74)
YOLK_MID = (245, 184, 29)
YOLK_LO = (232, 137, 12)
ROSTI = (212, 152, 58)
ROSTI_DARK = (168, 108, 34)
SPINACH = (46, 92, 44)
SPINACH_LT = (74, 128, 58)
TOMATO = (214, 74, 38)
TOMATO_LT = (238, 110, 58)
TOMATO_DK = (168, 44, 24)
MUSH = (196, 150, 104)
MUSH_DK = (138, 96, 58)
SCALLION = (64, 140, 70)
INK = (58, 38, 20)

buf = bytearray(W * H * 3)


def clamp(v, lo=0, hi=255):
    return lo if v < lo else hi if v > hi else v


def lerp(a, b, t):
    return a + (b - a) * t


def mix(c1, c2, t):
    return (int(lerp(c1[0], c2[0], t) + 0.5),
            int(lerp(c1[1], c2[1], t) + 0.5),
            int(lerp(c1[2], c2[2], t) + 0.5))


def det(seed):
    """Deterministic pseudo-random in [0,1) from an integer seed."""
    x = (seed * 2654435761) & 0xFFFFFFFF
    x ^= x >> 15
    x = (x * 2246822519) & 0xFFFFFFFF
    x ^= x >> 13
    return ((x >> 8) & 0xFFFFFF) / 16777216.0


# ---------------------------------------------------------------- pixels
def set_px(x, y, c):
    if 0 <= x < W and 0 <= y < H:
        i = (y * W + x) * 3
        buf[i] = c[0]
        buf[i + 1] = c[1]
        buf[i + 2] = c[2]


def blend_px(x, y, c, a):
    """Blend colour c over the pixel with alpha a (0..255)."""
    if a <= 0 or not (0 <= x < W and 0 <= y < H):
        return
    i = (y * W + x) * 3
    if a >= 255:
        buf[i] = c[0]
        buf[i + 1] = c[1]
        buf[i + 2] = c[2]
        return
    inv = 255 - a
    buf[i] = (c[0] * a + buf[i] * inv) // 255
    buf[i + 1] = (c[1] * a + buf[i + 1] * inv) // 255
    buf[i + 2] = (c[2] * a + buf[i + 2] * inv) // 255


def hline(y, x0, x1, c, a=255):
    """Fast horizontal span fill."""
    if y < 0 or y >= H:
        return
    if x0 < 0:
        x0 = 0
    if x1 >= W:
        x1 = W - 1
    if x1 < x0:
        return
    n = x1 - x0 + 1
    i = (y * W + x0) * 3
    if a >= 255:
        buf[i:i + n * 3] = bytes(c) * n
    else:
        inv = 255 - a
        r, g, b = c
        for k in range(n):
            j = i + k * 3
            buf[j] = (r * a + buf[j] * inv) // 255
            buf[j + 1] = (g * a + buf[j + 1] * inv) // 255
            buf[j + 2] = (b * a + buf[j + 2] * inv) // 255


def fill_ellipse(cx, cy, rx, ry, c, a=255):
    """Solid filled ellipse via scanline spans."""
    for y in range(int(cy - ry), int(cy + ry) + 1):
        dy = (y - cy) / ry
        if dy > 1 or dy < -1:
            continue
        hw = rx * math.sqrt(max(0.0, 1.0 - dy * dy))
        hline(y, int(math.ceil(cx - hw)), int(math.floor(cx + hw)), c, a)


def ring_ellipse(cx, cy, rx, ry, thick, c, a=255):
    for y in range(int(cy - ry), int(cy + ry) + 1):
        dy = (y - cy) / ry
        if abs(dy) > 1:
            continue
        hw = rx * math.sqrt(max(0.0, 1.0 - dy * dy))
        rx2, ry2 = rx - thick, ry - thick
        if rx2 > 0 and abs(dy) < ry2 / ry:
            dy2 = (y - cy) / ry2
            hw2 = rx2 * math.sqrt(max(0.0, 1.0 - dy2 * dy2))
            hline(y, int(math.ceil(cx - hw)), int(math.floor(cx - hw2)), c, a)
            hline(y, int(math.ceil(cx + hw2)), int(math.floor(cx + hw)), c, a)
        else:
            hline(y, int(math.ceil(cx - hw)), int(math.floor(cx + hw)), c, a)


def disc(cx, cy, r, c, a=255):
    fill_ellipse(cx, cy, r, r, c, a)


def thick_line(x0, y0, x1, y1, width, c, a=255):
    steps = int(max(abs(x1 - x0), abs(y1 - y0)) * 1.2) + 1
    r = width / 2.0
    for s in range(steps + 1):
        t = s / steps
        disc(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r, c, a)


def poly_fill(points, c, a=255):
    """Fill a convex polygon with horizontal spans."""
    ys = [p[1] for p in points]
    y0, y1 = int(math.ceil(min(ys))), int(math.floor(max(ys)))
    n = len(points)
    for y in range(y0, y1 + 1):
        xs = []
        for k in range(n):
            ax, ay = points[k]
            bx, by = points[(k + 1) % n]
            if (ay <= y < by) or (by <= y < ay):
                t = (y - ay) / (by - ay)
                xs.append(ax + (bx - ax) * t)
        if len(xs) >= 2:
            hline(y, int(math.ceil(min(xs))), int(math.floor(max(xs))), c, a)


def rot(px, py, cx, cy, ang):
    ca, sa = math.cos(ang), math.sin(ang)
    dx, dy = px - cx, py - cy
    return (cx + dx * ca - dy * sa, cy + dx * sa + dy * ca)


# ---------------------------------------------------------------- table
def draw_table():
    for y in range(H):
        t = y / (H - 1)
        c = mix(WOOD_TOP, WOOD_BOT, t)
        buf[y * W * 3:(y + 1) * W * 3] = bytes(c) * W
    # plank seams + grain
    for py in (170, 430, 690, 930):
        for x in range(W):
            wob = int(3 * math.sin(x * 0.008 + py))
            set_px(x, py + wob, WOOD_LINE)
    for g in range(46):
        gx = int(det(g * 7 + 1) * W)
        gy = int(det(g * 7 + 2) * H)
        glen = 90 + int(det(g * 7 + 3) * 260)
        gcol = mix(WOOD_DARK, WOOD_TOP, det(g * 7 + 4) * 0.5)
        for s in range(glen):
            x = gx + s
            y = gy + int(4 * math.sin(s * 0.03 + g))
            if 0 <= x < W:
                blend_px(x, y, gcol, 46)


def draw_napkin():
    # linen napkin peeking from the top-left corner, under the plate edge
    pts = [(0, 0), (300, 0), (238, 210), (0, 262)]
    poly_fill(pts, NAPKIN)
    for k in range(6):
        y = 34 + k * 34
        thick_line(0, y, 300 - k * 10, y - 8, 2, NAPKIN_LINE, 120)
    # folded corner triangle
    poly_fill([(0, 0), (150, 0), (0, 130)], mix(NAPKIN, (255, 255, 255), 0.35))


def draw_fork():
    # fork lying on the right side, handle down, tines up
    cx, top = 946, 300
    for t in range(4):
        x = cx - 18 + t * 12
        thick_line(x, top, x, top + 92, 7, (196, 198, 200))
    # slim neck, then the handle tapering down
    poly_fill([(cx - 20, top + 88), (cx + 20, top + 88),
               (cx + 8, top + 128), (cx - 8, top + 128)], (190, 192, 195))
    poly_fill([(cx - 8, top + 124), (cx + 8, top + 124),
               (cx + 7, 640), (cx - 7, 640)], (186, 188, 191))
    disc(cx, 640, 8, (186, 188, 191))
    # soft shadow under fork
    thick_line(cx + 8, top + 8, cx + 8, 636, 4, (70, 44, 22), 60)


# ---------------------------------------------------------------- plate
PCX, PCY, PRX, PRY = 512, 452, 398, 372


def draw_plate():
    # soft shadow cast on the table, offset down-right (light from top-left)
    # solid pre-darkened wood tones (fast: no per-pixel alpha over 600k px)
    fill_ellipse(PCX + 16, PCY + 26, PRX + 6, PRY + 4, (104, 70, 40))
    fill_ellipse(PCX + 12, PCY + 20, PRX - 4, PRY - 6, (88, 58, 32))
    fill_ellipse(PCX, PCY, PRX, PRY, PLATE_RIM)
    # rim ring + inner well shading
    ring_ellipse(PCX, PCY, PRX - 2, PRY - 2, 6, PLATE_RING, 160)
    ring_ellipse(PCX, PCY, PRX - 52, PRY - 48, 5, (228, 212, 186), 130)
    fill_ellipse(PCX, PCY, PRX - 56, PRY - 52, PLATE_INNER)


# ---------------------------------------------------------------- toast
def draw_toast():
    cx, cy, hw, hh, ang = 512, 492, 218, 148, -0.10
    corners = [rot(cx - hw, cy - hh, cx, cy, ang), rot(cx + hw, cy - hh, cx, cy, ang),
               rot(cx + hw, cy + hh, cx, cy, ang), rot(cx - hw, cy + hh, cx, cy, ang)]
    # crust (slightly larger, darker) then crumb
    oc = [rot(cx - hw - 12, cy - hh - 10, cx, cy, ang), rot(cx + hw + 12, cy - hh - 10, cx, cy, ang),
          rot(cx + hw + 12, cy + hh + 10, cx, cy, ang), rot(cx - hw - 12, cy + hh + 10, cx, cy, ang)]
    poly_fill(oc, TOAST_CRUST)
    for p in oc:
        disc(p[0], p[1], 13, TOAST_CRUST)
    poly_fill(corners, TOAST)
    for p in corners:
        disc(p[0], p[1], 11, TOAST)
    # toasted gradient: darker at the bottom, golden in the middle
    # (fast row spans; blotches added as discs below, not per-pixel)
    for y in range(int(cy - hh), int(cy + hh) + 1):
        t = (y - (cy - hh)) / (2 * hh)
        shade = mix(TOAST, TOAST_DARK, t * 0.55)
        xs = []
        for k in range(4):
            ax, ay = corners[k]
            bx, by = corners[(k + 1) % 4]
            if (ay <= y < by) or (by <= y < ay):
                xs.append(ax + (bx - ax) * (y - ay) / (by - ay))
        if len(xs) >= 2:
            hline(y, int(min(xs)) + 8, int(max(xs)) - 8, shade, 110)
    for s in range(42):
        bx = cx - 180 + int(det(s * 17 + 81) * 360)
        by = cy - 120 + int(det(s * 17 + 82) * 240)
        disc(bx, by, 5 + det(s * 17 + 83) * 10, (150, 92, 30), 70)
    # garlic-butter sheen streaks
    for s in range(7):
        sx = cx - 150 + s * 48
        thick_line(sx, cy - 96, sx + 26, cy + 92, 5, (240, 200, 110), 60)
    # herbs on the toast
    for s in range(14):
        hx = cx - 170 + int(det(s * 13 + 2) * 340)
        hy = cy - 110 + int(det(s * 13 + 3) * 220)
        thick_line(hx, hy, hx + 9, hy + 3, 3, (58, 110, 52), 200)


# ---------------------------------------------------------------- egg white
def white_radius(theta):
    return 1.0 + 0.085 * math.sin(5 * theta + 0.6) + 0.055 * math.sin(9 * theta + 2.1) \
        + 0.04 * math.sin(13 * theta + 4.0)


def draw_egg_white():
    cx, cy, rx, ry = 500, 448, 205, 168
    for y in range(int(cy - ry - 8), int(cy + ry) + 9):
        for x in range(int(cx - rx - 8), int(cx + rx) + 9):
            dx = (x - cx) / rx
            dy = (y - cy) / ry
            d = math.sqrt(dx * dx + dy * dy)
            if d > 1.15:
                continue
            theta = math.atan2(dy, dx)
            edge = white_radius(theta)
            if d < edge - 0.03:
                # cooked white: bright, slightly warm near the yolk
                t = d / edge
                c = mix((255, 252, 240), WHITE, t)
                # faint golden tint close to the yolk
                if d < 0.62:
                    c = mix(c, (252, 238, 200), (0.62 - d) * 0.5)
                set_px(x, y, c)
            elif d < edge + 0.035:
                # crispy golden lace band at the rim
                set_px(x, y, mix((226, 164, 66), CRISP, 0.4))
            elif d < edge + 0.055:
                a = int(255 * (1 - (d - (edge + 0.035)) / 0.02))
                blend_px(x, y, (226, 164, 66), max(0, min(255, a)))
    # crispy golden lace at the wobbly rim
    for s in range(90):
        th = det(s * 3 + 11) * 6.28318
        rr = white_radius(th)
        ex = cx + math.cos(th) * rx * (rr - 0.015)
        ey = cy + math.sin(th) * ry * (rr - 0.015)
        if det(s * 3 + 12) > 0.35:
            disc(ex, ey, 3 + det(s * 3 + 13) * 6,
                 mix(CRISP, (232, 170, 70), det(s * 3 + 14)), 200)
    # a few browned freckles on the white
    for s in range(12):
        th = det(s * 5 + 21) * 6.28318
        rr = 0.60 + det(s * 5 + 22) * 0.30
        fx = cx + math.cos(th) * rx * rr
        fy = cy + math.sin(th) * ry * rr
        disc(fx, fy, 2 + det(s * 5 + 23) * 3, (206, 150, 70), 80)


# ---------------------------------------------------------------- yolk
def draw_yolk():
    cx, cy, r = 508, 438, 118
    for y in range(int(cy - r - 3), int(cy + r) + 4):
        for x in range(int(cx - r - 3), int(cx + r) + 4):
            dx = (x - cx) / r
            dy = (y - cy) / r
            d = math.sqrt(dx * dx + dy * dy)
            if d > 1.0:
                continue
            # radial gradient: bright top-centre, deep gold at the rim
            t = d
            c = mix(mix(YOLK_HI, YOLK_MID, min(1.0, t * 1.6)),
                    YOLK_LO, max(0.0, t - 0.55) / 0.45)
            # light from top-left
            lt = 1.0 - ((x - (cx - 40)) / (2 * r) + (y - (cy - 44)) / (2 * r))
            c = mix(c, (255, 226, 130), max(0.0, 0.16 - lt * 0.10))
            if d > 0.96:
                blend_px(x, y, c, int(255 * (1 - d) / 0.04))
            else:
                set_px(x, y, c)
    # glossy dome highlight (specular)
    fill_ellipse(cx - 42, cy - 46, 46, 26, (255, 244, 200), 150)
    fill_ellipse(cx - 46, cy - 50, 26, 14, (255, 252, 235), 210)
    disc(cx - 52, cy - 54, 6, (255, 255, 250), 235)
    # thin darker rim line for the dome
    ring_ellipse(cx, cy, r, r, 3, (214, 118, 8), 120)
    # flaky salt + cracked pepper on the yolk
    for s in range(10):
        sx = cx - 70 + int(det(s * 7 + 31) * 140)
        sy = cy - 60 + int(det(s * 7 + 32) * 110)
        disc(sx, sy, 2, (255, 255, 255), 220)
    for s in range(12):
        sx = cx - 80 + int(det(s * 7 + 41) * 160)
        sy = cy - 70 + int(det(s * 7 + 42) * 130)
        disc(sx, sy, 2, (40, 26, 12), 200)


# ---------------------------------------------------------------- sides
def draw_rosti():
    cx, cy, rx, ry = 322, 648, 118, 74
    fill_ellipse(cx, cy, rx, ry, ROSTI_DARK)
    fill_ellipse(cx, cy - 3, rx - 6, ry - 6, ROSTI)
    # shredded-potato strokes
    for s in range(150):
        sx = cx - rx + int(det(s * 11 + 51) * 2 * rx)
        sy = cy - ry + int(det(s * 11 + 52) * 2 * ry)
        dx = (sx - cx) / rx
        dy = (sy - cy) / ry
        if dx * dx + dy * dy > 0.85:
            continue
        ang = det(s * 11 + 53) * 3.14159
        ln = 8 + det(s * 11 + 54) * 16
        col = ROSTI_DARK if det(s * 11 + 55) > 0.45 else (232, 178, 84)
        thick_line(sx, sy, sx + math.cos(ang) * ln, sy + math.sin(ang) * ln,
                   3, col, 190)
    ring_ellipse(cx, cy, rx - 4, ry - 4, 4, (150, 96, 28), 140)
    disc(cx - 30, cy - 18, 5, (240, 196, 100), 160)


def draw_leaf(cx, cy, rx, ry, ang, base, light):
    pts = []
    for k in range(24):
        th = k / 24 * 6.28318
        rr = 1.0 - 0.35 * abs(math.sin(th * 0.5))
        lx, ly = math.cos(th) * rx * rr, math.sin(th) * ry
        pts.append(rot(cx + lx, cy + ly, cx, cy, ang))
    poly_fill(pts, base)
    # centre vein + side veins
    ex, ey = rot(cx + rx * 0.9, cy, cx, cy, ang)
    sx, sy = rot(cx - rx * 0.9, cy, cx, cy, ang)
    thick_line(sx, sy, ex, ey, 2, light, 90)
    for v in range(4):
        t = -0.5 + v * 0.33
        vx, vy = rot(cx + rx * t, cy, cx, cy, ang)
        thick_line(vx, vy, vx + 14, vy - 12, 2, light, 80)


def draw_spinach():
    leaves = [(706, 636, 78, 34, 0.35), (742, 590, 66, 30, -0.5),
              (668, 586, 60, 28, 1.1), (724, 668, 62, 28, 0.9),
              (676, 668, 54, 26, -1.2)]
    for i, (cx, cy, rx, ry, ang) in enumerate(leaves):
        base = SPINACH if i % 2 == 0 else mix(SPINACH, (34, 70, 36), 0.5)
        draw_leaf(cx, cy, rx, ry, ang, base, SPINACH_LT)
    # garlic slivers on the spinach
    for s in range(6):
        gx = 660 + int(det(s * 9 + 61) * 110)
        gy = 580 + int(det(s * 9 + 62) * 100)
        thick_line(gx, gy, gx + 12, gy + 4, 4, (244, 232, 200), 230)


def draw_tomato(cx, cy, r):
    fill_ellipse(cx, cy, r, r * 0.92, TOMATO_DK)
    for y in range(int(cy - r), int(cy + r) + 1):
        for x in range(int(cx - r), int(cx + r) + 1):
            dx = (x - cx) / r
            dy = (y - cy) / (r * 0.92)
            d = math.sqrt(dx * dx + dy * dy)
            if d > 1.0:
                continue
            c = mix(TOMATO_LT, TOMATO, min(1.0, d * 1.2))
            if d < 0.55:
                c = mix(c, (250, 150, 90), (0.55 - d) * 0.7)
            set_px(x, y, c)
    # glossy highlight
    fill_ellipse(cx - r * 0.35, cy - r * 0.38, r * 0.34, r * 0.2,
                 (255, 210, 180), 130)
    # cut face: pale centre + seeds
    fill_ellipse(cx, cy, r * 0.55, r * 0.5, (246, 150, 96))
    for s in range(5):
        th = s / 5 * 6.28318 + 0.5
        sx = cx + math.cos(th) * r * 0.32
        sy = cy + math.sin(th) * r * 0.30
        fill_ellipse(sx, sy, 9, 6, (252, 214, 160))
        disc(sx, sy, 3, (238, 160, 90))
    disc(cx, cy, 5, (226, 130, 70))


def draw_mushrooms():
    for i, (cx, cy, rx, ry, ang) in enumerate(
            [(596, 668, 52, 30, 0.4), (652, 702, 46, 26, -0.6),
             (556, 702, 42, 24, 0.9)]):
        fill_ellipse(cx, cy, rx, ry, (120, 82, 48))
        fill_ellipse(cx, cy - 4, rx - 4, ry - 4, (216, 176, 128))
        fill_ellipse(cx - 8, cy - 8, rx - 18, ry - 12, (232, 198, 152))
        # gills: short curved strokes across the cap
        for g in range(6):
            gx = cx - rx + 12 + g * 14
            thick_line(gx, cy - 6, gx + 3, cy + 12, 2, (140, 98, 58), 170)


def draw_scallions():
    spots = [(430, 560), (470, 610), (560, 580), (610, 540), (380, 620),
             (660, 620), (330, 560), (700, 480), (300, 660), (760, 640),
             (430, 380), (640, 360)]
    for i, (x, y) in enumerate(spots):
        r = 7 + int(det(i * 3 + 71) * 4)
        disc(x, y, r, (38, 110, 46))
        disc(x, y, r - 3, SCALLION)
        disc(x, y, r - 6, (150, 205, 110))


# ---------------------------------------------------------------- steam
def draw_steam():
    for s, bx in enumerate((452, 512, 572)):
        for k in range(46):
            t = k / 45
            y = 318 - t * 165
            x = bx + int(16 * math.sin(t * 5.2 + s * 2.1))
            a = int(70 * (1 - t) * (0.6 + 0.4 * math.sin(t * 9 + s)))
            disc(x, y, 7 + int(t * 6), (255, 255, 255), max(0, a))


# ---------------------------------------------------------------- text
FONT = {
    'A': ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    'B': ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    'C': ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    'D': ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    'E': ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    'F': ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    'G': ("01110", "10001", "10000", "10111", "10001", "10001", "01111"),
    'H': ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    'I': ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    'J': ("00111", "00010", "00010", "00010", "00010", "10010", "01100"),
    'K': ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    'L': ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    'M': ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    'N': ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    'O': ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    'P': ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    'Q': ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    'R': ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    'S': ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    'T': ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    'U': ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    'V': ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    'W': ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
    'X': ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    'Y': ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    'Z': ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    '0': ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    '1': ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    '2': ("01110", "10001", "00001", "00110", "01000", "10000", "11111"),
    '3': ("11111", "00010", "00100", "00010", "00001", "10001", "01110"),
    '4': ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    '5': ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    '6': ("01110", "10000", "10000", "11110", "10001", "10001", "01110"),
    '7': ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    '8': ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    '9': ("01110", "10001", "10001", "01111", "00001", "00001", "01110"),
    ',': ("00000", "00000", "00000", "00000", "00100", "00100", "01000"),
    '.': ("00000", "00000", "00000", "00000", "00000", "01100", "01100"),
    '-': ("00000", "00000", "00000", "01110", "00000", "00000", "00000"),
    "'": ("00100", "00100", "01000", "00000", "00000", "00000", "00000"),
    ' ': ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
}


def text_width(s, scale):
    return len(s) * 6 * scale - scale


def draw_text(s, cx, y, scale, color):
    x = cx - text_width(s, scale) // 2
    for ch in s:
        glyph = FONT.get(ch, FONT[' '])
        for r, row in enumerate(glyph):
            for c, bit in enumerate(row):
                if bit == '1':
                    for dy in range(scale):
                        hline(y + r * scale + dy, x + c * scale,
                              x + c * scale + scale - 1, color)
        x += 6 * scale


# ---------------------------------------------------------------- light + vignette
def finish_light():
    # one full pass: warm morning light from top-left + soft vignette.
    # Squared distances only (no sqrt per pixel) to stay fast.
    lx, ly = 300.0, 180.0
    for y in range(H):
        dy = (y - 512) / 512.0
        dy2 = dy * dy
        ly2 = ((y - ly) / 1300.0) ** 2
        for x in range(W):
            i = (y * W + x) * 3
            dx = (x - 512) / 512.0
            d2 = dx * dx + dy2
            vig = 1.0 - 0.16 * max(0.0, d2 - 0.30) / 0.70
            dl2 = ((x - lx) / 1300.0) ** 2 + ly2
            dl = 1.0 - dl2 if dl2 < 1.0 else 0.0
            warm = 1.0 + 0.07 * dl
            r = clamp(int(buf[i] * vig * warm + 6 * dl))
            g = clamp(int(buf[i + 1] * vig * warm))
            b = clamp(int(buf[i + 2] * vig * (1.0 - 0.035 * dl)))
            buf[i] = r
            buf[i + 1] = g
            buf[i + 2] = b


# ---------------------------------------------------------------- PNG encoder
def png_chunk(typ, data):
    out = struct.pack(">I", len(data)) + typ + data
    out += struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)
    return out


def encode_png():
    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        raw += buf[y * W * 3:(y + 1) * W * 3]
    comp = zlib.compress(bytes(raw), 9)
    if len(comp) > 900000:
        # fall back to Paeth filtering if the plain encoding is too big
        rawp = bytearray()
        for y in range(H):
            row = bytes(buf[y * W * 3:(y + 1) * W * 3])
            rawp.append(4)
            prev = bytes(buf[(y - 1) * W * 3:y * W * 3]) if y else bytes(W * 3)
            enc = bytearray(W * 3)
            for i in range(W * 3):
                a = row[i - 3] if i >= 3 else 0
                b = prev[i]
                c = prev[i - 3] if i >= 3 else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                enc[i] = (row[i] - pr) & 0xFF
            rawp += enc
        compp = zlib.compress(bytes(rawp), 9)
        if len(compp) < len(comp):
            comp = compp
    png = b"\x89PNG\r\n\x1a\n"
    png += png_chunk(b"IHDR", ihdr)
    png += png_chunk(b"IDAT", comp)
    png += png_chunk(b"IEND", b"")
    return png


# ---------------------------------------------------------------- main
def main(argv):
    outdir = argv[1] if len(argv) > 1 else "/output"
    draw_table()
    draw_napkin()
    draw_fork()
    draw_plate()
    draw_toast()
    draw_egg_white()
    draw_yolk()
    draw_rosti()
    draw_spinach()
    draw_tomato(330, 300, 62)
    draw_tomato(700, 292, 58)
    draw_mushrooms()
    draw_scallions()
    draw_steam()
    # cream menu-card plaque on the table below the plate, then the text
    # solid colour (no overlapping alpha shapes, which would double-blend)
    for y in range(852, 966):
        hline(y, 118, 906, (238, 228, 202))
    disc(118, 909, 57, (238, 228, 202))
    disc(906, 909, 57, (238, 228, 202))
    draw_text("ONE EGG, ONE LEGEND", 512, 878, 4, INK)
    draw_text("THE GOLDEN YOLK CROWN - ONE EGG, STRETCHED INTO A FEAST",
              512, 928, 2, INK)
    finish_light()
    png = encode_png()
    path = os.path.join(outdir, "entry.png")
    with open(path, "wb") as f:
        f.write(png)
    os.chmod(path, 0o644)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
