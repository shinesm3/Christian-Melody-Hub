"""Animated 2D cartoon sample: ഉണ്ണിയേശു ജനിച്ച കഥ (kids Bible story). Characters move (walk, fly, bob, talk)."""
import math, subprocess, sys, wave
import numpy as np
import cairocffi as cairo
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
from pathlib import Path
FONT = str(Path(__file__).resolve().parent / "assets" / "fonts" / "CMHMalayalamFull-Bold.ttf")
OUT = sys.argv[1] if len(sys.argv) > 1 else "nativity_anim.mp4"
S = 1.5  # design units were for 720 wide; scale up to 1080

# (scene, spoken phrases, index of the phrase on which the scene's main action starts)
STORY = [
    (1, ["കൂട്ടുകാരേ, ഇന്ന് ഞാനൊരു കഥ പറയാം. ഉണ്ണിയേശു ജനിച്ച കഥ!",
         "പണ്ട് നസറെത്ത് എന്ന ഗ്രാമത്തിൽ മറിയം എന്നൊരു പെൺകുട്ടി ഉണ്ടായിരുന്നു.",
         "ഒരു ദിവസം ഗബ്രിയേൽ മാലാഖ മറിയത്തിന്റെ അടുത്ത് വന്നു.",
         "മറിയമേ, പേടിക്കേണ്ട! നിനക്കൊരു മകൻ ജനിക്കും. അവന് യേശു എന്ന് പേരിടണം."], 2),
    (2, ["പിന്നീട് മറിയവും ജോസഫും ബേത്‌ലഹേമിലേക്ക് യാത്രയായി.",
         "ദൂരം ഒരുപാട് ഉണ്ടായിരുന്നു. കുഞ്ഞിക്കഴുത മെല്ലെ മെല്ലെ നടന്നു."], 0),
    (3, ["രാത്രിയായി. ജോസഫ് ഒരു വാതിലിൽ മുട്ടി.",
         "ഞങ്ങൾക്ക് ഇവിടെ താമസിക്കാൻ സ്ഥലമുണ്ടോ?",
         "അയ്യോ, ഇവിടെ ഒട്ടും സ്ഥലമില്ലല്ലോ!",
         "ഒടുവിൽ അവർക്ക് ഒരു കാലിത്തൊഴുത്തിൽ ഇടം കിട്ടി."], 2),
    (4, ["ആ രാത്രി വലിയൊരു അത്ഭുതം നടന്നു. ഉണ്ണിയേശു ജനിച്ചു!",
         "മറിയം കുഞ്ഞുവാവയെ തുണിയിൽ പൊതിഞ്ഞ്, പുൽത്തൊട്ടിയിൽ മെല്ലെ കിടത്തി."], 0),
    (5, ["അടുത്തുള്ള വയലിൽ ഇടയന്മാർ ആടുകളെ കാത്തിരിക്കുകയായിരുന്നു.",
         "പെട്ടെന്ന് വലിയൊരു വെളിച്ചം! അതാ, ഒരു മാലാഖ!",
         "പേടിക്കേണ്ട! നിങ്ങൾക്കായി ഒരു രക്ഷകൻ ജനിച്ചിരിക്കുന്നു!"], 1),
    (6, ["അപ്പോൾ ആകാശം നിറയെ മാലാഖമാർ വന്ന് ദൈവത്തെ സ്തുതിച്ചു.",
         "ദൈവത്തിന് മഹത്വം! ഭൂമിയിൽ സമാധാനം!"], 0),
    (7, ["ദൂരെ കിഴക്കുള്ള ജ്ഞാനികൾ ആകാശത്ത് ഒരു പ്രത്യേക നക്ഷത്രം കണ്ടു.",
         "ആ നക്ഷത്രത്തിന്റെ പിന്നാലെ അവർ ഒരുപാട് ദൂരം യാത്ര ചെയ്തു."], 0),
    (8, ["ഒടുവിൽ അവർ ഉണ്ണിയേശുവിനെ കണ്ടു.",
         "പൊന്നും കുന്തുരുക്കവും മീറയും അവർ സമ്മാനമായി നൽകി.",
         "കൂട്ടുകാരേ, യേശു നമ്മളെ എല്ലാവരെയും ഒരുപാട് സ്നേഹിക്കുന്നു.",
         "എല്ലാവർക്കും ക്രിസ്മസ് ആശംസകൾ!"], 0),
]
LEAD, GAP, TAIL = 0.6, 0.5, 0.9     # pause before, between and after the phrases of a scene

def set_voice(lengths):
    """lengths[scene][phrase] = seconds of speech. Builds the whole timeline from the voice."""
    global TIMES, DURS, STARTS, DUR
    TIMES, DURS = [], []
    for row in lengths:
        t, times = LEAD, []
        for d in row:
            times.append((t, t + d)); t += d + GAP
        TIMES.append(times); DURS.append(t - GAP + TAIL)
    STARTS = np.cumsum([0] + DURS); DUR = float(STARTS[-1])

