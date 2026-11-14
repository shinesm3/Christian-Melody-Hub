"""Private IndicF5 Malayalam voice-cloning smoke test.

Audio and generated speech are never committed to the repository. The workflow
uploads only short-lived artifacts; do not expose these artifacts publicly.
"""
from __future__ import annotations

import base64
import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf


def run(args: list[str]) -> None:
    subprocess.run(args, check=True)


def duration(path: Path) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        text=True,
    )
    return float(out.strip())


def main() -> None:
    encoded = "".join(os.getenv("VOICE_REFERENCE_BASE64", "").split())
    ref_text = os.getenv("VOICE_REFERENCE_TEXT", "").strip()
    test_text = os.getenv(
        "TEST_TEXT",
        "ദൈവത്തിന്റെ സ്നേഹം എപ്പോഴും നമ്മോടൊപ്പമുണ്ട്.",
    ).strip()
    hf_token = os.getenv("HF_TOKEN", "").strip()

    if not encoded:
        raise RuntimeError("Missing VOICE_REFERENCE_BASE64 repository secret.")
    if not ref_text:
        raise RuntimeError(
            "Missing VOICE_REFERENCE_TEXT repository variable. "
            "Set it to the exact Malayalam words spoken in the recording."
        )
    if not hf_token:
        raise RuntimeError("Missing HF_TOKEN repository secret.")

    encoded += "=" * (-len(encoded) % 4)
    try:
        raw = base64.b64decode(encoded, validate=True)
    except Exception as exc:
        raise RuntimeError("VOICE_REFERENCE_BASE64 is not valid base64.") from exc
    if len(raw) < 3000:
        raise RuntimeError("Voice recording is unexpectedly small.")
    if not raw.startswith(b"OggS"):
        raise RuntimeError("Expected an OGG voice recording (OggS header).")

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        source = work / "reference.ogg"
        reference_wav = work / "reference.wav"
        source.write_bytes(raw)

        run([
            "ffmpeg", "-y", "-v", "error", "-i", str(source),
            "-ac", "1", "-ar", "24000", "-af", "dynaudnorm",
            "-c:a", "pcm_s16le", str(reference_wav),
        ])
        ref_duration = duration(reference_wav)
        print(f"Reference duration: {ref_duration:.2f}s")
        if not 5 <= ref_duration <= 20:
            raise RuntimeError(
                "For this initial test, use a clear reference between 5 and 20 seconds."
            )

        # Keep the private reference audio in the runner's temporary directory.
        # Export only the generated sample; the input reference is not an artifact.
        from huggingface_hub import login
        login(token=hf_token, add_to_git_credential=False)

        from transformers import AutoModel
        model = AutoModel.from_pretrained(
            "ai4bharat/IndicF5",
            revision="fb652a96e508091045890dae5bb99fe511facbcf",
            trust_remote_code=True,
        )
        generated = model(test_text, ref_audio_path=str(reference_wav), ref_text=ref_text)
        generated = np.asarray(generated)
        if generated.size == 0:
            raise RuntimeError("IndicF5 returned empty audio.")
        if generated.dtype == np.int16:
            generated = generated.astype(np.float32) / 32768.0
        else:
            generated = generated.astype(np.float32)
        generated = np.nan_to_num(generated)
        sf.write("cloned.wav", generated, samplerate=24000)
        run(["ffmpeg", "-y", "-v", "error", "-i", "cloned.wav", "-codec:a", "libmp3lame", "-b:a", "128k", "cloned.mp3"])

    print("Voice clone test completed. Review cloned.mp3 manually.")


if __name__ == "__main__":
    main()
