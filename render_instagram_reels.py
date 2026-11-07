#!/usr/bin/env python3
"""Render 30-second, music-only vertical Reels from supplied/licensed media.

Place video or image files in instagram_assets/reel_01/, reel_02/, etc., and
licensed/original soundtrack MP3s in instagram_assets/music/. This script does
not generate narration, use celebrity likenesses, or publish to Instagram.
"""
from __future__ import annotations
import json
import subprocess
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

def render_one(index: int, brief: dict) -> bool:
    folder = ASSETS / f"reel_{index:02d}"
    files = sorted(p for p in folder.glob("*") if p.is_file() and p.suffix.lower() in SUPPORTED)
    if not files:
        print(f"[info] No source media in {folder}; skipping MP4.")
        return False

    # Select a user-supplied original/licensed Malayalam or Tamil track.
    music_dir = ASSETS / "music"
    music_exts = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}
    music_files = sorted(p for p in music_dir.glob("*") if p.is_file() and p.suffix.lower() in music_exts) if music_dir.exists() else []
    music = music_files[(index - 1) % len(music_files)] if music_files else None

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
        raise SystemExit("No licensed/original music track found in instagram_assets/music/. Refusing to render or publish a silent/narrated Reel.")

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