set_voice([[len(x) / 11 for x in ph] for _, ph, _ in STORY])   # estimate, replaced by the real voice

def rgb(h): return tuple(int(h[i:i+2], 16) / 255 for i in (1, 3, 5))
def ease(t): t = max(0, min(1, t)); return 0.5 - 0.5 * math.cos(math.pi * t)
SKIN = rgb("#E0A97E")

# ---------- environment ----------
def night_sky(ctx, t, top="#0E1A45", bottom="#3B3F8F", stars=60):
    g = cairo.LinearGradient(0, 0, 0, 1000)
    g.add_color_stop_rgb(0, *rgb(top)); g.add_color_stop_rgb(1, *rgb(bottom))
    ctx.set_source(g); ctx.paint()
    rnd = np.random.default_rng(1)
    for i in range(stars):
        x, y = rnd.uniform(0, 720), rnd.uniform(0, 700)
        a = 0.5 + 0.5 * math.sin(t * 3 + i)
        ctx.set_source_rgba(1, 1, 0.9, a); ctx.arc(x, y, rnd.uniform(1, 2.6), 0, 6.3); ctx.fill()

def sunset_sky(ctx):
    g = cairo.LinearGradient(0, 0, 0, 1000)
    g.add_color_stop_rgb(0, *rgb("#FF9A5A")); g.add_color_stop_rgb(0.6, *rgb("#FFD27A")); g.add_color_stop_rgb(1, *rgb("#FFE9B0"))
    ctx.set_source(g); ctx.paint()
    ctx.set_source_rgba(1, 0.95, 0.7, 0.9); ctx.arc(520, 640, 70, 0, 6.3); ctx.fill()

def hills(ctx, col, y, amp, off, freq=0.008):
    ctx.move_to(0, 1280); ctx.line_to(0, y)
    for x in range(0, 730, 10):
        ctx.line_to(x, y - amp * math.sin((x + off) * freq) - amp * 0.4 * math.sin((x + off) * freq * 2.3))
    ctx.line_to(720, 1280); ctx.close_path(); ctx.set_source_rgb(*col); ctx.fill()

def big_star(ctx, x, y, r, t, glow=1.0):
    g = cairo.RadialGradient(x, y, 0, x, y, r * 4)
    g.add_color_stop_rgba(0, 1, 0.95, 0.6, 0.6 * glow); g.add_color_stop_rgba(1, 1, 0.95, 0.6, 0)
    ctx.set_source(g); ctx.arc(x, y, r * 4, 0, 6.3); ctx.fill()
    rr = r * (1 + 0.08 * math.sin(t * 6))
    ctx.move_to(x, y - rr * 1.6)
    for i in range(1, 16):
        a = -math.pi / 2 + i * math.pi / 8; k = rr * (1.6 if i % 4 == 0 else (0.9 if i % 2 == 0 else 0.4))
        ctx.line_to(x + k * math.cos(a), y + k * math.sin(a))
    ctx.close_path(); ctx.set_source_rgb(1, 0.97, 0.75); ctx.fill()

def house(ctx, x, y, w, h, col="#E8D3A8", door=True, lit=True):
    ctx.set_source_rgb(*rgb(col)); ctx.rectangle(x, y, w, h); ctx.fill()
    ctx.set_source_rgb(*rgb("#C9AE7E")); ctx.rectangle(x - 6, y - 14, w + 12, 16); ctx.fill()
    if lit:
        ctx.set_source_rgb(*rgb("#FFD86B")); ctx.rectangle(x + w * 0.15, y + h * 0.25, w * 0.2, h * 0.2); ctx.fill()
    if door:
        ctx.set_source_rgb(*rgb("#7A4E2D")); ctx.rectangle(x + w * 0.55, y + h * 0.45, w * 0.25, h * 0.55); ctx.fill()

def stable(ctx, t):
    ctx.set_source_rgb(*rgb("#6B4423")); ctx.move_to(90, 640); ctx.line_to(360, 470); ctx.line_to(630, 640); ctx.close_path(); ctx.fill()
    ctx.set_source_rgb(*rgb("#8B5A2B")); ctx.rectangle(120, 640, 480, 420); ctx.fill()
    ctx.set_source_rgb(*rgb("#5A3A1E"))
    for x in (120, 590): ctx.rectangle(x, 640, 14, 420); ctx.fill()
    ctx.set_source_rgb(*rgb("#E8C26A")); ctx.rectangle(0, 1040, 720, 240); ctx.fill()  # straw floor
    # light beam from the star
    g = cairo.LinearGradient(360, 300, 360, 1000)
    g.add_color_stop_rgba(0, 1, 0.95, 0.6, 0.35 + 0.1 * math.sin(t * 3)); g.add_color_stop_rgba(1, 1, 0.95, 0.6, 0)
    ctx.set_source(g); ctx.move_to(330, 300); ctx.line_to(390, 300); ctx.line_to(480, 1000); ctx.line_to(240, 1000); ctx.close_path(); ctx.fill()

