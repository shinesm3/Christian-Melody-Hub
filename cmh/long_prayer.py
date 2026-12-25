"""Long (about 10 minutes) Malayalam night prayer in the cloned voice. Renders a file only; it has no upload code.

  python -u cmh/long_prayer.py              # full video, needs the IndicF5 voice secrets
  python -u cmh/long_prayer.py --fake 40    # quick look with silent stand-in voice, first 40 seconds
"""
import argparse, math, os, subprocess, sys
from pathlib import Path
import cv2, numpy as np, soundfile as sf
from PIL import Image, ImageDraw, ImageFont
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import night_scenes as ns
from long_prayer_text import SECTIONS
W, H, FPS, SR = 1920, 1080, 30, 24000
WORK = Path("work_long_prayer"); (WORK / "voice").mkdir(parents=True, exist_ok=True)
INTRO, PAUSE, GAP, OUTRO, FADE = 5.0, 4.0, 7.0, 9.0, 1.6
SPEED = float(os.getenv("PRAYER_VOICE_SPEED", "0.72"))
FONT = str(HERE / "assets/fonts/CMHMalayalamFull-Bold.ttf")

def letters(s): return sum("\u0d05" <= c <= "\u0d39" or "\u0d7a" <= c <= "\u0d7f" for c in s)
def voices():
    import inspect, weekly_content as wc
    v = wc.Voice(); g = inspect.unwrap(type(v.model).forward).__globals__; inner = g["infer_process"]
    g["infer_process"] = lambda *a, **k: inner(*a, **{**k, "speed": SPEED})
    out = []
    for i, (_, _, lines) in enumerate(SECTIONS):
        row = []
        for j, text in enumerate(lines):
            best = None
            for attempt in range(2):
                a = np.asarray(v.model(text, ref_audio_path=str(v.ref), ref_text=v.ref_text))
                a = (a.astype(np.float32) / 32768 if a.dtype == np.int16 else a.astype(np.float32)).flatten()
                loud = np.where(np.abs(a) > .02 * np.abs(a).max())[0]; a = a[max(0, loud[0] - 1200): loud[-1] + 3000]
                rate = letters(text) / (len(a) / SR)
                if best is None or abs(rate - 7.3) < abs(best[1] - 7.3): best = (a, rate)
                if 4.5 < rate < 10.5: break
                print(f"  {i+1}.{j+1} unusual pace {rate:.1f} letters/s, trying again", flush=True)
            a, rate = best; a = a * min(.09 / (np.sqrt(np.mean(a ** 2)) + 1e-9), .95 / np.abs(a).max())
            n = 480; a[:n] *= np.linspace(0, 1, n); a[-n:] *= np.linspace(1, 0, n)
            sf.write(str(WORK / "voice" / f"{i+1:02d}_{j+1:02d}.wav"), a, SR); row.append(a)
            print(f"voice {i+1}.{j+1}: {len(a)/SR:.1f}s {rate:.1f} letters/s", flush=True)
        out.append(row)
    return out

def music(seconds):
    """Soft original pad with a few gentle bell notes; loops every 64 s without a seam."""
    n = 64 * SR; t = np.arange(n) / SR; m = np.zeros(n, np.float32); chords = [(130.8, 196, 261.6, 329.6), (110, 164.8, 261.6, 329.6), (87.3, 174.6, 220, 261.6), (98, 196, 246.9, 293.7)] * 2
    for i, ch in enumerate(chords):
        d = (t - i * 8 + 32) % 64 - 32; env = np.clip((d + 2.5) / 5, 0, 1) * np.clip((10.5 - d) / 5, 0, 1); env = env * env * (3 - 2 * env)
        for f in ch:
            f = round(f * 64) / 64
            for k, a in ((1, 1), (2, .22), (3, .07)): m += (env * a * (180 / f) ** .5 * (np.sin(2 * np.pi * f * k * t) + .6 * np.sin(2 * np.pi * (f * k + 1 / 8) * t))).astype(np.float32) * .05
        for q, f in ((1.5, ch[3] * 2), (4.0, ch[2] * 2), (6.2, ch[1] * 2)):
            u = (t - i * 8 - q) % 64; m += (np.exp(-u * 1.1) * np.clip(u * 60, 0, 1) * (np.sin(2 * np.pi * f * u) + .25 * np.sin(4 * np.pi * f * u)) * .035).astype(np.float32)
    m = np.tile(m, math.ceil(seconds * SR / n))[: int(seconds * SR)]; m *= .5 / np.abs(m).max()
    k = 4 * SR; m[:k] *= np.linspace(0, 1, k); m[-k * 2:] *= np.linspace(1, 0, k * 2); return m

