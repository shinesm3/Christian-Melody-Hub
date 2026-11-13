import json
import os
import subprocess
import textwrap
import time
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

ROOT = Path(__file__).resolve().parents[1]
WORK = Path("work")
WORK.mkdir(exist_ok=True)
LANGUAGE = os.getenv("CMH_LANGUAGE", "English")
SPACE = os.getenv("HF_SPACE", "ACE-Step/Ace-Step-v1.5")
REQUIRED = ["GEMINI_API_KEY", "GOOGLE_OAUTH_CLIENT_ID",
            "GOOGLE_OAUTH_CLIENT_SECRET", "CMH_YOUTUBE_REFRESH_TOKEN",
            "CMH_YOUTUBE_CHANNEL_ID"]
missing = [key for key in REQUIRED if not os.getenv(key)]
if missing:
    raise SystemExit("Missing required GitHub secret/variable(s): " + ", ".join(missing))


def generate_song():
    lang_rule = "Write in natural contemporary English." if LANGUAGE.lower() == "english" else "Write in Malayalam script, natural devotional Malayalam."
    prompt = f"""
Create one completely original Christian worship song in {LANGUAGE}.
{lang_rule}
Theme: God's grace, hope and comfort in Jesus. Avoid copying or imitating any existing song, hymn, artist or lyrics.
Return ONLY valid JSON with keys:
title (short), description (2 sentences), lyrics (array of objects with section and lines),
music_prompt (detailed production direction), tags (array of strings).
Use sections Verse 1, Chorus, Verse 2, Chorus, Bridge, Final Chorus.
Each section should have 2-4 singable lines. Keep the full song suitable for about 2 minutes.
The music_prompt must request a clear lead singing voice, melodic phrasing, warm piano,
acoustic guitar, gentle strings and worship drums. It must be sung, not spoken.
"""
    api_key = os.environ["GEMINI_API_KEY"]
    models = ["gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-2.5-flash"]
    retryable_statuses = {429, 500, 502, 503, 504}
    response = None
    last_error = None

    for model in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        for attempt in range(1, 3):
            print(f"Calling Gemini model {model} (attempt {attempt}/2)...", flush=True)
            try:
                candidate = requests.post(
                    url,
                    params={"key": api_key},
                    json={
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {
                            "responseMimeType": "application/json",
                            "temperature": 0.85
                        }
                    },
                    timeout=120
                )
            except requests.RequestException as exc:
                last_error = f"{model}: network error: {exc}"
                if attempt == 2:
                    print(last_error + "; moving to next model.", flush=True)
                    break
                delay = 10 * attempt
                print(f"{last_error}. Retrying in {delay}s.", flush=True)
                time.sleep(delay)
                continue

            if candidate.ok:
                response = candidate
                print(f"Gemini response received from {model}.", flush=True)
                break

            last_error = f"{model}: HTTP {candidate.status_code}: {candidate.text[:800]}"
            if candidate.status_code not in retryable_statuses:
                print(last_error + "; moving to next model.", flush=True)
                break

            if attempt == 2:
                print(last_error + "; moving to next model.", flush=True)
                break

            delay = 10 * attempt
            print(f"{last_error}. Retrying in {delay}s.", flush=True)
            time.sleep(delay)

        if response is not None:
            break

    if response is None:
        raise RuntimeError(
            "All configured Gemini models failed. Last error: " + str(last_error)
        )
    data = json.loads(response.json()["candidates"][0]["content"]["parts"][0]["text"])
    if not data.get("title") or not data.get("lyrics") or not data.get("music_prompt"):
        raise RuntimeError("Gemini returned incomplete song data")
    for section in data["lyrics"]:
        if not section.get("lines"):
            raise RuntimeError("A lyric section has no lines")
    return data


def find_audio(value):
    if isinstance(value, str):
        if value.startswith("http://") or value.startswith("https://"):
            return value
        if Path(value).suffix.lower() in {".wav", ".mp3", ".flac", ".ogg", ".m4a"} and Path(value).exists():
            return value
    if isinstance(value, dict):
        for key in ("path", "url", "value"):
            found = find_audio(value.get(key))
            if found:
                return found
    if isinstance(value, (list, tuple)):
        for item in value:
            found = find_audio(item)
            if found:
                return found
    return None