def manger(ctx, x, y, t, baby=True):
    ctx.set_source_rgb(*rgb("#7A4E2D")); ctx.move_to(x - 70, y - 30); ctx.line_to(x + 70, y - 30); ctx.line_to(x + 50, y + 20); ctx.line_to(x - 50, y + 20); ctx.close_path(); ctx.fill()
    ctx.set_line_width(8); ctx.move_to(x - 45, y + 20); ctx.line_to(x - 60, y + 60); ctx.move_to(x + 45, y + 20); ctx.line_to(x + 60, y + 60); ctx.stroke()
    ctx.set_source_rgb(*rgb("#F2D27A")); ctx.rectangle(x - 66, y - 40, 132, 14); ctx.fill()
    if baby:
        g = cairo.RadialGradient(x, y - 50, 0, x, y - 50, 70)
        g.add_color_stop_rgba(0, 1, 0.95, 0.6, 0.7); g.add_color_stop_rgba(1, 1, 0.95, 0.6, 0)
        ctx.set_source(g); ctx.arc(x, y - 50, 70, 0, 6.3); ctx.fill()
        ctx.set_source_rgb(0.98, 0.97, 0.92); ctx.save(); ctx.translate(x, y - 48); ctx.scale(1.6, 0.8); ctx.arc(0, 0, 24, 0, 6.3); ctx.restore(); ctx.fill()
        ctx.set_source_rgb(*SKIN); ctx.arc(x - 30, y - 56, 15, 0, 6.3); ctx.fill()
        ctx.set_source_rgb(0.1, 0.1, 0.1); ctx.set_line_width(2)
        blink = (t % 2.6) < 0.15
        for ex in (-35, -25):
            ctx.arc(x + ex, y - 58, 2.5 if not blink else 0.5, 0, 6.3); ctx.fill()
        ctx.set_source_rgba(1, 0.9, 0.4, 0.9); ctx.set_line_width(3); ctx.arc(x - 30, y - 60, 22, 0, 6.3); ctx.stroke()  # halo

