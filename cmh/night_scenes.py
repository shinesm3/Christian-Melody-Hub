"""Animated 1080p night scenes drawn in code (own artwork). frame(name, t) -> RGB uint8."""
import math, random
import cairocffi as cairo, cv2, numpy as np
W, H = 1920, 1080
BW, BH = 2016, 1134                      # drawn a little larger, for the slow camera drift
cv2.setNumThreads(2)

def surf(w=BW, h=BH):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h); return s, cairo.Context(s)
def arr(s):
    a = np.frombuffer(s.get_data(), np.uint8).reshape(s.get_height(), s.get_stride() // 4, 4)
    return cv2.cvtColor(a, cv2.COLOR_BGRA2RGBA)             # premultiplied
def over(dst, spr, x, y, k=1.0):
    h, w = spr.shape[:2]; x0, y0 = max(0, x), max(0, y); x1, y1 = min(dst.shape[1], x + w), min(dst.shape[0], y + h)
    if x1 <= x0 or y1 <= y0: return
    s = spr[y0 - y:y1 - y, x0 - x:x1 - x]
    if k < 1: s = cv2.convertScaleAbs(s, alpha=k)
    inv = cv2.cvtColor(255 - s[:, :, 3], cv2.COLOR_GRAY2RGB)
    d = dst[y0:y1, x0:x1]
    d[:] = cv2.add(cv2.multiply(d, inv, scale=1 / 255), s[:, :, :3])
def glow_patch(r, color, power=2.2):
    y, x = np.mgrid[-r:r, -r:r].astype(np.float32) / r
    g = np.clip(1 - np.sqrt(x * x + y * y), 0, 1) ** power
    n = np.random.default_rng(1).random(g.shape + (1,), np.float32)
    return np.clip(g[..., None] * np.array(color, np.float32) + (g[..., None] > .004) * (n - .5), 0, 255).astype(np.uint8)
def add(dst, p, cx, cy, k=1.0):
    r = p.shape[0] // 2; x, y = int(cx) - r, int(cy) - r
    x0, y0 = max(0, x), max(0, y); x1, y1 = min(dst.shape[1], x + 2 * r), min(dst.shape[0], y + 2 * r)
    if x1 <= x0 or y1 <= y0: return
    d = dst[y0:y1, x0:x1]; cv2.add(d, cv2.convertScaleAbs(p[y0 - y:y1 - y, x0 - x:x1 - x], alpha=k), d)
def sky(stops, h=BH):
    ys = np.linspace(0, 1, h); pos = [p for p, _ in stops]
    g = np.stack([np.interp(ys, pos, [c[i] for _, c in stops]) for i in range(3)], -1)[:, None, :]
    n = np.random.default_rng(3).random((h, BW, 1)) - .5
    return np.clip(g + n * 1.6, 0, 255).astype(np.uint8).copy()
def hills(c, y, amp, seed, col, bottom=BH, col2=None):
    r = random.Random(seed); ph = [r.uniform(0, 6) for _ in range(4)]
    c.move_to(0, bottom)
    for x in range(0, BW + 12, 12):
        u = x / BW * 6.28
        c.line_to(x, y - amp * (.55 * math.sin(u * 1.1 + ph[0]) + .3 * math.sin(u * 2.3 + ph[1]) + .12 * math.sin(u * 5 + ph[2])))
    c.line_to(BW, bottom); c.close_path()
    g = cairo.LinearGradient(0, y - amp, 0, bottom); g.add_color_stop_rgb(0, *col); g.add_color_stop_rgb(1, *(col2 or col)); c.set_source(g); c.fill()
def palm(h, lean, col, seed):
    """Coconut palm sprite; base at bottom centre."""
    w = int(h * 1.5); s, c = surf(w, h + 20); r = random.Random(seed); bx, by = w / 2, h + 20; tx, ty = w / 2 + lean * h, h * .33
    c.set_source_rgb(*col); a = h * .022; b = h * .011
    c.move_to(bx - a * 1.3, by); c.curve_to(bx - a, h * .7, tx - lean * h * .35 - b, h * .5, tx - b, ty); c.line_to(tx + b, ty)
    c.curve_to(tx - lean * h * .35 + b, h * .5, bx + a, h * .7, bx + a * 1.3, by); c.fill()
    for i in range(13):
        ang = math.radians(-200 + i * 18.5 + r.uniform(-5, 5)); L = h * r.uniform(.33, .41)
        ex, ey = tx + math.cos(ang) * L, ty + math.sin(ang) * L * .72 + L * .34
        mx, my = tx + math.cos(ang) * L * .55, ty + math.sin(ang) * L * .8 - L * .1
        pts = [((1 - u) ** 2 * tx + 2 * u * (1 - u) * mx + u * u * ex, (1 - u) ** 2 * ty + 2 * u * (1 - u) * my + u * u * ey) for u in np.linspace(0, 1, 26)]
        c.set_line_width(h * .006); c.move_to(*pts[0]); [c.line_to(*p) for p in pts[1:]]; c.stroke()
        for j in range(2, 26):
            (x0, y0), (x1, y1) = pts[j - 1], pts[j]; d = math.atan2(y1 - y0, x1 - x0); l = h * .085 * math.sin(math.pi * min(1, (j + 3) / 28)) ** .7
            for sd in (-1, 1):
                q = d + sd * .95; lx, ly = x1 + math.cos(q) * l, y1 + math.sin(q) * l + l * .35
                c.move_to(x0, y0); c.line_to(lx, ly); c.line_to(x1, y1); c.close_path(); c.fill()
    for k in range(5): c.arc(tx + (k - 2) * h * .017, ty + h * .02 + (k % 2) * h * .012, h * .014, 0, 7); c.fill()
    return arr(s)
def sway(dst, spr, x, base, t, amp=.5, ph=0.):
    h, w = spr.shape[:2]; M = cv2.getRotationMatrix2D((w / 2, h), amp * math.sin(t * .55 + ph) + amp * .3 * math.sin(t * 1.3 + ph), 1)
    over(dst, cv2.warpAffine(spr, M, (w, h), flags=cv2.INTER_LINEAR), int(x - w / 2), int(base - h))
def cloud_strip(h, seed, col, strength):
    r = np.random.default_rng(seed); a = np.zeros((h // 4, BW // 4), np.float32)
    for n, k in ((5, 1.), (11, .5), (23, .25)):
        q = r.random((max(3, n // 2), n)).astype(np.float32); q[:, -1] = q[:, 0]; a += k * cv2.resize(q, (BW // 4, h // 4), interpolation=cv2.INTER_CUBIC)
    a = np.clip((a - .95) / .6, 0, 1) * np.sin(np.linspace(0, math.pi, h // 4))[:, None]
    a = cv2.resize(a.astype(np.float32), (BW, h), interpolation=cv2.INTER_CUBIC); e = np.minimum(1, np.minimum(np.arange(BW), np.arange(BW)[::-1]) / 200)
    return np.clip(a[..., None] * e[None, :, None] * np.array(col) * strength, 0, 255).astype(np.uint8)

STAR = glow_patch(9, (235, 240, 255), 2.6); BIG = glow_patch(20, (225, 235, 255), 3.4); FLY = glow_patch(16, (235, 225, 110), 2.4)
class Scene:
    stars_to, nstars, seed = 560, 150, 1
    def __init__(self):
        r = random.Random(self.seed)
        self.st = [(r.uniform(10, BW - 10), r.uniform(10, self.stars_to) , r.uniform(.25, 1), r.uniform(.5, 1.6), r.uniform(0, 6), r.random() < .1) for _ in range(self.nstars)]
        self.build()
        mx, my, mr = self.moon_at
        self.st = [q for q in self.st if (self.mask is None or self.mask[int(q[1]), int(q[0])] > 200) and math.hypot(q[0] - mx, q[1] - my) > mr + 24]
    mask = None; moon_at = (-999, -999, 0)
    def twinkle(self, f, t):
        for x, y, b, w, p, big in self.st: add(f, BIG if big else STAR, x, y, b * (.62 + .38 * math.sin(t * w + p)))
    def clouds(self, f, t, y, speed=7):
        h = self.cl.shape[0]; o = int(t * speed) % BW; c = np.roll(self.cl, o, 1)
        if self.mask is not None: c = cv2.multiply(c, cv2.cvtColor(self.mask[y:y + h], cv2.COLOR_GRAY2RGB), scale=1 / 255)
        d = f[y:y + h]; cv2.add(d, c, d)
    def moon(self, f, x, y, r, warm=False):
        self.moon_at = (x, y, r); c1 = (150, 165, 200) if not warm else (190, 165, 120)
        add(f, glow_patch(r * 7, tuple(v * .42 for v in c1), 2.6), x, y); s, c = surf(2 * r + 8, 2 * r + 8)
        g = cairo.RadialGradient(r * .8, r * .8, r * .1, r + 4, r + 4, r); g.add_color_stop_rgb(0, 1, .99, .93); g.add_color_stop_rgb(1, .87, .88, .87)
        c.set_source(g); c.arc(r + 4, r + 4, r, 0, 7); c.fill(); c.set_source_rgba(.68, .7, .74, .35)
        for px, py, pr in ((.7, .75, .2), (1.25, .65, .13), (1.1, 1.25, .26), (.6, 1.3, .11), (1.5, 1.15, .1)): c.arc(4 + px * r, 4 + py * r, pr * r, 0, 7); c.fill()
        over(f, arr(s), int(x - r - 4), int(y - r - 4))
def skymask(silh):      # 255 where nothing is drawn in front of the sky
    return 255 - silh[:, :, 3]
def water(base, top, t, dst, a=7):
    h = BH - top; yy = np.arange(h, dtype=np.float32); d = yy / h
    dx = a * (.35 + d) * (np.sin(yy * .16 / (.35 + d) + t * 1.3) + .6 * np.sin(yy * .37 / (.4 + d) - t * 1.9))
    mx = (np.arange(BW, dtype=np.float32)[None, :] + dx[:, None]).astype(np.float32); my = np.repeat((yy + 1.5 * np.sin(yy * .25 + t * 1.6))[:, None], BW, 1).astype(np.float32)
    dst[top:] = cv2.remap(base, mx, np.clip(my, 0, h - 1), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
def reflect(img, top, dark=.62, tint=(6, 14, 26)):
    h = BH - top; src = img[max(0, top - h):top][::-1]; src = cv2.resize(src, (BW, h)); src = cv2.GaussianBlur(src, (1, 9), 2)
    return cv2.add(cv2.convertScaleAbs(src, alpha=dark), np.full_like(src, tint))

class Backwater(Scene):
    seed = 4; stars_to = 500
    def build(self):
        self.b = sky([(0, (9, 14, 42)), (.35, (22, 36, 84)), (.6, (58, 78, 128)), (1, (60, 78, 120))]); self.top = 690; self.moon(self.b, 1380, 235, 66)
        s, c = surf(); hills(c, 640, 26, 5, (.09, .14, .27), self.top); hills(c, 672, 16, 9, (.045, .08, .16), self.top); r = random.Random(3)
        for i in range(90):                      # far tree line
            x = r.uniform(0, BW); q = r.uniform(14, 34); c.set_source_rgb(.04, .075, .15); c.arc(x, 672, q, 0, 7); c.fill()
        c.rectangle(0, self.top, BW, BH); c.set_operator(cairo.OPERATOR_CLEAR); c.fill(); m = arr(s); over(self.b, m, 0, 0); self.mask = skymask(m)
        for x, h, l, sd in ((330, 230, .08, 1), (420, 190, -.1, 2), (1720, 220, -.09, 3), (1810, 175, .1, 5)):
            over(self.b, palm(h, l, (.035, .065, .13), sd), int(x - h * .75), 690 - h - 16)
        for x, y in ((610, 668), (640, 670), (1120, 672)): add(self.b, glow_patch(26, (255, 190, 90), 2), x, y); 
        self.w = reflect(self.b, self.top); yy, xx = np.mgrid[0:BH - self.top, 0:BW]
        path = np.exp(-((xx - 1380) / (60 + yy * .5)) ** 2) * (.35 + .65 * (np.sin(yy * .5 + np.sin(xx * .03) * 3) > .1)); self.w = cv2.add(self.w, (path[..., None] * np.array((120, 128, 140))).astype(np.uint8))
        self.cl = cloud_strip(300, 2, (90, 105, 145), .5); self.p1 = palm(900, .12, (.012, .022, .05), 11); self.p2 = palm(720, -.14, (.015, .028, .06), 12)
        s, c = surf(420, 170); c.set_source_rgb(.02, .03, .06)     # vallam with a small canopy and a lantern
        c.move_to(8, 74); c.curve_to(60, 128, 340, 128, 412, 66); c.curve_to(360, 104, 90, 108, 8, 74); c.fill(); c.move_to(60, 100); c.curve_to(120, 138, 300, 138, 360, 98); c.fill()
        c.move_to(130, 104); c.curve_to(135, 40, 265, 40, 270, 104); c.close_path(); c.fill(); c.rectangle(318, 40, 4, 60); c.fill(); self.boat = arr(s); self.lan = glow_patch(90, (255, 175, 80), 2.3)
    def draw(self, t):
        f = self.b.copy(); self.twinkle(f, t); self.clouds(f, t, 120); water(self.w, self.top, t, f)
        x = 560 + 5.5 * (t % 70); y = 775 + 3 * math.sin(t * .8); over(f, self.boat, int(x), int(y)); k = .85 + .1 * math.sin(t * 5) + .05 * math.sin(t * 13); add(f, self.lan, x + 320, y + 44, k); add(f, self.lan, x + 320, y + 170, k * .35)
        sway(f, self.p1, 120, 1150, t, .45); sway(f, self.p2, 1900, 1160, t, .5, 2); return f

class Village(Scene):
    seed = 8; stars_to = 620; nstars = 210
    def build(self):
        self.b = sky([(0, (8, 11, 36)), (.45, (26, 34, 82)), (.75, (70, 66, 118)), (1, (80, 70, 110))]); self.moon(self.b, 420, 210, 52); s, c = surf()
        hills(c, 610, 60, 21, (.13, .14, .29), col2=(.09, .11, .22)); hills(c, 700, 45, 22, (.08, .1, .2), col2=(.05, .08, .15)); hills(c, 830, 26, 23, (.035, .065, .1), col2=(.015, .03, .05)); self.win = []
        def house(x, y, k):
            c.set_source_rgb(.09, .085, .13); c.rectangle(x, y, 250 * k, 105 * k); c.fill(); c.set_source_rgb(.15, .075, .085)
            c.move_to(x - 34 * k, y + 6 * k); c.line_to(x + 48 * k, y - 78 * k); c.line_to(x + 202 * k, y - 78 * k); c.line_to(x + 284 * k, y + 6 * k); c.fill()
            c.set_source_rgba(0, 0, 0, .22); c.set_line_width(2 * k)
            for i in range(1, 7): c.move_to(x - 34 * k + 12 * k * i, y + 6 * k - 12 * k * i); c.line_to(x + 284 * k - 12 * k * i, y + 6 * k - 12 * k * i); c.stroke()
            c.set_source_rgb(.06, .055, .09); [(c.rectangle(x + q * k, y + 4 * k, 6 * k, 101 * k), c.fill()) for q in (-18, 262)]
            for q, w, h in ((30, 42, 46), (178, 42, 46), (106, 40, 80)):
                g = cairo.LinearGradient(0, y, 0, y + 100 * k); g.add_color_stop_rgb(0, 1, .86, .5); g.add_color_stop_rgb(1, .95, .6, .24); c.set_source(g); yy = y + (26 if h < 60 else 25) * k; c.rectangle(x + q * k, yy, w * k, h * k); c.fill()
                c.set_source_rgb(.12, .07, .07); c.rectangle(x + (q + w / 2 - 1.5) * k, yy, 3 * k, h * k); c.rectangle(x + q * k, yy + h * k * .45, w * k, 3 * k); c.fill(); self.win.append((x + (q + w / 2) * k, yy + h * k / 2, k))
        house(1010, 800, 1.35); house(420, 805, .8); house(1560, 790, .7); m = arr(s); over(self.b, m, 0, 0); self.mask = skymask(m)
        self.cl = cloud_strip(280, 7, (110, 105, 155), .42); self.p1 = palm(620, .1, (.012, .025, .045), 31); self.p2 = palm(480, -.12, (.016, .03, .055), 32); self.p3 = palm(860, -.1, (.01, .02, .035), 33)
        self.g = glow_patch(120, (190, 115, 45), 2.2); r = random.Random(5); self.fl = [(r.uniform(100, 1900), r.uniform(870, 1090), r.uniform(0, 6), r.uniform(.25, .6)) for _ in range(26)]
    def draw(self, t):
        f = self.b.copy(); self.twinkle(f, t); self.clouds(f, t, 150, 6)
        for i, (x, y, k) in enumerate(self.win): add(f, self.g, x, y, (.42 + .05 * math.sin(t * 1.7 + i)) * min(1, k + .1))
        sway(f, self.p1, 850, 965, t, .5); sway(f, self.p2, 1450, 950, t, .5, 1); sway(f, self.p3, 1850, 1150, t, .4, 2)
        for x, y, p, w in self.fl: add(f, FLY, x + 60 * math.sin(t * w + p), y + 24 * math.sin(t * w * 1.7 + p), max(0, math.sin(t * 1.1 + p * 3)) ** 2)
        return f

class Church(Scene):
    seed = 15; stars_to = 640; nstars = 190
    def build(self):
        self.b = sky([(0, (10, 12, 40)), (.5, (34, 40, 96)), (.8, (92, 80, 132)), (1, (92, 80, 130))]); self.moon(self.b, 1500, 220, 60); s, c = surf()
        hills(c, 720, 50, 41, (.12, .13, .27), col2=(.07, .09, .18)); c.move_to(0, BH); c.curve_to(300, 860, 700, 742, 1000, 742); c.curve_to(1350, 742, 1700, 880, BW, 930); c.line_to(BW, BH); c.close_path(); g = cairo.LinearGradient(0, 740, 0, BH); g.add_color_stop_rgb(0, .05, .085, .13); g.add_color_stop_rgb(1, .015, .03, .05); c.set_source(g); c.fill()
        X, Y = 1000, 752; wall = (.33, .35, .5)
        g = cairo.LinearGradient(X - 170, 0, X + 170, 0); g.add_color_stop_rgb(0, .22, .24, .38); g.add_color_stop_rgb(1, .42, .44, .6); c.set_source(g)
        c.move_to(X - 170, Y); c.line_to(X - 170, Y - 190); c.curve_to(X - 130, Y - 200, X - 100, Y - 235, X - 92, Y - 270); c.line_to(X, Y - 345); c.line_to(X + 92, Y - 270); c.curve_to(X + 100, Y - 235, X + 130, Y - 200, X + 170, Y - 190); c.line_to(X + 170, Y); c.fill()
        for sx in (-1, 1):
            c.set_source(g); c.rectangle(X + sx * 170 - 38, Y - 285, 76, 285); c.fill(); c.set_source_rgb(.3, .17, .2); c.move_to(X + sx * 170 - 46, Y - 285); c.line_to(X + sx * 170, Y - 380); c.line_to(X + sx * 170 + 46, Y - 285); c.fill()
            c.set_source_rgb(.85, .82, .72); c.rectangle(X + sx * 170 - 2, Y - 412, 4, 34); c.rectangle(X + sx * 170 - 9, Y - 403, 18, 4); c.fill()
        c.set_source_rgb(.95, .92, .8); c.rectangle(X - 4, Y - 418, 8, 76); c.rectangle(X - 21, Y - 397, 42, 8); c.fill(); c.set_source_rgba(1, 1, 1, .16); [(c.rectangle(X - 208, Y - q, 416, 5), c.fill()) for q in (100, 192)]
        def arch(x, y, w, h):
            q = cairo.LinearGradient(0, y - h, 0, y); q.add_color_stop_rgb(0, 1, .9, .58); q.add_color_stop_rgb(1, .96, .62, .26); c.set_source(q); c.move_to(x - w / 2, y); c.line_to(x - w / 2, y - h + w / 2); c.arc(x, y - h + w / 2, w / 2, math.pi, 0); c.line_to(x + w / 2, y); c.fill()
        self.win = [(X, Y - 50, 1.4), (X - 100, Y - 50, .8), (X + 100, Y - 50, .8), (X, Y - 228, .9), (X - 170, Y - 225, .6), (X + 170, Y - 225, .6)]
        arch(X, Y, 66, 96); [arch(X + q, Y - 22, 34, 62) for q in (-100, 100)]; [arch(X + q, Y - 200, 26, 52) for q in (-170, 170)]; c.set_source_rgb(1, .86, .5); c.arc(X, Y - 235, 28, 0, 7); c.fill(); c.set_source_rgb(.3, .2, .3); c.set_line_width(3)
        for q in range(4): c.move_to(X - 28 * math.cos(q * .785), Y - 235 - 28 * math.sin(q * .785)); c.line_to(X + 28 * math.cos(q * .785), Y - 235 + 28 * math.sin(q * .785)); c.stroke()
        q = cairo.LinearGradient(0, Y, 0, BH); q.add_color_stop_rgba(0, .95, .7, .4, .34); q.add_color_stop_rgba(1, .5, .4, .4, .05); c.set_source(q); c.move_to(X - 33, Y); c.line_to(X + 33, Y); c.curve_to(X + 60, 860, X - 60, 940, X + 150, BH); c.line_to(X - 170, BH); c.curve_to(X - 210, 940, X - 60, 860, X - 33, Y); c.fill()
        m = arr(s); over(self.b, m, 0, 0); self.mask = skymask(m); self.cl = cloud_strip(300, 12, (125, 115, 165), .5); self.p1 = palm(700, .1, (.012, .02, .04), 51); self.p2 = palm(560, -.1, (.016, .028, .05), 52); self.p3 = palm(800, -.08, (.01, .018, .035), 53); self.g = glow_patch(130, (205, 130, 55), 2.2)
        r = random.Random(9); self.fl = [(r.uniform(300, 1750), r.uniform(880, 1100), r.uniform(0, 6), r.uniform(.25, .6)) for _ in range(20)]
    def draw(self, t):
        f = self.b.copy(); self.twinkle(f, t); self.clouds(f, t, 110, 8)
        for i, (x, y, k) in enumerate(self.win): add(f, self.g, x, y, (.4 + .05 * math.sin(t * 1.3 + i)) * k)
        sway(f, self.p2, 520, 985, t, .5, 1); sway(f, self.p1, 200, 1140, t, .45); sway(f, self.p3, 1830, 1150, t, .45, 2)
        for x, y, p, w in self.fl: add(f, FLY, x + 60 * math.sin(t * w + p), y + 24 * math.sin(t * w * 1.7 + p), max(0, math.sin(t * 1.1 + p * 3)) ** 2)
        return f

class Lake(Scene):
    seed = 23; stars_to = 600; nstars = 300
    def build(self):
        self.b = sky([(0, (6, 9, 32)), (.35, (24, 28, 78)), (.58, (84, 66, 122)), (.64, (150, 104, 128)), (1, (130, 95, 120))]); self.top = 700; r = np.random.default_rng(6)
        band = np.zeros((BH // 4, BW // 4), np.float32); yy, xx = np.mgrid[0:BH // 4, 0:BW // 4]; d = (yy - 100 + (xx - 250) * .32) / 38.; band = np.exp(-d * d) * (.6 + .4 * cv2.resize(r.random((12, 22)).astype(np.float32), (BW // 4, BH // 4), interpolation=cv2.INTER_CUBIC))
        self.b = cv2.add(self.b, (cv2.resize(band.astype(np.float32), (BW, BH))[..., None] * np.array((38, 38, 62)) * np.linspace(1, 0, BH)[:, None, None]).astype(np.uint8)); s, c = surf()
        hills(c, 640, 70, 61, (.26, .2, .36), self.top, (.3, .22, .36)); hills(c, 672, 42, 64, (.14, .12, .25), self.top, (.17, .14, .27)); c.move_to(1180, self.top); c.curve_to(1330, 640, 1430, 560, 1500, 560); c.curve_to(1590, 560, 1720, 650, BW, 668); c.line_to(BW, self.top); c.close_path(); c.set_source_rgb(.06, .06, .14); c.fill()
        c.rectangle(1494, 430, 13, 134); c.rectangle(1455, 466, 91, 12); c.fill(); m = arr(s); add(self.b, glow_patch(230, (110, 82, 72), 2.2), 1500, 480); over(self.b, m, 0, 0); self.mask = skymask(m); self.mask[self.top - 2:] = 0; self.w = reflect(self.b, self.top, .7)
        self.cl = cloud_strip(260, 19, (120, 85, 125), .4); s, c = surf(BW, 260); g = random.Random(2)
        for i in range(330):
            x = g.uniform(-20, BW + 20); e = abs(x / BW - .5) * 2; h = g.uniform(30, 70) + 150 * e ** 2.2; b = g.uniform(-25, 25); c.set_source_rgb(.02, .025, .06); c.move_to(x - 3, 260); c.curve_to(x - 1, 260 - h * .5, x + b * .5, 260 - h * .8, x + b, 260 - h); c.curve_to(x + b * .5 + 3, 260 - h * .7, x + 4, 260 - h * .4, x + 4, 260); c.fill()
        self.gr = arr(s)
    def draw(self, t):
        f = self.b.copy(); self.twinkle(f, t); self.clouds(f, t, 330, 6); water(self.w, self.top, t * .8, f, 6)
        q = (t % 31) - 9                                     # a rare shooting star
        if 0 < q < 1.1:
            x, y = 500 + 620 * q, 110 + 190 * q
            for i in range(26): add(f, STAR, x - i * 9, y - i * 2.8, (1 - i / 26) * math.sin(math.pi * q / 1.1))
        over(f, self.gr, int(6 * math.sin(t * .5)), BH - 245); return f

class Candle(Scene):
    seed = 31; stars_to = 700; nstars = 90
    def build(self):
        self.b = sky([(0, (10, 14, 44)), (.5, (30, 42, 94)), (.8, (66, 76, 128)), (1, (60, 70, 110))]); self.moon(self.b, 1290, 215, 50); s, c = surf(); hills(c, 640, 40, 71, (.1, .13, .26)); hills(c, 700, 30, 72, (.05, .08, .16))
        g = cairo.LinearGradient(0, 0, BW, 0)
        for p, k in ((0, .055), (.33, .16), (.5, .12), (1, .05)): g.add_color_stop_rgb(p, k * 1.25, k * .8, k * .75)
        L, R, T, B = 760, 1560, 70, 790; c.set_fill_rule(cairo.FILL_RULE_EVEN_ODD); c.rectangle(0, 0, BW, BH); c.rectangle(L, T, R - L, B - T); c.set_source(g); c.fill(); c.set_fill_rule(cairo.FILL_RULE_WINDING)
        def wood(x, y, w, h):
            q = cairo.LinearGradient(x, 0, x + w, 0); q.add_color_stop_rgb(0, .3, .17, .1); q.add_color_stop_rgb(1, .17, .09, .06); c.set_source(q); c.rectangle(x, y, w, h); c.fill()
        wood(L - 30, T - 30, R - L + 60, 30); wood(L - 30, T, 30, B - T); wood(R, T, 30, B - T); wood((L + R) / 2 - 9, T, 18, B - T); wood(L, 390, R - L, 16)
        q = cairo.LinearGradient(0, 0, BW, 0); [q.add_color_stop_rgb(p, *k) for p, k in ((0, (.2, .1, .05)), (.3, (.52, .3, .15)), (.6, (.33, .18, .09)), (1, (.13, .07, .04)))]; c.set_source(q); c.rectangle(0, 830, BW, BH); c.fill(); q = cairo.LinearGradient(0, 790, 0, 838); q.add_color_stop_rgb(0, .42, .25, .13); q.add_color_stop_rgb(1, .2, .11, .06); c.set_source(q); c.rectangle(L - 60, 788, R - L + 120, 44); c.fill()
        c.set_source_rgba(.08, .03, .01, .3); c.set_line_width(2); r = random.Random(4)
        for i in range(16): y = 850 + i * 17; c.move_to(0, y); c.curve_to(600, y + r.uniform(-9, 9), 1300, y + r.uniform(-9, 9), BW, y + r.uniform(-6, 6)); c.stroke()
        c.set_source_rgba(0, 0, 0, .35); c.save(); c.translate(1130, 1012); c.scale(1, .13); c.arc(0, 0, 430, 0, 7); c.restore(); c.fill()   # open Bible
        c.set_source_rgb(.16, .05, .06); c.move_to(735, 985); c.line_to(830, 868); c.line_to(1430, 868); c.line_to(1525, 985); c.line_to(1520, 1003); c.line_to(740, 1003); c.fill()
        for sx in (-1, 1):
            q = cairo.LinearGradient(1130, 0, 1130 + sx * 370, 0); [q.add_color_stop_rgb(p, *k) for p, k in ((0, (.6, .5, .36)), (.18, (.95, .87, .7)), (1, (.84, .74, .56) if sx < 0 else (.68, .6, .47)))]
            c.set_source(q); c.move_to(1130, 880); c.curve_to(1130 + sx * 90, 846, 1130 + sx * 210, 852, 1130 + sx * 290, 866); c.line_to(1130 + sx * 372, 976); c.curve_to(1130 + sx * 260, 958, 1130 + sx * 110, 954, 1130, 992); c.fill(); c.set_source_rgba(.28, .2, .14, .5); c.set_line_width(2.6)
            for i in range(9):
                u = (i + 1.2) / 10.5; a = 1130 + sx * (34 + 8 * u); b = 1130 + sx * (268 + 78 * u); y = 874 + 100 * u; c.move_to(a, y - 2); c.curve_to(a + sx * 70, y - 20, b - sx * 100, y - 16, b - (sx * 60 if i in (3, 8) else 0), y - 7); c.stroke()
        c.set_source_rgb(.62, .1, .12); c.move_to(1124, 884); c.line_to(1137, 884); c.line_to(1143, 1040); c.line_to(1133, 1028); c.line_to(1122, 1040); c.fill()
        c.set_source_rgba(0, 0, 0, .4); c.save(); c.translate(520, 1006); c.scale(1, .16); c.arc(0, 0, 135, 0, 7); c.restore(); c.fill(); q = cairo.LinearGradient(410, 0, 630, 0); [q.add_color_stop_rgb(p, *k) for p, k in ((0, (.4, .27, .1)), (.4, (.95, .75, .36)), (1, (.32, .2, .07)))]; c.set_source(q); c.save(); c.translate(520, 990); c.scale(1, .2); c.arc(0, 0, 112, 0, 7); c.restore(); c.fill(); c.rectangle(478, 955, 84, 32); c.fill()
        q = cairo.LinearGradient(486, 0, 554, 0); [q.add_color_stop_rgb(p, *k) for p, k in ((0, (.75, .62, .45)), (.4, (1, .95, .8)), (1, (.7, .56, .4)))]; c.set_source(q); c.move_to(486, 960); c.line_to(486, 712); c.curve_to(500, 722, 540, 700, 554, 714); c.line_to(554, 960); c.fill(); c.set_source_rgb(.12, .07, .05); c.set_line_width(4); c.move_to(520, 712); c.curve_to(519, 700, 522, 692, 521, 684); c.stroke()
        m = arr(s); over(self.b, m, 0, 0); self.mask = skymask(m); self.cl = cloud_strip(260, 25, (95, 105, 150), .5); self.g1 = glow_patch(560, (150, 84, 30), 2.1); self.g2 = glow_patch(120, (255, 190, 95), 2)
    def draw(self, t):
        f = self.b.copy(); self.twinkle(f, t); self.clouds(f, t, 110, 6); k = 1 + .06 * math.sin(t * 4.1) + .04 * math.sin(t * 9.7 + 1) + .03 * math.sin(t * 17); add(f, self.g1, 520, 650, .62 * k); add(f, self.g2, 520, 640, .7 * k)
        s, c = surf(120, 190); b = 5 * math.sin(t * 2.3) + 3 * math.sin(t * 5.9); h = 122 * k; c.translate(60, 170)
        for w, q, col in ((26, 1, (1, .62, .18, .92)), (17, .74, (1, .87, .45, .95)), (9, .42, (1, .98, .86, 1))):
            c.move_to(0, 0); c.curve_to(-w * 1.25, -h * q * .18, -w * .8, -h * q * .55, b * q, -h * q); c.curve_to(w * .8, -h * q * .55, w * 1.25, -h * q * .18, 0, 0); c.set_source_rgba(*col); c.fill()
        over(f, cv2.GaussianBlur(arr(s), (5, 5), 1.2), 460, 532); return f

CLS = {"backwater": Backwater, "candle": Candle, "village": Village, "church": Church, "lake": Lake}; _made = {}
def frame(name, t, drift=0.):
    """drift 0..1 = progress through the section, a very slow camera move."""
    if name not in _made: _made[name] = CLS[name]()
    f = _made[name].draw(t); z = W / BW + (1 - W / BW) * drift; mx, my = (BW * z - W) / 2, (BH * z - H) / 2
    return cv2.warpAffine(f, np.float32([[z, 0, -mx], [0, z, -my]]), (W, H), flags=cv2.INTER_LINEAR)
