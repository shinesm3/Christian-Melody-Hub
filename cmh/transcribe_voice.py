"""Transcribe the private voice reference using diagnostic audio preparation and Malayalam retries.

The source recording is supplied only through a GitHub Actions secret. Neither the
source audio nor the transcript is committed to the repository; the transcript is
uploaded as a short-lived Actions artifact for manual review.
"""
import base64
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import requests

API_KEY = os.getenv("GROQ_API_KEY")
AUDIO_B64 = os.getenv("VOICE_REFERENCE_BASE64", "")
OUTPUT = Path("cmh/voice_reference_transcript.txt")


def transcribe(audio_path: Path, model: str, language: str | None) -> dict:
    with audio_path.open("rb") as audio:
        data = {
            "model": model,
            "response_format": "verbose_json",
            "temperature": "0",
        }
        if language:
            data["language"] = language
        response = requests.post(
            "https://api.groq.com/openai/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {API_KEY}"},
            data=data,
            files={"file": (audio_path.name, audio, "audio/wav" if audio_path.suffix == ".wav" else "audio/ogg")},
            timeout=180,
        )
    print(f"Groq {model} ({language or 'auto-detect'}) -> HTTP {response.status_code}", flush=True)
    if not response.ok:
        raise RuntimeError(f"Groq transcription failed: HTTP {response.status_code}: {response.text[:1000]}")
    return response.json()


def main():
    if not API_KEY:
        raise RuntimeError("Missing GROQ_API_KEY repository secret.")
    if not AUDIO_B64.strip():
        raise RuntimeError("Missing VOICE_REFERENCE_BASE64 repository secret.")

    # Accept plain base64 or a data-URI style value, while rejecting corrupted payloads.
    encoded = "".join(AUDIO_B64.split())
    if "," in encoded[:100] and encoded.lower().startswith("data:"):
        encoded = encoded.split(",", 1)[1]
    encoded += "=" * (-len(encoded) % 4)
    try:
        audio_bytes = base64.b64decode(encoded, validate=True)
    except Exception as exc:
        raise RuntimeError("VOICE_REFERENCE_BASE64 is not valid base64. Recreate the secret from the original audio.") from exc

    print(f"Encoded secret characters: {len(AUDIO_B64)}", flush=True)
    print(f"Decoded audio bytes: {len(audio_bytes)}", flush=True)
    print(f"Audio container header: {audio_bytes[:8]!r}", flush=True)
    if len(audio_bytes) < 3000:
        raise RuntimeError("Decoded recording is under 3 KB; the secret may be truncated or damaged.")
    if not audio_bytes.startswith(b"OggS"):
        raise RuntimeError("Expected an OGG/Opus recording (OggS header). Recreate VOICE_REFERENCE_BASE64 from the compressed OGG file.")

    with tempfile.TemporaryDirectory() as temp_dir:
        source = Path(temp_dir) / "voice_reference.ogg"
        prepared = Path(temp_dir) / "voice_reference.wav"
        source.write_bytes(audio_bytes)
        upload_path = source

        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise RuntimeError("FFmpeg is not installed on the GitHub runner; cannot normalize the OGG reference.")
        subprocess.run(
            [ffmpeg, "-y", "-v", "error", "-i", str(source), "-ac", "1", "-ar", "16000",
             "-af", "highpass=f=80,lowpass=f=7600,dynaudnorm", "-c:a", "pcm_s16le", str(prepared)],
            check=True,
        )
        upload_path = prepared

        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(prepared)],
            check=True, capture_output=True, text=True,
        )
        duration = float(probe.stdout.strip())
        volume_output = subprocess.run(
            [ffmpeg, "-i", str(prepared), "-af", "volumedetect", "-f", "null", "-"],
            capture_output=True, text=True,
        ).stderr
        mean_match = re.search(r"mean_volume: (-?[0-9.]+) dB", volume_output)
        mean_volume = mean_match.group(1) if mean_match else "unknown"
        print(f"Prepared duration seconds: {duration:.2f}", flush=True)
        print(f"Prepared mean volume dB: {mean_volume}", flush=True)
        if duration < 5:
            raise RuntimeError("Voice reference is shorter than 5 seconds; use a longer clear sample.")

        attempts = [
            ("whisper-large-v3", "ml"),
            ("whisper-large-v3-turbo", "ml"),
            ("whisper-large-v3", None),
        ]
        best = None
        for model, language in attempts:
            result = transcribe(upload_path, model, language)
            text = str(result.get("text") or "").strip()
            detected = result.get("language", "unknown")
            print(f"Detected language: {detected}; transcript characters: {len(text)}", flush=True)
            if text:
                best = (text, detected, model, language)
                # Prefer an output containing Malayalam script; keep trying otherwise.
                if re.search(r"[\\u0D00-\\u0D7F]", text):
                    break

        if not best:
            raise RuntimeError("All transcription attempts returned empty text. Check recording clarity and secret contents.")

    transcript, detected, model, language = best
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(transcript + "\\n", encoding="utf-8")
    print(f"Transcription completed with {model}; requested language: {language or 'auto-detect'}; detected: {detected}", flush=True)
    print(f"Transcript saved to {OUTPUT}; review it before any voice-cloning use.", flush=True)


if __name__ == "__main__":
    main()