# ---------- characters ----------
def person(ctx, x, y, s, robe, kind, t, walk=0.0, talk=False, look=0.0, surprise=0.0, kneel=False,
           arm=0.3, wave=False, flip=False, extra=None):
    ctx.save(); ctx.translate(x, y); ctx.scale(-s if flip else s, s)
    bob = abs(math.sin(walk * math.pi * 2)) * 6
    ctx.translate(0, -bob)
    if not kneel:
        sw = math.sin(walk * math.pi * 2) * 0.4
        ctx.set_line_width(14); ctx.set_line_cap(cairo.LINE_CAP_ROUND); ctx.set_source_rgb(*rgb("#5D4037"))
        for side, ph in ((-12, sw), (12, -sw)):
            ctx.move_to(side, 70); ctx.line_to(side + 50 * math.sin(ph), 70 + 45 * math.cos(ph)); ctx.stroke()
    body_bottom = 70 if not kneel else 40
    ctx.set_source_rgb(*robe)
    ctx.move_to(-46, body_bottom); ctx.curve_to(-50, -10, -36, -60, 0, -62); ctx.curve_to(36, -60, 50, -10, 46, body_bottom); ctx.close_path(); ctx.fill()
    if kind == "wise":
        ctx.set_source_rgb(*rgb("#F2C14E")); ctx.set_line_width(6); ctx.move_to(-44, 30); ctx.line_to(44, 30); ctx.stroke()
    # arms
    ctx.set_source_rgb(*robe); ctx.set_line_width(16); ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    a = arm + (0.6 * math.sin(t * 8) if wave else 0) + (0.4 * math.sin(walk * math.pi * 2) if walk else 0)
    ctx.move_to(-36, -40); ctx.line_to(-36 - 55 * math.sin(0.3), -40 + 55 * math.cos(0.3)); ctx.stroke()
    ctx.move_to(36, -40); ctx.line_to(36 + 60 * math.sin(a), -40 + 60 * math.cos(a) * (1 if a < 1.6 else -1)); ctx.stroke()
    if extra == "gift":
        ctx.set_source_rgb(*rgb("#F2C14E")); ctx.rectangle(30 + 60 * math.sin(a) - 14, -40 + 60 * math.cos(a) - 14, 28, 24); ctx.fill()
        ctx.set_source_rgb(*rgb("#C62828")); ctx.rectangle(30 + 60 * math.sin(a) - 3, -40 + 60 * math.cos(a) - 14, 6, 24); ctx.fill()
    if extra == "staff":
        ctx.set_source_rgb(*rgb("#6D4C41")); ctx.set_line_width(7)
        hx, hy = 36 + 60 * math.sin(a), -40 + 60 * math.cos(a)
        ctx.move_to(hx, hy + 80); ctx.line_to(hx, hy - 90); ctx.arc_negative(hx - 16, hy - 90, 16, 0, math.pi); ctx.stroke()
    # head
    ctx.translate(0, -108)
    ctx.set_source_rgb(*SKIN); ctx.arc(0, 0, 46, 0, 6.3); ctx.fill()
    if kind == "mary":
        ctx.set_source_rgb(*rgb("#4F7FD8")); ctx.arc(0, -6, 52, math.pi * 0.95, math.pi * 2.05); ctx.fill()
        ctx.rectangle(-52, -6, 14, 60); ctx.rectangle(38, -6, 14, 60); ctx.fill()
    elif kind in ("joseph", "shepherd"):
        ctx.set_source_rgb(*rgb("#8D6E63") if kind == "joseph" else rgb("#C8B08A")); ctx.arc(0, -6, 50, math.pi, 2 * math.pi); ctx.fill()
        ctx.set_source_rgb(*rgb("#4E342E")); ctx.arc(0, 18, 34, 0.15, math.pi - 0.15); ctx.fill()  # beard
    elif kind == "wise":
        ctx.set_source_rgb(*rgb("#7B1FA2")); ctx.arc(0, -16, 48, math.pi, 2 * math.pi); ctx.fill()
        ctx.set_source_rgb(*rgb("#F2C14E"))
        ctx.move_to(-30, -50); ctx.line_to(-20, -80); ctx.line_to(-5, -55); ctx.line_to(8, -85); ctx.line_to(20, -55); ctx.line_to(32, -80); ctx.line_to(34, -48); ctx.close_path(); ctx.fill()
        ctx.set_source_rgb(0.95, 0.95, 0.95); ctx.arc(0, 22, 30, 0.1, math.pi - 0.1); ctx.fill()
    elif kind == "inn":
        ctx.set_source_rgb(*rgb("#D84315")); ctx.arc(0, -10, 48, math.pi, 2 * math.pi); ctx.fill()
    blink = (t * 1.0 + x * 0.013) % 3.0 < 0.12
    er = 8 + 5 * surprise
    for ex in (-16, 16):
        ctx.save(); ctx.translate(ex, -4)
        if blink: ctx.scale(1, 0.12)
        ctx.set_source_rgb(1, 1, 1); ctx.arc(0, 0, er, 0, 6.3); ctx.fill()
        ctx.set_source_rgb(0.1, 0.1, 0.1); ctx.arc(look * 4, 1, er * 0.55, 0, 6.3); ctx.fill(); ctx.restore()
    ctx.set_source_rgb(0.5, 0.15, 0.15)
    if surprise > 0.5:
        ctx.arc(0, 22, 8, 0, 6.3); ctx.fill()
    elif talk:
        op = abs(math.sin(t * 14)) * 10 + 2
        ctx.save(); ctx.translate(0, 20); ctx.scale(1, op / 10); ctx.arc(0, 0, 9, 0, 6.3); ctx.restore(); ctx.fill()
    else:
        ctx.set_line_width(3.5); ctx.arc(0, 12, 12, 0.35, math.pi - 0.35); ctx.stroke()
    ctx.restore()

def angel(ctx, x, y, s, t, talk=False, small=False):
    ctx.save(); ctx.translate(x, y); ctx.scale(s, s)
    g = cairo.RadialGradient(0, -40, 0, 0, -40, 170)
    g.add_color_stop_rgba(0, 1, 0.97, 0.75, 0.55); g.add_color_stop_rgba(1, 1, 0.97, 0.75, 0)
    ctx.set_source(g); ctx.arc(0, -40, 170, 0, 6.3); ctx.fill()
    flap = math.sin(t * 9) * 0.35
    for side in (-1, 1):  # wings
        ctx.save(); ctx.translate(side * 20, -50); ctx.rotate(side * (0.4 + flap)); ctx.scale(side, 1)
        ctx.move_to(0, 0); ctx.curve_to(60, -70, 140, -40, 130, 10); ctx.curve_to(100, 0, 60, 30, 0, 20); ctx.close_path()
        ctx.set_source_rgb(1, 1, 1); ctx.fill_preserve(); ctx.set_source_rgb(0.85, 0.88, 0.95); ctx.set_line_width(3); ctx.stroke()
        ctx.restore()
    person(ctx, 0, 0, 1.0, (0.98, 0.98, 1.0), "angel", t, talk=talk, arm=2.4 if not small else 2.0, wave=True)
    ctx.set_source_rgb(1, 0.85, 0.3); ctx.set_line_width(5)
    ctx.save(); ctx.translate(0, -168); ctx.scale(1, 0.3); ctx.arc(0, 0, 34, 0, 6.3); ctx.restore(); ctx.stroke()
    # golden hair
    ctx.set_source_rgb(*rgb("#F5C451")); ctx.arc(0, -116, 47, math.pi, 2 * math.pi); ctx.fill()
    ctx.restore()