def generate_audio(song, destination):
    """Generate one sung track using ACE-Step's documented Gradio endpoint."""
    from gradio_client import Client

    lyrics = "\n".join(
        f'[{section.get("section", "Verse")}]\n' + "\n".join(section["lines"])
        for section in song["lyrics"]
    )
    music_prompt = (
        song["music_prompt"]
        + "\nSing these original lyrics. Do not speak them.\n"
        + lyrics
    )

    token = os.getenv("HF_TOKEN") or None
    try:
        client = Client(SPACE, token=token, verbose=True)
    except TypeError:
        client = Client(SPACE, verbose=True)

    seconds = int(os.getenv("CMH_SONG_SECONDS", "60"))
    # ACE-Step's generation wrapper has a fixed 49-input UI signature.
    # Use simple mode to avoid custom-mode audio upload inputs.
    args = [
        "acestep-v15-xl-turbo",  # selected_model
        "simple",                # generation_mode
        music_prompt,            # simple_query_input (required)
        "en" if LANGUAGE.lower() == "english" else "unknown",
        "",                      # param_4
        "",                      # param_5
        0,                       # param_6
        "",                      # param_7
        "",                      # param_8
        "en" if LANGUAGE.lower() == "english" else "unknown",  # param_9
        8,                       # param_10
        7.0,                     # param_11
        True,                    # param_12
        "-1",                    # param_13
        None,                    # param_14 (audio input unused in simple mode)
        -1,                      # param_15
        2,                       # param_16
        None,                    # param_17 (audio input unused in simple mode)
        lyrics,                  # param_18
        0.0,                     # param_19
        -1,                      # param_20
        "Fill the audio semantic mask based on the given conditions:",
        1.0,                     # param_22
        "text2music",            # param_23
        False,                   # param_24 instrumental off
        0.0,                     # param_25
        1.0,                     # param_26
        3.0,                     # param_27
        "ode",                   # param_28
        "",                      # param_29
        "mp3",                   # param_30
        0.85,                    # param_31
        True,                    # param_32
        2.0,                     # param_33
        0,                       # param_34
        0.9,                     # param_35
        "NO USER INPUT",         # param_36
        True,                    # param_37
        True,                    # param_38
        True,                    # param_39
        False,                   # param_41
        True,                    # param_42
        False,                   # param_43
        False,                   # param_44
        0.5,                     # param_45
        8,                       # param_46
        "vocals",                # param_47 required instrument selector
        ["vocals", "strings", "keyboard", "guitar", "drums"],  # param_48
        False,                   # param_49
    ]

    print("Calling ACE-Step /generation_wrapper (single generation request)...", flush=True)
    result = client.predict(*args, api_name="/generation_wrapper")

    # Endpoint returns multiple generated audio slots followed by metadata.
    candidates = result[:8] if isinstance(result, (list, tuple)) else [result]
    audio = None
    for item in candidates:
        audio = find_audio(item)
        if audio:
            break
    if not audio:
        raise RuntimeError(
            "ACE-Step /generation_wrapper completed but did not return a generated audio file. "
            f"Result: {result!r}"
        )

    if audio.startswith(("http://", "https://")):
        response = requests.get(audio, timeout=180)
        response.raise_for_status()
        destination.write_bytes(response.content)
    else:
        destination.write_bytes(Path(audio).read_bytes())

    if destination.stat().st_size <= 50_000:
        raise RuntimeError("ACE-Step returned an audio file that is unexpectedly small.")
    print(f"ACE-Step audio saved: {destination} ({destination.stat().st_size} bytes)", flush=True)
    return destination


def get_duration(path):
    result = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "csv=p=0", str(path)], text=True).strip()
    return float(result)


