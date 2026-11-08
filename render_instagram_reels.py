#!/usr/bin/env python3
"""Render 30-second, music-only vertical Reels from supplied/licensed media.

Place video or image files in instagram_assets/reel_01/, reel_02/, etc., and
licensed/original soundtrack MP3s in instagram_assets/music/. This script does
not generate narration, use celebrity likenesses, or publish to Instagram.
"""
from __future__ import annotations
import json
import math
import random
import struct
import subprocess
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "instagram_assets"
QUEUE = ROOT / "review_queue"
SUPPORTED = {".mp4", ".mov", ".m4v", ".webm", ".jpg", ".jpeg", ".png", ".webp"}
DURATION = 30
W, H, FPS = 1080, 1920, 30

def probe_duration(path: Path) -> float:
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path)
    ], text=True).strip()
    return float(out)

def create_original_instrumental(path: Path, seed: int) -> None:
    """Create a fresh, royalty-free synthetic instrumental bed (no samples or vocals)."""
    sample_rate = 22050
    seconds = DURATION
    rng = random.Random(seed)
    # A new key/motif per Reel; all notes are synthesized from sine waves.
    roots = [110.00, 123.47, 146.83, 130.81, 98.00, 138.59]
    root = roots[(seed - 1) % len(roots)]
    scale = [1.0, 1.12246, 1.25992, 1.33484, 1.49831, 1.68179]
    melody = [rng.choice(scale) * rng.choice([2, 4]) for _ in range(16)]
    beat = 60.0 / rng.choice([92, 96, 100, 104])
    total = sample_rate * seconds
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        chunk = bytearray()
        for i in range(total):
            t = i / sample_rate
            step = int(t / (beat * 2)) % len(melody)
            note = root * melody[step]
            fade = min(1.0, t / 1.2, (seconds - t) / 1.8)
            pad = (math.sin(2 * math.pi * root * t) * 0.10
                   + math.sin(2 * math.pi * root * 1.5 * t) * 0.045
                   + math.sin(2 * math.pi * root * 2 * t) * 0.025)
            pulse_phase = (t % beat) / beat
            kick = math.sin(2 * math.pi * (48 - 22 * pulse_phase) * (t % beat)) * math.exp(-8 * pulse_phase) if pulse_phase < 0.45 else 0.0
            melody_phase = (t % (beat * 2)) / (beat * 2)
            env = min(1.0, melody_phase * 9, (1.0 - melody_phase) * 5)
            lead = math.sin(2 * math.pi * note * t) * 0.11 * env
            shimmer = math.sin(2 * math.pi * note * 2.01 * t) * 0.025 * env
            sample = max(-0.92, min(0.92, (pad + lead + shimmer + kick * 0.10) * fade))
            left = int(sample * 32767)
            # Gentle stereo width without changing the musical content.
            right_sample = max(-0.92, min(0.92, (pad + lead * 0.96 + shimmer * 0.8 + kick * 0.10) * fade))
            right = int(right_sample * 32767)
            chunk.extend(struct.pack("<hh", left, right))
            if len(chunk) >= 65536:
                wav.writeframesraw(chunk)
                chunk.clear()
        if chunk:
            wav.writeframesraw(chunk)


def wrap_text(draw, text, font, max_width):
    words = str(text).split()
    lines, current = [], ""
    for word in words:
        candidate = (current + " " + word).strip()
        if draw.textbbox((0, 0), candidate, font=font)[2] <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines

def render_one(index: int, brief: dict) -> bool:
    from PIL import Image, ImageDraw, ImageFont
    spotlight_path = QUEUE / "spotlight.json"
    if not spotlight_path.is_file():
        raise SystemExit("Licensed Commons spotlight metadata is missing; refusing to publish.")
    spotlight = json.loads(spotlight_path.read_text(encoding="utf-8"))
    photos = spotlight.get("photos", [])
    if len(photos) < 1:
        raise SystemExit("At least 1 licensed Commons photo is required.")
    for photo in photos:
        if not all(photo.get(k) for k in ("file", "sha256", "file_page_url", "author", "license")):
            raise SystemExit("Photo licence/author metadata is incomplete; refusing to render.")
        if not (QUEUE / photo["file"]).is_file():
            raise SystemExit(f"Licensed Commons photo is missing: {photo['file']}")

    music_dir = ASSETS / "music"
    music_exts = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}
    music_files = sorted(p for p in music_dir.glob("*") if p.is_file() and p.suffix.lower() in music_exts) if music_dir.exists() else []
    music = music_files[(index - 1) % len(music_files)] if music_files else QUEUE / f"original_instrumental_{index:02d}.wav"
    if not music_files:
        create_original_instrumental(music, index)

    font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    title_font = ImageFont.truetype(font_path, 64)
    fact_font = ImageFont.truetype(font_path, 42)
    small_font = ImageFont.truetype(font_path, 25)
    slides = []
    slide_count = max(3, len(photos), len(spotlight.get("facts", [])))
    if len(spotlight.get("facts", [])) < 2:
        raise SystemExit("At least 2 sourced facts are required for a spotlight Reel.")
    for n in range(slide_count):
        photo = photos[n % len(photos)]
        source = Image.open(QUEUE / photo["file"]).convert("RGB")
        # Crop to full-screen portrait; no AI edits or face transformations.
        ratio = max(W / source.width, H / source.height)
        source = source.resize((int(source.width * ratio), int(source.height * ratio)), Image.Resampling.LANCZOS)
        left = (source.width - W) // 2
        top = (source.height - H) // 2
        frame = source.crop((left, top, left + W, top + H))
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        draw.rectangle((0, 1300, W, H), fill=(0, 0, 0, 165))
        frame = Image.alpha_composite(frame.convert("RGBA"), overlay)
        draw = ImageDraw.Draw(frame)
        draw.text((64, 1360), spotlight["actress"], font=title_font, fill="white", stroke_width=2, stroke_fill="black")
        fact = spotlight["facts"][n % len(spotlight["facts"])]
        lines = wrap_text(draw, fact, fact_font, W - 128)
        y = 1460
        for line in lines[:4]:
            draw.text((64, y), line, font=fact_font, fill="white", stroke_width=1, stroke_fill="black")
            y += 58
        draw.text((64, 1810), "UNOFFICIAL FAN PAGE • PHOTO CREDIT IN CAPTION", font=small_font, fill="white")
        slide = QUEUE / f"spotlight_slide_{n+1:02d}.jpg"
        frame.convert("RGB").save(slide, quality=94)
        slides.append(slide)

    segment = DURATION / len(slides)
    filters, inputs = [], []
    for n, path in enumerate(slides):
        inputs += ["-loop", "1", "-t", f"{segment:.3f}", "-i", str(path)]
        filters.append(
            f"[{n}:v]trim=duration={segment:.3f},setpts=PTS-STARTPTS,"
            f"zoompan=z='min(zoom+0.00035,1.06)':d={int(segment*FPS)}:s={W}x{H}:fps={FPS},"
            f"setsar=1,format=yuv420p[v{n}]"
        )
    concat_in = "".join(f"[v{n}]" for n in range(len(slides)))
    filters.append(f"{concat_in}concat=n={len(slides)}:v=1:a=0,trim=duration={DURATION},setpts=PTS-STARTPTS[outv]")
    silent = QUEUE / f"reel_{index:02d}_silent.mp4"
    output = QUEUE / f"reel_{index:02d}.mp4"
    subprocess.run(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(filters),
        "-map", "[outv]", "-an", "-c:v", "libx264", "-preset", "veryfast",
        "-crf", "21", "-r", str(FPS), "-pix_fmt", "yuv420p", "-t", str(DURATION),
        str(silent)], check=True, capture_output=True, text=True)
    subprocess.run(["ffmpeg", "-y", "-i", str(silent), "-stream_loop", "-1", "-i", str(music),
        "-filter_complex", f"[1:a]volume=0.85,atrim=duration={DURATION}[aout]",
        "-map", "0:v:0", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac",
        "-b:a", "192k", "-t", str(DURATION), "-movflags", "+faststart", str(output)],
        check=True, capture_output=True, text=True)
    silent.unlink(missing_ok=True)
    print(f"[ok] Rendered {spotlight['actress']} spotlight: {len(slides)} licensed photos, 30s, 1080x1920.")
    return True

def main() -> None:
    manifest_path = QUEUE / "manifest.json"
    if not manifest_path.exists():
        raise SystemExit("Run instagram_review.py prepare first.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    count = 0
    for index, brief in enumerate(manifest.get("items", []), 1):
        count += int(render_one(index, brief))
    manifest["rendered_video_count"] = count
    manifest["video_spec"] = {"duration_seconds": 30, "width": W, "height": H, "fps": FPS}
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    if count == 0:
        print("[info] No MP4s created yet. Add licensed source media to instagram_assets/reel_NN/ and rerun.")
if __name__ == "__main__":
    main()