def donkey(ctx, x, y, s, t, walk):
    ctx.save(); ctx.translate(x, y); ctx.scale(s, s)
    grey = rgb("#9E9E9E")
    sw = math.sin(walk * math.pi * 2) * 0.35
    ctx.set_source_rgb(*rgb("#757575")); ctx.set_line_width(12); ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    for lx, ph in ((-55, sw), (-35, -sw), (40, -sw), (60, sw)):
        ctx.move_to(lx, 20); ctx.line_to(lx + 30 * math.sin(ph), 85); ctx.stroke()
    ctx.set_source_rgb(*grey); ctx.save(); ctx.scale(1.5, 0.8); ctx.arc(0, 0, 60, 0, 6.3); ctx.restore(); ctx.fill()
    nod = 6 * math.sin(walk * math.pi * 4)
    ctx.save(); ctx.translate(95, -40 + nod)
    ctx.arc(0, 0, 32, 0, 6.3); ctx.fill(); ctx.save(); ctx.translate(26, 14); ctx.scale(1.2, 0.8); ctx.arc(0, 0, 20, 0, 6.3); ctx.restore(); ctx.fill()
    for ex in (-10, 8):
        ctx.save(); ctx.translate(ex, -40); ctx.rotate(-0.2 + ex * 0.03); ctx.scale(0.35, 1); ctx.arc(0, 0, 26, 0, 6.3); ctx.restore(); ctx.fill()
    ctx.set_source_rgb(0.1, 0.1, 0.1); ctx.arc(8, -6, 5, 0, 6.3); ctx.fill()
    ctx.restore()
    ctx.set_source_rgb(*grey); ctx.set_line_width(8); ctx.move_to(-88, -10); ctx.line_to(-108, 20 + 8 * math.sin(t * 6)); ctx.stroke()  # tail
    ctx.restore()

def sheep(ctx, x, y, s, t, ph=0):
    ctx.save(); ctx.translate(x, y + 4 * math.sin(t * 3 + ph)); ctx.scale(s, s)
    ctx.set_source_rgb(0.25, 0.25, 0.25); ctx.set_line_width(8)
    for lx in (-22, -8, 10, 24): ctx.move_to(lx, 20); ctx.line_to(lx, 48); ctx.stroke()
    ctx.set_source_rgb(0.98, 0.98, 0.96)
    for dx, dy in ((-24, 0), (-8, -12), (10, -12), (26, 0), (0, 8), (-14, 8), (16, 8)):
        ctx.arc(dx, dy, 18, 0, 6.3); ctx.fill()
    ctx.set_source_rgb(0.3, 0.3, 0.3); ctx.arc(44, -6, 13, 0, 6.3); ctx.fill()
    ctx.set_source_rgb(1, 1, 1); ctx.arc(48, -9, 3, 0, 6.3); ctx.fill()
    ctx.restore()

def cow_head(ctx, x, y, s, t):
    ctx.save(); ctx.translate(x, y + 5 * math.sin(t * 2)); ctx.scale(s, s)
    ctx.set_source_rgb(*rgb("#A1887F")); ctx.save(); ctx.scale(1, 1.2); ctx.arc(0, 0, 40, 0, 6.3); ctx.restore(); ctx.fill()
    ctx.set_source_rgb(*rgb("#F8BBD0")); ctx.save(); ctx.translate(0, 34); ctx.scale(1.3, 0.8); ctx.arc(0, 0, 24, 0, 6.3); ctx.restore(); ctx.fill()
    ctx.set_source_rgb(0.95, 0.92, 0.8); ctx.set_line_width(7)
    ctx.move_to(-30, -36); ctx.line_to(-48, -60); ctx.move_to(30, -36); ctx.line_to(48, -60); ctx.stroke()
    ctx.set_source_rgb(0.1, 0.1, 0.1)
    for ex in (-15, 15): ctx.arc(ex, -6, 5, 0, 6.3); ctx.fill()
    ctx.restore()