def get_font(size):
    candidates = [
        "/usr/share/fonts/truetype/noto/NotoSansMalayalam-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for candidate in candidates:
        if Path(candidate).exists():
            try:
                return ImageFont.truetype(candidate, size, layout_engine=ImageFont.Layout.RAQM)
            except Exception:
                pass
    return ImageFont.load_default()


def draw_frame(text, path, size=(1920, 1080), title=False):
    width, height = size
    image = Image.new("RGB", size)
    draw = ImageDraw.Draw(image)
    top, bottom = (10, 24, 54), (87, 54, 75)
    for y in range(height):
        t = y / max(1, height - 1)
        color = tuple(int(top[i] * (1-t) + bottom[i] * t) for i in range(3))
        draw.line((0, y, width, y), fill=color)
    draw.ellipse((width*0.72, -height*0.35, width*1.15, height*0.4), fill=(116, 82, 83))
    draw.polygon([(0,height),(0,height*.84),(width*.28,height*.73),
                  (width*.55,height*.86),(width*.8,height*.74),(width,height*.84),(width,height)],
                 fill=(13, 19, 43))
    font = get_font(72 if title else 58)
    lines = textwrap.wrap(text, 34 if title else 38)
    line_height = int(font.size * 1.5)
    y = (height - line_height * len(lines)) // 2
    for line in lines:
        box = draw.textbbox((0, 0), line, font=font)
        x = (width - (box[2] - box[0])) // 2
        draw.text((x+3, y+3), line, font=font, fill=(0,0,0))
        draw.text((x, y), line, font=font, fill=(255,248,232))
        y += line_height
    if title:
        brand = "CHRISTIAN MELODY HUB"
        small = get_font(34)
        draw.text(((width-draw.textlength(brand,font=small))//2,height-100),
                  brand,font=small,fill=(255,220,165))
    image.save(path, quality=94)


def render_video(song, audio):
    duration = get_duration(audio)
    lines = [line for section in song["lyrics"] for line in section["lines"] if line.strip()]
    if not lines:
        raise RuntimeError("No lyric lines to render")
    frame_dir = WORK / "frames"
    frame_dir.mkdir(exist_ok=True)
    seconds = duration / len(lines)
    concat = []
    for index, line in enumerate(lines):
        frame = frame_dir / f"{index:03}.jpg"
        draw_frame(line, frame)
        concat.extend([f"file '{frame.resolve()}'", f"duration {seconds:.3f}"])
    concat.append(f"file '{(frame_dir / f'{len(lines)-1:03}.jpg').resolve()}'")
    listing = frame_dir / "concat.txt"
    listing.write_text("\n".join(concat), encoding="utf-8")
    video = WORK / "christian-melody-hub-unlisted.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
        "-i", str(listing), "-i", str(audio), "-vf", "fps=24,format=yuv420p",
        "-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac",
        "-b:a", "192k", "-shortest", str(video)], check=True)
    thumbnail = WORK / "thumbnail.jpg"
    draw_frame(song["title"], thumbnail, (1280, 720), title=True)
    return video, thumbnail, duration


def upload_unlisted(song, video, thumbnail):
    credentials = Credentials(
        None, refresh_token=os.environ["CMH_YOUTUBE_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["GOOGLE_OAUTH_CLIENT_ID"],
        client_secret=os.environ["GOOGLE_OAUTH_CLIENT_SECRET"],
        scopes=["https://www.googleapis.com/auth/youtube.upload"])
    youtube = build("youtube", "v3", credentials=credentials)
    channels = youtube.channels().list(part="id,snippet", mine=True).execute().get("items", [])
    expected = os.environ["CMH_YOUTUBE_CHANNEL_ID"]
    if not channels or channels[0]["id"] != expected:
        actual = channels[0]["id"] if channels else "no channel returned"
        raise RuntimeError(f"Channel verification failed (authorized={actual}); upload cancelled.")
    lyrics = "\n".join(line for section in song["lyrics"] for line in section["lines"])
    description = (song.get("description", "") + "\n\n" + lyrics +
                   "\n\nOriginal AI-assisted worship song.\n"
                   "#ChristianMelodyHub #ChristianWorship #PraiseAndWorship")
    body = {
        "snippet": {
            "title": (song["title"] + " | " + LANGUAGE + " Christian Worship | Christian Melody Hub")[:100],
            "description": description,
            "tags": ["Christian Melody Hub", "Christian worship", "praise and worship",
                     LANGUAGE + " Christian songs"],
            "categoryId": "10"},
        "status": {"privacyStatus": "unlisted", "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": True}}
    result = youtube.videos().insert(
        part="snippet,status", body=body,
        media_body=MediaFileUpload(str(video), mimetype="video/mp4",
                                   resumable=True, chunksize=8*1024*1024)).execute()
    youtube.thumbnails().set(
        videoId=result["id"],
        media_body=MediaFileUpload(str(thumbnail), mimetype="image/jpeg")).execute()
    print("UPLOAD SUCCESS (UNLISTED): https://youtu.be/" + result["id"])


def main():
    song = generate_song()
    audio = generate_audio(song, WORK / "song.wav")
    duration = get_duration(audio)
    if duration < 30:
        raise RuntimeError(f"Generated audio is too short ({duration:.1f}s); upload cancelled.")
    video, thumbnail, _ = render_video(song, audio)
    upload_unlisted(song, video, thumbnail)


if __name__ == "__main__":
    main()
