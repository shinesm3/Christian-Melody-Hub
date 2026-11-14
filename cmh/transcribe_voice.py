"""Transcribe the private voice-reference recording with Groq Whisper.

The audio is supplied as a GitHub Actions secret (base64), never committed to the repo.
The resulting transcript is stored only as a short-lived Actions artifact.
"""
import base64
import os
import tempfile
from pathlib import Path

import requests

API_KEY = os.getenv("GROQ_API_KEY")
AUDIO_B64 = os.getenv("VOICE_REFERENCE_BASE64")
OUTPUT = Path("cmh/voice_reference_transcript.txt")


def transcribe(audio_path: str, model: str) -> dict:
    with open(audio_path, "rb") as audio:
        response = requests.post(
            "https://api.groq.com/openai/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {API_KEY}"},
            data={
                "model": model,
                "response_format": "verbose_json",
                "temperature": "0",
            },
            files={"file": ("voice_reference.ogg", audio, "audio/ogg")},
            timeout=180,
        )
    if not response.ok:
        raise RuntimeError(
            f"Groq transcription failed: HTTP {response.status_code}: {response.text[:1000]}"
        )
    return response.json()


def main():
    if not API_KEY:
        raise RuntimeError("Missing GROQ_API_KEY repository secret.")
    if not AUDIO_B64:
        raise RuntimeError("Missing VOICE_REFERENCE_BASE64 repository secret.")

    try:
        audio_bytes = base64.b64decode(AUDIO_B64, validate=True)
    except Exception as exc:
        raise RuntimeError("VOICE_REFERENCE_BASE64 is not valid base64.") from exc
    if len(audio_bytes) < 1000:
        raise RuntimeError("Decoded voice reference is unexpectedly small.")

    with tempfile.NamedTemporaryFile(suffix=".ogg") as audio_file:
        audio_file.write(audio_bytes)
        audio_file.flush()
        # Auto-detect the spoken language instead of forcing Malayalam.
        result = transcribe(audio_file.name, "whisper-large-v3")
        transcript = str(result.get("text") or "").strip()

        if not transcript:
            detected = result.get("language", "unknown")
            duration = result.get("duration", "unknown")
            raise RuntimeError(
                "Groq returned an empty transcript even with language auto-detection. "
                f"Detected language: {detected}; audio duration: {duration}s. "
                "Check that the recording contains clear, audible speech."
            )

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(transcript + "\n", encoding="utf-8")
    print("Voice-reference transcription completed.")
    print(f"Detected language: {result.get('language', 'not reported')}")
    print(f"Transcript saved to {OUTPUT}; inspect it before using it for voice cloning.")


if __name__ == "__main__":
    main()