def text_img(text, size, color, width, spacing=1.42, h=None):
    f = ImageFont.truetype(FONT, size, layout_engine=ImageFont.Layout.RAQM); d = ImageDraw.Draw(Image.new("RGBA", (4, 4))); lines = [""]
    for w in text.split():
        q = (lines[-1] + " " + w).strip()
        if d.textlength(q, font=f) <= width or not lines[-1]: lines[-1] = q
        else: lines.append(w)
    if len(lines) == 2:                                   # balance two lines
        ws = text.split(); k = min(range(1, len(ws)), key=lambda i: max(d.textlength(" ".join(ws[:i]), font=f), d.textlength(" ".join(ws[i:]), font=f))); lines = [" ".join(ws[:k]), " ".join(ws[k:])]
    lh = int(size * spacing); im = Image.new("RGBA", (W, lh * len(lines) + size), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    for i, q in enumerate(lines):
        x, y = (W - d.textlength(q, font=f)) / 2, i * lh + size * .25
        d.text((x, y), q, font=f, fill=color + (255,), stroke_width=4, stroke_fill=(8, 10, 24, 235))
    a = np.array(im); a[..., :3] = (a[..., :3].astype(np.uint16) * a[..., 3:] // 255).astype(np.uint8); return a

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--fake", type=float, default=0); ap.add_argument("--stills"); A = ap.parse_args()
    fake = bool(A.fake or A.stills); vs = [[np.zeros(int(letters(s) / 7.5 * SR), np.float32) for s in q] for _, _, q in SECTIONS] if fake else voices()
    t = INTRO; secs, caps = [], []                         # timeline follows the voice
    for i, ((head, scene, lines), row) in enumerate(zip(SECTIONS, vs)):
        start = 0 if i == 0 else t - GAP + 1.5
        for s, a in zip(lines, row): caps.append((t, t + len(a) / SR, s, a)); t += len(a) / SR + PAUSE
        t += GAP - PAUSE; secs.append([start, None, head, scene])
    total = t - GAP + OUTRO
    for i in range(len(secs)): secs[i][1] = secs[i + 1][0] + FADE if i + 1 < len(secs) else total
    print(f"Total length {total/60:.1f} minutes, {len(caps)} sentences", flush=True)
    mix = music(total) * .20
    for a0, _, _, a in caps: k = int(a0 * SR); mix[k:k + len(a)] += a[: len(mix) - k]
    sf.write(str(WORK / "mix.wav"), np.clip(mix, -1, 1), SR)
    cap_img = [text_img(s, 58, (255, 250, 235), 1560) for _, _, s, _ in caps]; heads = [text_img(h, 84 if i == 0 else 66, (255, 222, 150), 1700) for i, (_, _, h, _) in enumerate(secs)]
    sub = text_img("സമാധാനത്തോടെ ഉറങ്ങാൻ ഒരു പ്രാർത്ഥന", 46, (235, 238, 250), 1700); end = text_img("ശുഭരാത്രി", 92, (255, 222, 150), 1700)
    shade = np.ones((H, 1, 1), np.float32); y = np.arange(H); shade[:, 0, 0] = 1 - .5 * np.clip((y - 780) / 220, 0, 1); shade = np.repeat(np.repeat((shade * 255).astype(np.uint8), W, 1), 3, 2)[780:]
    ease = lambda x: (lambda q: q * q * (3 - 2 * q))(min(1, max(0, x))); vis = lambda t, a, b, f=.6: ease((t - a) / f) * ease((b - t) / f)
    def draw(t):
        img = None
        for a, b, _, scene in secs:
            if a <= t < b:
                g = ns.frame(scene, t, (t - a) / (b - a)); img = g if img is None else cv2.addWeighted(img, 1 - ease((t - a) / FADE), g, ease((t - a) / FADE), 0)
        img[780:] = cv2.multiply(img[780:], shade, scale=1 / 255)
        for (a, b, _, _), im in zip(caps, cap_img):
            k = vis(t, a - .35, b + 1.4)
            if k > 0: ns.over(img, im, 0, 960 - im.shape[0] // 2, k)
        for i, (a, b, _, _) in enumerate(secs):
            k = vis(t, .8, 4.7, .9) if i == 0 else vis(t, a + 1.2, a + 6.2, .9)
            if k > 0: ns.over(img, heads[i], 0, 420 if i == 0 else 90, k)
            if i == 0 and k > 0: ns.over(img, sub, 0, 560, k)
        k = vis(t, total - OUTRO + 1.5, total - .8, 1.2)
        if k > 0: ns.over(img, end, 0, 420, k)
        k = min(ease(t / 1.2), ease((total - t) / 2)); return cv2.convertScaleAbs(img, alpha=k) if k < 1 else img
    if A.stills:
        ts = [2.5, caps[0][0] + 1.5, secs[1][0] + .8, secs[1][0] + 3] + [next(c[0] for c in caps if c[0] > s[0]) + 2 for s in secs[2:]] + [max(caps, key=lambda c: len(c[2]))[0] + 2, total - 4]
        fr = [cv2.resize(draw(q), (640, 360), interpolation=cv2.INTER_AREA) for q in ts]
        while len(fr) % 3: fr.append(np.zeros_like(fr[0]))
        cv2.imwrite(A.stills, cv2.cvtColor(np.vstack([np.hstack(fr[i:i + 3]) for i in range(0, len(fr), 3)]), cv2.COLOR_RGB2BGR)); return
    n = int((A.fake or total) * FPS); out = WORK / "long_night_prayer.mp4"
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", str(WORK / "mix.wav"), "-af", "loudnorm=I=-17:TP=-1.5:LRA=11",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-maxrate", "6M", "-bufsize", "12M", "-g", "60", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-b:a", "160k", "-t", f"{n/FPS:.2f}", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
    for k in range(n):
        p.stdin.write(draw(k / FPS).tobytes())
        if k % 1800 == 0: print(f"frame {k}/{n}", flush=True)
    p.stdin.close()
    if p.wait(): raise RuntimeError("ffmpeg failed")
    print("VIDEO READY", out, f"{out.stat().st_size/1e6:.0f} MB", flush=True)
if __name__ == "__main__": main()