def camel(ctx, x, y, s, t, walk, rider_robe):
    ctx.save(); ctx.translate(x, y); ctx.scale(s, s)
    tan = rgb("#C8A46A"); sw = math.sin(walk * math.pi * 2) * 0.35
    ctx.set_source_rgb(*rgb("#A8844A")); ctx.set_line_width(13); ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    for lx, ph in ((-55, sw), (-35, -sw), (40, -sw), (60, sw)):
        ctx.move_to(lx, 20); ctx.line_to(lx + 30 * math.sin(ph), 120); ctx.stroke()
    ctx.set_source_rgb(*tan); ctx.save(); ctx.scale(1.4, 0.7); ctx.arc(0, 0, 70, 0, 6.3); ctx.restore(); ctx.fill()
    ctx.arc(-10, -40, 40, math.pi, 2 * math.pi); ctx.fill()
    ctx.set_line_width(26); ctx.move_to(85, -10); ctx.curve_to(120, -40, 115, -90, 130, -110); ctx.set_source_rgb(*tan); ctx.stroke()
    ctx.arc(145, -112, 24, 0, 6.3); ctx.fill()
    ctx.set_source_rgb(0.1, 0.1, 0.1); ctx.arc(152, -118, 4, 0, 6.3); ctx.fill()
    ctx.set_source_rgb(*rgb("#C62828")); ctx.rectangle(-60, -50, 90, 18); ctx.fill()
    ctx.restore()
    person(ctx, x - 10 * s, y - 70 * s, 0.8 * s, rider_robe, "wise", t, arm=0.4)

# ---------- captions ----------
_cap = {}
def caption(text):
    if text in _cap: return _cap[text]
    f = ImageFont.truetype(FONT, 56, layout_engine=ImageFont.Layout.RAQM)
    d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    lines, cur = [], ""
    for w in text.split():
        tst = (cur + " " + w).strip()
        if d.textlength(tst, font=f) > W - 140 and cur: lines.append(cur); cur = w
        else: cur = tst
    lines.append(cur)
    lh = 84; hh = lh * len(lines) + 50
    img = Image.new("RGBA", (W, hh), (0, 0, 0, 0)); dd = ImageDraw.Draw(img)
    dd.rounded_rectangle((40, 0, W - 40, hh), 36, fill=(15, 15, 40, 195))
    for i, ln in enumerate(lines):
        tw = dd.textlength(ln, font=f)
        dd.text(((W - tw) / 2, 22 + i * lh), ln, font=f, fill=(255, 255, 255, 255))
    arr = np.asarray(img); _cap[text] = arr; return arr

