"""Transcribe the private Malayalam voice-reference recording via Groq Whisper.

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


def main():
    if not API_KEY:
        raise RuntimeError("Missing GROQ_API_KEY repository secret.")
    if not AUDIO_B64:
        raise RuntimeError(
            "Missing VOICE_REFERENCE_BASE64 repository secret. "
            "Add your OGG recording encoded as base64 in GitHub Actions secrets."
        )

    try:
        audio_bytes = base64.b64decode(AUDIO_B64, validate=True)
    except Exception as exc:
        raise RuntimeError("VOICE_REFERENCE_BASE64 is not valid base64.") from exc
    if len(audio_bytes) < 1000:
        raise RuntimeError("Decoded voice reference is unexpectedly small.")

    with tempfile.NamedTemporaryFile(suffix=".ogg") as audio_file:
        audio_file.write(audio_bytes)
        audio_file.flush()
        with open(audio_file.name, "rb") as audio:
            response = requests.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {API_KEY}"},
                data={
                    "model": "whisper-large-v3-turbo",
                    "language": "ml",
                    "response_format": "json",
                    "temperature": "0",
                },
                files={"file": ("voice_reference.ogg", audio, "audio/ogg")},
                timeout=180,
            )
    if not response.ok:
        raise RuntimeError(
            f"Groq transcription failed: HTTP {response.status_code}: {response.text[:1000]}"
        )

    transcript = str(response.json().get("text", "")).strip()
    if not transcript:
        raise RuntimeError("Transcription returned empty text.")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(transcript + "\n", encoding="utf-8")
    print("Malayalam voice-reference transcription completed.")
    print(f"Transcript saved to {OUTPUT}; inspect it before using it for voice cloning.")


if __name__ == "__main__":
    main()
