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


def render_one(index: int, brief: dict) -> bool:
    folder = ASSETS / f"reel_{index:02d}"
    ai_image = folder / "ai_generated.png"
    files = [ai_image] if ai_image.is_file() else []
    if not files:
        raise SystemExit(f"AI-generated image missing for {folder.name}; refusing generic stock fallback.")

    # Select a user-supplied original/licensed Malayalam or Tamil track.
    music_dir = ASSETS / "music"
    music_exts = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}
    music_files = sorted(p for p in music_dir.glob("*") if p.is_file() and p.suffix.lower() in music_exts) if music_dir.exists() else []
    if music_files:
        music = music_files[(index - 1) % len(music_files)]
    else:
        music = QUEUE / f"original_instrumental_{index:02d}.wav"
        create_original_instrumental(music, index)
        print(f"[ok] Generated original instrumental soundtrack: {music.name}")

    output = QUEUE / f"reel_{index:02d}.mp4"
    silent = QUEUE / f"reel_{index:02d}_silent.mp4"
    narration = QUEUE / f"reel_{index:02d}_voice.mp3"
    segment = DURATION / len(files)
    filters = []
    inputs = []
    for n, path in enumerate(files):
        if path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
            inputs += ["-loop", "1", "-t", f"{segment:.3f}", "-i", str(path)]
        else:
            inputs += ["-stream_loop", "-1", "-i", str(path)]
        if path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
            filters.append(
                f"[{n}:v]trim=duration={segment:.3f},setpts=PTS-STARTPTS,"
                f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                f"zoompan=z='min(zoom+0.0005,1.08)':d={int(segment*FPS)}:s={W}x{H}:fps={FPS},"
                f"setsar=1,format=yuv420p[v{n}]"
            )
        else:
            filters.append(
                f"[{n}:v]trim=duration={segment:.3f},setpts=PTS-STARTPTS,"
                f"scale={W}:{H}:force_original_aspect_ratio=increase,"
                f"crop={W}:{H},fps={FPS},setsar=1,format=yuv420p[v{n}]"
            )
    concat_in = "".join(f"[v{n}]" for n in range(len(files)))
    filters.append(f"{concat_in}concat=n={len(files)}:v=1:a=0,trim=duration={DURATION},setpts=PTS-STARTPTS[outv]")
    cmd = ["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(filters),
           "-map", "[outv]", "-an", "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "21", "-r", str(FPS), "-pix_fmt", "yuv420p",
           "-t", str(DURATION), str(silent)]
    subprocess.run(cmd, check=True, capture_output=True, text=True)

    if music:
        audio_inputs = ["-stream_loop", "-1", "-i", str(music)]
        audio_filter = f"[1:a]volume=0.85,atrim=duration={DURATION}[aout]"
        subprocess.run([
            "ffmpeg", "-y", "-i", str(silent), *audio_inputs,
            "-filter_complex", audio_filter,
            "-map", "0:v:0", "-map", "[aout]", "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k", "-t", str(DURATION),
            "-movflags", "+faststart", str(output)
        ], check=True, capture_output=True, text=True)
        print(f"[ok] Added original/licensed soundtrack: {music.name}")
    else:
        silent.replace(output)
        raise RuntimeError("Original instrumental soundtrack was not available; refusing to render a silent Reel.")

    silent.unlink(missing_ok=True)
    print(f"[ok] Rendered {output} (30s, 1080x1920, 30fps)")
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