_title = None
def title_tag():
    global _title
    if _title is None:
        f = ImageFont.truetype(FONT, 50, layout_engine=ImageFont.Layout.RAQM)
        img = Image.new("RGBA", (W, 120), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
        txt = "കുട്ടി ബൈബിൾ കഥകൾ"; tw = d.textlength(txt, font=f)
        d.rounded_rectangle(((W - tw) / 2 - 36, 20, (W + tw) / 2 + 36, 104), 40, fill=(200, 60, 40, 230))
        d.text(((W - tw) / 2, 28), txt, font=f, fill=(255, 240, 200, 255))
        _title = np.asarray(img)
    return _title

def overlay(frame, img, y):
    h = img.shape[0]; a = img[:, :, 3:4].astype(np.uint16)
    reg = frame[y:y + h]
    reg[:] = ((img[:, :, :3].astype(np.uint16) * a + reg.astype(np.uint16) * (255 - a)) // 255).astype(np.uint8)

# ---------- scenes ----------
def scene(ctx, sc, lt, t, d, cue=0.0, speaking=-1):
    p = lt / d; la = max(0.0, lt - cue)
    if sc == 1:
        night_sky(ctx, t); hills(ctx, rgb("#2E4A3A"), 900, 30, 0)
        house(ctx, 60, 720, 260, 260); house(ctx, 470, 760, 220, 220)
        ctx.set_source_rgb(*rgb("#3E5C3A")); ctx.rectangle(0, 980, 720, 300); ctx.fill()
        person(ctx, 250, 1100, 1.05, rgb("#E3F2FD"), "mary", t, look=1, surprise=ease((la - 1.0) / 0.4) * 0.6 if speaking < 3 else 0)
        ay = -260 + 760 * ease(la / 2.2)
        angel(ctx, 500, ay + 10 * math.sin(t * 2), 0.95, t, talk=speaking == 3)
    elif sc == 2:
        sunset_sky(ctx)
        hills(ctx, rgb("#E0A060"), 820, 40, lt * 20); hills(ctx, rgb("#C98A4A"), 930, 30, lt * 60, 0.012)
        ctx.set_source_rgb(*rgb("#D9B27C")); ctx.rectangle(0, 1040, 720, 240); ctx.fill()
        for i in range(6):  # small palms passing by
            px = (i * 260 - lt * 120) % 1000 - 140
            ctx.set_source_rgb(*rgb("#6D4C41")); ctx.rectangle(px, 900, 12, 140); ctx.fill()
            ctx.set_source_rgb(*rgb("#4E7A3A"))
            for k in range(5):
                a = -math.pi / 2 + (k - 2) * 0.55
                ctx.save(); ctx.translate(px + 6, 900); ctx.rotate(a); ctx.scale(1, 0.35); ctx.arc(45, 0, 45, 0, 6.3); ctx.restore(); ctx.fill()
        cx = 120 + 330 * p
        donkey(ctx, cx + 40, 1110, 0.9, t, lt * 1.3)
        person(ctx, cx + 30, 1000, 0.75, rgb("#E3F2FD"), "mary", t, kneel=True, look=1)
        person(ctx, cx + 230, 1120, 0.95, rgb("#8D6E63"), "joseph", t, walk=lt * 1.3, arm=1.2, extra="staff")
    elif sc == 3:
        night_sky(ctx, t, stars=40)
        house(ctx, 40, 600, 640, 450, col="#D9C29A", door=False, lit=True)
        ctx.set_source_rgb(*rgb("#7A4E2D")); ctx.rectangle(400, 780, 160, 270); ctx.fill()
        open_ = ease(la / 0.6)
        ctx.set_source_rgb(*rgb("#FFE08A")); ctx.rectangle(400, 780, 160 * open_, 270); ctx.fill()
        ctx.set_source_rgb(*rgb("#3E5C3A")); ctx.rectangle(0, 1050, 720, 230); ctx.fill()
        if open_ > 0.5:
            person(ctx, 480, 1040, 0.85, rgb("#FFAB91"), "inn", t, talk=speaking == 2, look=-1,
                   arm=(2.6 if speaking == 3 else 0.3))
        knock = 1.9 + 0.5 * math.sin(t * 16) if speaking == 0 else 0.4
        person(ctx, 240, 1110, 1.0, rgb("#8D6E63"), "joseph", t, look=1, arm=knock, talk=speaking == 1)
        person(ctx, 110, 1120, 0.95, rgb("#E3F2FD"), "mary", t, look=1)
    elif sc == 4:
        night_sky(ctx, t, stars=30); big_star(ctx, 360, 300, 22, t)
        stable(ctx, t)
        cow_head(ctx, 190, 820, 1.0, t); sheep(ctx, 560, 1000, 1.0, t)
        manger(ctx, 360, 1000, t)
        person(ctx, 200, 1080, 0.95, rgb("#E3F2FD"), "mary", t, kneel=True, look=1, talk=False)
        person(ctx, 530, 1080, 1.0, rgb("#8D6E63"), "joseph", t, kneel=True, look=-1)
    elif sc == 5:
        night_sky(ctx, t)
        hills(ctx, rgb("#24452F"), 960, 40, 50); ctx.set_source_rgb(*rgb("#2F5A3B")); ctx.rectangle(0, 1080, 720, 200); ctx.fill()
        ctx.set_source_rgb(*rgb("#FF8F00")); ctx.arc(360, 1110, 18 + 4 * math.sin(t * 12), 0, 6.3); ctx.fill()  # campfire
        for i, (sx, sy) in enumerate(((120, 1100), (220, 1150), (560, 1120), (630, 1160), (470, 1170))):
            sheep(ctx, sx, sy, 0.8, t, i)
        sur = ease(la / 0.4) if speaking != 2 else 0
        person(ctx, 250, 1080, 0.9, rgb("#A1887F"), "shepherd", t, look=0.5, surprise=sur, extra="staff")
        person(ctx, 470, 1070, 0.85, rgb("#8D9E70"), "shepherd", t, look=-0.5, surprise=sur)
        angel(ctx, 360, -260 + 770 * ease(la / 1.4) + 8 * math.sin(t * 2), 1.0, t, talk=speaking == 2)
    elif sc == 6:
        night_sky(ctx, t, "#1A237E", "#5C6BC0", 90)
        for i in range(9):
            a = t * 0.6 + i * 2 * math.pi / 9
            ax = 360 + 250 * math.cos(a); ay = 560 + 260 * math.sin(a) * 0.8
            angel(ctx, ax, ay, 0.42, t + i, talk=True, small=True)
        angel(ctx, 360, 640 + 10 * math.sin(t * 2), 0.75, t, talk=True)
        rnd = np.random.default_rng(5)
        for i in range(50):
            x0, sp = rnd.uniform(0, 720), rnd.uniform(40, 120); y = (rnd.uniform(0, 1280) + lt * sp) % 1280
            ctx.set_source_rgba(1, 0.92, 0.5, 0.8); ctx.arc(x0, y, 3, 0, 6.3); ctx.fill()
        hills(ctx, rgb("#1B2A49"), 1120, 25, 0)
    elif sc == 7:
        night_sky(ctx, t, "#0D1442", "#4A3B7A")
        big_star(ctx, 520 + 40 * p, 400, 28, t)
        hills(ctx, rgb("#B98A50"), 980, 35, lt * 25)
        ctx.set_source_rgb(*rgb("#D4A866")); ctx.rectangle(0, 1080, 720, 200); ctx.fill()
        for i, robe in enumerate((rgb("#7B1FA2"), rgb("#00897B"), rgb("#C62828"))):
            cx = -80 + 260 * p + i * 210
            camel(ctx, cx, 1020 + 6 * math.sin(lt * 4 + i), 0.75, t, lt * 1.1 + i * 0.3, robe)
    elif sc == 8:
        night_sky(ctx, t, stars=30); big_star(ctx, 360, 280, 22, t)
        stable(ctx, t)
        manger(ctx, 360, 1000, t)
        person(ctx, 210, 1080, 0.95, rgb("#E3F2FD"), "mary", t, kneel=True, look=1)
        for i, (robe, gx) in enumerate(((rgb("#7B1FA2"), 440), (rgb("#00897B"), 520), (rgb("#C62828"), 600))):
            step = ease((lt - i * 0.6) / 1.2)
            person(ctx, gx + 120 * (1 - step), 1090, 0.8, robe, "wise", t, kneel=step > 0.95, look=-1,
                   arm=1.5, extra="gift", flip=False)
        if lt > d - 2.2:
            ctx.set_source_rgba(1, 0.95, 0.7, 0.35 * ease((lt - (d - 2.2)) / 0.8)); ctx.paint()

def frame_at(t):
    i = int(np.searchsorted(STARTS, t, side="right") - 1); i = min(i, len(STORY) - 1)
    sc, phrases, cue_i = STORY[i]; d = DURS[i]; lt = t - STARTS[i]; times = TIMES[i]
    speaking = next((k for k, (x, y) in enumerate(times) if x <= lt < y), -1)
    shown = max([k for k, (x, _) in enumerate(times) if x - 0.15 <= lt], default=0)
    text = phrases[shown]; cue = times[cue_i][0] if cue_i else 0.0
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H); ctx = cairo.Context(surf)
    ctx.scale(S, S)
    scene(ctx, sc, lt, t, d, cue, speaking)
    surf.flush()
    fr = np.frombuffer(surf.get_data(), np.uint8).reshape(H, W, 4)[:, :, [2, 1, 0]].copy()
    fade = min(1.0, lt / 0.35, (d - lt) / 0.35) 
    if fade < 1: fr = (fr.astype(np.uint16) * int(255 * max(0, fade)) // 255).astype(np.uint8)
    overlay(fr, title_tag(), 60)
    cap = caption(text); overlay(fr, cap, 190)
    return fr

# ---------- music: Silent Night (1818, public domain), soft bells ----------
def music(path):
    sr = 44100
    f = {"C": 261.6, "D": 293.7, "E": 329.6, "F": 349.2, "G": 392.0, "A": 440.0, "B": 493.9,
         "c": 523.3, "d": 587.3, "e": 659.3, "f": 698.5}
    tune = ("G1.5 A.5 G1 E3 G1.5 A.5 G1 E3 d2 d1 B3 c2 c1 G3 A2 A1 c1.5 B.5 A1 G1.5 A.5 G1 E3 "
            "A2 A1 c1.5 B.5 A1 G1.5 A.5 G1 E3 d2 d1 f1.5 d.5 B1 c3 e3 c1 G1 E1 G1.5 F.5 D1 C6")
    beat = 0.42; parts = []
    for tok in tune.split():
        n, dd = tok[0], float(tok[1:]); L = int(sr * beat * dd); tt = np.arange(L) / sr
        fr = f[n] * 2
        parts.append((np.sin(2 * np.pi * fr * tt) + 0.35 * np.sin(4 * np.pi * fr * tt) + 0.15 * np.sin(6 * np.pi * fr * tt)) * np.exp(-tt * 2.2))
    m = np.concatenate(parts); m = np.tile(m, int(DUR * sr / len(m)) + 1)[: int(DUR * sr)]
    fade = np.ones_like(m); n = int(sr * 2); fade[-n:] = np.linspace(1, 0, n); m *= fade
    m = (m / np.abs(m).max() * 0.22 * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(m.tobytes())

if __name__ == "__main__":
    music("/tmp/nat_music.wav")
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                          "-i", "-", "-i", "/tmp/nat_music.wav", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
                          "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", OUT], stdin=subprocess.PIPE)
    for k in range(int(DUR * FPS)):
        p.stdin.write(frame_at(k / FPS).tobytes())
    p.stdin.close(); p.wait(); print("done", OUT, DUR)
