import asyncio
import glob
import json
import os
import random
import re
import shutil
import subprocess
import time
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

CHANNEL = "Christian Melody Hub"
ROOT = Path(__file__).resolve().parent
WORK = Path("work")
WORK.mkdir(exist_ok=True)
STATE_FILE = ROOT / "state.json"
INBOX = ROOT / "inbox"
DONE = ROOT / "done"
ASSETS_MUSIC = ROOT / "assets" / "music"
JOB = os.getenv("JOB", "short").lower()
MODE = os.getenv("MODE", "test").lower()
LANGS = ["Malayalam"]  # Christian Melody Hub content is Malayalam-only
GEMINI_MODELS = [x.strip() for x in os.getenv(
    "GEMINI_MODELS", "gemini-2.5-flash,gemini-3.5-flash-lite,gemini-3.8-flash"
).split(",") if x.strip()]
VOICES = {
    "English": os.getenv("VOICE_EN", "en-US-AndrewNeural"),
    "Malayalam": os.getenv("VOICE_ML", "ml-IN-SobhanaNeural"),
}
THEMES = [
    "peace", "hope", "gratitude", "strength in hard times", "forgiveness",
    "trusting God", "God's guidance", "love", "comfort", "joy", "patience",
    "new beginnings",
]
PALETTES = [
    ((14, 22, 60), (196, 96, 110), (255, 214, 130)),
    ((10, 30, 50), (60, 120, 150), (255, 230, 170)),
    ((40, 20, 70), (220, 110, 90), (255, 200, 120)),
]
FONTS = {}


def run(cmd):
    subprocess.run([str(x) for x in cmd], check=True)


def media_duration(path):
    value = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "csv=p=0", str(path)
    ], text=True).strip()
    return float(value)


def load_state():
    if STATE_FILE.exists():
        try:
            state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            state = {}
    else:
        state = {}
    state.setdefault("n", 0)
    state.setdefault("refs", [])
    state.setdefault("songs", [])
    state.setdefault("titles", [])
    state.setdefault("scripts", [])
    return state


def save_state(state):
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def request_json(prompt):
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("Missing GEMINI_API_KEY")
    last_error = None
    for model in GEMINI_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        for attempt in range(2):
            try:
                response = requests.post(
                    url,
                    params={"key": api_key},
                    json={
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {
                            "responseMimeType": "application/json",
                            "temperature": 0.85,
                        },
                    },
                    timeout=90,
                )
                if response.ok:
                    payload = response.json()
                    text = payload["candidates"][0]["content"]["parts"][0]["text"]
                    parsed = json.loads(text)
                    if isinstance(parsed, list):
                        parsed = parsed[0]
                    if not isinstance(parsed, dict):
                        raise ValueError("Model response was not a JSON object")
                    print(f"Gemini content generated with {model}", flush=True)
                    return parsed
                last_error = f"{model}: HTTP {response.status_code}: {response.text[:500]}"
                if response.status_code not in {429, 500, 502, 503, 504}:
                    break
            except (requests.RequestException, KeyError, ValueError, json.JSONDecodeError) as exc:
                last_error = f"{model}: {exc}"
            if attempt == 0:
                time.sleep(8)
    groq_key = os.getenv("GROQ_API_KEY")
    if groq_key:
        try:
            response = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {groq_key}"},
                json={
                    "model": os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
                    "messages": [{"role": "user", "content": prompt}],
                    "response_format": {"type": "json_object"},
                },
                timeout=90,
            )
            response.raise_for_status()
            parsed = json.loads(response.json()["choices"][0]["message"]["content"])
            if not isinstance(parsed, dict):
                raise ValueError("Groq response was not a JSON object")
            print("Gemini unavailable; content generated with Groq fallback", flush=True)
            return parsed
        except Exception as exc:
            last_error = f"{last_error}; Groq fallback: {exc}"
    raise RuntimeError("All configured text-generation services failed: " + str(last_error))


def make_content(state, quote_mode=False):
    number = int(state["n"])
    lang = LANGS[number % len(LANGS)]
    theme = THEMES[number % len(THEMES)]
    kind = ["reflection", "prayer", "blessing"][number % 3]
    script = "natural Malayalam script" if lang.lower() == "malayalam" else "natural English"
    recent_titles = state.get("titles", [])[-100:]
    recent_scripts = state.get("scripts", [])[-50:]
    recent_refs = state.get("refs", [])[-50:]

    def normalized(value):
        return re.sub(r"\s+", "", str(value or "")).casefold()

    used_titles = {normalized(x) for x in recent_titles}
    used_scripts = {normalized(x) for x in recent_scripts}
    last_error = None
    for attempt in range(4):
        if quote_mode:
            prompt = f"""
You create ORIGINAL Christian life-inspiration quote Shorts for {CHANNEL}.
This is a separate daily quote series, NOT a Bible verse or Bible devotional series.
Write one fresh, memorable, practical Christian inspirational quote in {lang} ({script}).
Focus on real-life topics such as courage, self-respect, kindness, forgiveness, patience,
gratitude, family, relationships, hard work, overcoming fear, handling disappointment,
making wise choices, serving others, and finding hope through faith in God.
The message should sound like an original quote or a short life lesson, not a sermon,
not a prayer, not a Bible verse, and not a paraphrase of scripture.
STRICTLY DO NOT include Bible quotations, Bible references, chapter/verse numbers,
phrases such as "the Bible says", or scripture citations. The reference field MUST be empty.
Keep spoken text 25-40 words, natural when read aloud, emotionally engaging and relatable.
Every output must be genuinely new and must not repeat the titles, wording, or central idea below.
Previously used titles: {recent_titles[-40:]}
Previously used spoken messages (avoid repeating their ideas and wording): {recent_scripts[-20:]}
This is uniqueness attempt {attempt + 1}; choose a different life topic and fresh practical takeaway.
Do not copy songs, famous quotes, or copyrighted text. Do not promise guaranteed healing, wealth, or outcomes.
Return only JSON:
{{"title":"short, catchy original quote title in natural Malayalam script, max 55 characters",
"reference":"",
"spoken":"25-40 words in {lang}",
"hashtags":["five short Christian life/inspiration hashtags in Malayalam script, without #"],
"video_query":"two or three English words for an uplifting nature or everyday-life video"}}
"""
        else:
            prompt = f"""
You create original, gentle Christian devotional YouTube Shorts for {CHANNEL}.
Write one short {kind} about {theme} in {lang} ({script}).
Keep spoken text 40-55 words, natural when read aloud, warm and non-denominational.
Every output must be genuinely new. Do not reuse or lightly rewrite any title or spoken message below.
Previously used titles: {recent_titles[-40:]}
Previously used spoken messages (avoid repeating their ideas and wording): {recent_scripts[-20:]}
Avoid these recently used Bible references: {recent_refs}
This is uniqueness attempt {attempt + 1}; choose a fresh angle, wording, and practical takeaway.
Do not copy songs or copyrighted text. Scripture may be paraphrased; do not fabricate a Bible quotation.
No promises of guaranteed healing, wealth, or outcomes.
Return only JSON:
{{"title":"short title in natural Malayalam script, max 55 characters",
"reference":"accurate Bible reference or empty string",
"spoken":"40-55 words in {lang}",
"hashtags":["five short hashtags written in Malayalam script, without #"],
"video_query":"two or three English words for a nature video search"}}
"""
        content = request_json(prompt)
        for key in ("title", "spoken"):
            if not str(content.get(key, "")).strip():
                raise RuntimeError(f"Gemini returned no {key}")
        content["reference"] = "" if quote_mode else str(content.get("reference") or "")
        if not re.search(r"[\u0d00-\u0d7f]", str(content.get("spoken", ""))):
            raise RuntimeError("Malayalam-only check failed: devotional narration contains no Malayalam script.")
        if not re.search(r"[\u0d00-\u0d7f]", str(content.get("title", ""))):
            raise RuntimeError("Malayalam-only check failed: video title is not in Malayalam script.")
        if normalized(content["title"]) in used_titles or normalized(content["spoken"]) in used_scripts:
            last_error = "Generated title or narration duplicates previously published content."
            continue
        content["hashtags"] = [str(tag) for tag in (content.get("hashtags") or []) if re.search(r"[\u0d00-\u0d7f]", str(tag))][:5]
        if not content["hashtags"]:
            content["hashtags"] = (
                ["ക്രിസ്തീയപ്രചോദനം", "ജീവിതചിന്തകൾ", "വിശ്വാസം", "പ്രചോദനവാക്കുകൾ"]
                if quote_mode else
                ["ക്രിസ്തീയവിശ്വാസം", "പ്രാർത്ഥന", "ദൈവസ്നേഹം", "ബൈബിൾവചനം"]
            )
        content["video_query"] = content.get("video_query") or "nature sunrise"
        return lang, kind, content
    raise RuntimeError(last_error or "Could not generate unique devotional content after four attempts.")


def font(lang, size):
    key = (lang, size)
    if key not in FONTS:
        family = "Noto Sans Malayalam:style=Bold" if lang.lower() == "malayalam" else "Noto Sans:style=Bold"
        path = ""
        try:
            path = subprocess.check_output(["fc-match", "-f", "%{file}", family], text=True).strip()
        except Exception:
            pass
        if not path or not Path(path).exists():
            path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        try:
            FONTS[key] = ImageFont.truetype(path, size, layout_engine=ImageFont.Layout.RAQM)
        except Exception:
            FONTS[key] = ImageFont.load_default()
    return FONTS[key]


def make_gradient(size):
    width, height = size
    top, middle, bottom = random.choice(PALETTES)
    image = Image.new("RGB", size)
    draw = ImageDraw.Draw(image)
    for y in range(height):
        t = y / max(1, height - 1)
        if t < 0.6:
            a, b, p = top, middle, t / 0.6
        else:
            a, b, p = middle, bottom, (t - 0.6) / 0.4
        color = tuple(int(a[i] + (b[i] - a[i]) * p) for i in range(3))
        draw.line((0, y, width, y), fill=color)
    return image


def wrap_text(draw, text, selected_font, max_width):
    lines, current = [], ""
    for word in text.split():
        candidate = (current + " " + word).strip()
        if draw.textlength(candidate, font=selected_font) <= max_width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def draw_centered(image, text, lang, size, y_center, band=False):
    draw = ImageDraw.Draw(image, "RGBA")
    width, height = image.size
    selected_font = font(lang, size)
    lines = wrap_text(draw, text, selected_font, int(width * 0.84))
    line_height = int(size * 1.48)
    y = int(height * y_center) - line_height * len(lines) // 2
    if band:
        draw.rounded_rectangle(
            (int(width * 0.055), y - 24, int(width * 0.945), y + line_height * len(lines) + 12),
            radius=32, fill=(0, 0, 0, 145),
        )
    for line in lines:
        box = draw.textbbox((0, 0), line, font=selected_font)
        x = (width - (box[2] - box[0])) // 2
        draw.text((x + 3, y + 3), line, font=selected_font, fill=(0, 0, 0, 230))
        draw.text((x, y), line, font=selected_font, fill=(255, 248, 230, 255))
        y += line_height


def render_caption(text, lang, reference, path):
    image = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    if reference:
        draw_centered(image, reference, "Malayalam", 42, 0.16)
    draw_centered(image, text, lang, 60, 0.53, band=True)
    draw_centered(image, CHANNEL, "Malayalam", 35, 0.93)
    image.save(path)


def get_background(query, output_path):
    api_key = os.getenv("PIXABAY_API_KEY")
    if not api_key:
        print("PIXABAY_API_KEY missing; using generated gradient background.", flush=True)
        return None
    queries = [query, "nature sunrise"]
    for search in queries:
        try:
            response = requests.get(
                "https://pixabay.com/api/videos/",
                params={"key": api_key, "q": search, "per_page": 30, "safesearch": "true"},
                timeout=35,
            )
            response.raise_for_status()
            hits = [hit for hit in response.json().get("hits", []) if hit.get("duration", 0) >= 8]
            random.shuffle(hits)
            for hit in hits[:4]:
                videos = hit.get("videos", {})
                video = videos.get("medium") or videos.get("small")
                if not video or not video.get("url"):
                    continue
                media = requests.get(video["url"], timeout=120)
                media.raise_for_status()
                output_path.write_bytes(media.content)
                print(f"Using Pixabay video background for query: {search}", flush=True)
                return output_path
        except Exception as exc:
            print(f"Pixabay background fallback for '{search}': {exc}", flush=True)
    return None


async def make_voice(text, voice, output_path, rate="-3%", pitch="+1Hz"):
    import edge_tts
    await edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(str(output_path))



def make_indicf5_voice(text, output_path):
    """Generate Malayalam narration using the approved private IndicF5 voice reference."""
    import base64
    import tempfile
    import numpy as np
    import soundfile as sf

    encoded = "".join(os.getenv("VOICE_REFERENCE_BASE64", "").split())
    reference_text = os.getenv("VOICE_REFERENCE_TEXT", "").strip()
    hf_token = os.getenv("HF_TOKEN", "").strip()
    if not encoded or not reference_text or not hf_token:
        raise RuntimeError(
            "IndicF5 voice requires VOICE_REFERENCE_BASE64, VOICE_REFERENCE_TEXT, and HF_TOKEN."
        )

    encoded += "=" * (-len(encoded) % 4)
    try:
        raw = base64.b64decode(encoded, validate=True)
    except Exception as exc:
        raise RuntimeError("VOICE_REFERENCE_BASE64 is not valid base64.") from exc
    if not raw.startswith(b"OggS"):
        raise RuntimeError("Expected the private OGG voice reference (OggS header).")

    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "reference.ogg"
        reference_wav = Path(tmp) / "reference.wav"
        source.write_bytes(raw)
        run([
            "ffmpeg", "-y", "-v", "error", "-i", str(source),
            "-ac", "1", "-ar", "24000", "-af", "dynaudnorm",
            "-c:a", "pcm_s16le", str(reference_wav),
        ])

        from huggingface_hub import login
        login(token=hf_token, add_to_git_credential=False)
        from transformers import AutoModel
        model = AutoModel.from_pretrained(
            "ai4bharat/IndicF5",
            revision="fb652a96e508091045890dae5bb99fe511facbcf",
            trust_remote_code=True,
        )
        generated = np.asarray(
            model(text, ref_audio_path=str(reference_wav), ref_text=reference_text)
        )
        if generated.size == 0:
            raise RuntimeError("IndicF5 returned empty narration audio.")
        if generated.dtype == np.int16:
            generated = generated.astype(np.float32) / 32768.0
        else:
            generated = generated.astype(np.float32)
        generated = np.nan_to_num(generated)
        wav_path = Path(tmp) / "narration.wav"
        sf.write(str(wav_path), generated, samplerate=24000)
        run([
            "ffmpeg", "-y", "-v", "error", "-i", str(wav_path),
            "-codec:a", "libmp3lame", "-b:a", "128k", str(output_path),
        ])
    print("Malayalam narration generated with approved IndicF5 voice.", flush=True)


def run_voice_preview():
    sample = (
        "പ്രിയപ്പെട്ടവരേ, ജീവിതത്തിലെ ഓരോ നിമിഷത്തിലും ദൈവത്തിന്റെ സ്നേഹം നമ്മോടൊപ്പമുണ്ട്. "
        "നമ്മുടെ ആശങ്കകളും ഭാരങ്ങളും അവന്റെ കരങ്ങളിൽ ഏൽപ്പിക്കാം. "
        "അവൻ നൽകുന്ന സമാധാനം നമ്മുടെ ഹൃദയങ്ങളെ നിറയ്ക്കട്ടെ. "
        "ഇന്നത്തെ ദിവസം വിശ്വാസത്തോടെയും പ്രത്യാശയോടെയും മുന്നോട്ട് പോകാം. "
        "കർത്താവ് നിങ്ങളെ അനുഗ്രഹിക്കട്ടെ."
    )
    output = ROOT / "christian_melody_hub_indicf5_voice_preview.mp3"
    make_indicf5_voice(sample, output)
    print(f"IndicF5 cloned Malayalam voice preview generated: {output}", flush=True)


def make_music(seconds, output_path):
    ASSETS_MUSIC.mkdir(parents=True, exist_ok=True)
    available = glob.glob(str(ASSETS_MUSIC / "*.mp3"))
    fade = f"afade=t=in:d=2,afade=t=out:st={max(0, seconds - 2):.2f}:d=2"
    if available:
        track = random.choice(available)
        run([
            "ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", track,
            "-t", f"{seconds:.2f}", "-af", fade, "-b:a", "192k", output_path,
        ])
        print(f"Using background track: {Path(track).name}", flush=True)
    else:
        # A quiet synthesized ambient bed; this is not a generated song or melody.
        cmd = ["ffmpeg", "-y", "-loglevel", "error"]
        for frequency in (130.81, 196.0, 261.63, 329.63):
            cmd += ["-f", "lavfi", "-t", f"{seconds:.2f}", "-i", f"sine=frequency={frequency}:sample_rate=44100"]
        cmd += [
            "-filter_complex",
            "[0:a][1:a][2:a][3:a]amix=inputs=4:normalize=0,volume=0.10,"
            "aecho=0.8:0.65:90|180:0.24|0.14,tremolo=f=0.18:d=0.18,lowpass=f=1600,"
            + fade,
            "-c:a", "libmp3lame", "-b:a", "128k", output_path,
        ]
        run(cmd)
    return output_path


def build_short(content, lang, output_path):
    build_started = time.perf_counter()
    voice_path = WORK / "voice.mp3"
    voice_engine = os.getenv("VOICE_ENGINE", "indicf5").lower()
    print(f"Voice engine selected: {voice_engine}", flush=True)
    stage_started = time.perf_counter()
    if lang.lower() == "malayalam" and voice_engine == "indicf5":
        make_indicf5_voice(content["spoken"], voice_path)
    else:
        asyncio.run(make_voice(content["spoken"], VOICES[lang], voice_path))
    print(f"TIMING voice_generation_seconds={time.perf_counter() - stage_started:.1f}", flush=True)
    voice_seconds = media_duration(voice_path)
    total = voice_seconds + 2.0

    words = content["spoken"].split()
    chunk_size = 5 if lang.lower() == "malayalam" else 7
    chunks = [" ".join(words[i:i + chunk_size]) for i in range(0, len(words), chunk_size)]
    total_chars = max(1, sum(len(chunk) for chunk in chunks))
    segments = []
    cursor = 0.5
    for chunk in chunks:
        segment_seconds = voice_seconds * len(chunk) / total_chars
        segments.append((chunk, cursor, cursor + segment_seconds))
        cursor += segment_seconds
    if segments:
        segments[-1] = (segments[-1][0], segments[-1][1], total)

    stage_started = time.perf_counter()
    caption_paths = []
    for index, (chunk, _, _) in enumerate(segments):
        image_path = WORK / f"caption_{index}.png"
        render_caption(chunk, lang, content["reference"], image_path)
        caption_paths.append(image_path)
    print(f"TIMING caption_render_seconds={time.perf_counter() - stage_started:.1f}", flush=True)

    stage_started = time.perf_counter()
    music = make_music(total, WORK / "background_music.mp3")
    background = get_background(content.get("video_query", "nature sunrise"), WORK / "background.mp4")
    print(f"TIMING background_and_music_seconds={time.perf_counter() - stage_started:.1f}", flush=True)
    if background:
        inputs = ["-stream_loop", "-1", "-i", str(background)]
    else:
        background_image = WORK / "background.png"
        make_gradient((1080, 1920)).save(background_image)
        inputs = ["-loop", "1", "-framerate", "30", "-i", str(background_image)]

    cmd = ["ffmpeg", "-y", "-loglevel", "error", *inputs, "-i", str(voice_path), "-i", str(music)]
    for caption_path in caption_paths:
        cmd += ["-i", str(caption_path)]
    filters = (
        "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,fps=30,eq=brightness=-0.10,setsar=1[v0]"
    )
    for index, (_, start, end) in enumerate(segments):
        filters += f";[v{index}][{3 + index}:v]overlay=enable='between(t,{start:.2f},{end:.2f})'[v{index + 1}]"
    filters += (
        ";[1:a]adelay=500|500,volume=1.0[voice];"
        "[2:a]volume=0.30[music];"
        "[voice][music]amix=inputs=2:duration=longest:normalize=0[audio]"
    )
    render_preset = "ultrafast" if os.getenv("FAST_RENDER", "false").lower() == "true" else "veryfast"
    stage_started = time.perf_counter()
    cmd += [
        "-filter_complex", filters, "-map", f"[v{len(segments)}]", "-map", "[audio]",
        "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", render_preset,
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", str(output_path),
    ]
    run(cmd)
    print(f"TIMING ffmpeg_render_seconds={time.perf_counter() - stage_started:.1f}", flush=True)
    print(f"TIMING total_build_short_seconds={time.perf_counter() - build_started:.1f}", flush=True)
    return output_path, total


def get_youtube():
    required = [
        "GOOGLE_OAUTH_CLIENT_ID", "GOOGLE_OAUTH_CLIENT_SECRET",
        "CMH_YOUTUBE_REFRESH_TOKEN", "CMH_YOUTUBE_CHANNEL_ID",
    ]
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise RuntimeError("Missing YouTube credentials/settings: " + ", ".join(missing))

    credentials = Credentials(
        None,
        refresh_token=os.environ["CMH_YOUTUBE_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["GOOGLE_OAUTH_CLIENT_ID"],
        client_secret=os.environ["GOOGLE_OAUTH_CLIENT_SECRET"],
        scopes=[
            "https://www.googleapis.com/auth/youtube.upload",
            "https://www.googleapis.com/auth/youtube.readonly",
        ],
    )
    youtube = build("youtube", "v3", credentials=credentials)
    # Fail closed: never upload if OAuth is authorized for the wrong channel.
    channels = youtube.channels().list(part="id,snippet", mine=True).execute().get("items", [])
    actual_id = channels[0]["id"] if channels else None
    actual_title = channels[0].get("snippet", {}).get("title", "unknown") if channels else "no channel"
    expected_id = os.environ["CMH_YOUTUBE_CHANNEL_ID"]
    if actual_id != expected_id:
        raise RuntimeError(
            f"WRONG YOUTUBE CHANNEL - upload blocked. Authorized channel: "
            f"{actual_title} ({actual_id}); expected channel ID: {expected_id}. "
            "Create a new OAuth refresh token while selecting the Christian Melody Hub brand channel."
        )
    print(f"YouTube channel verified: {actual_title} ({actual_id})", flush=True)
    return youtube


def upload_video(path, title, description, tags, category="22", thumbnail=None):
    youtube = get_youtube()
    privacy = "public" if MODE == "live" else "unlisted"
    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:4900],
            "tags": tags[:15],
            "categoryId": category,
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
            "containsSyntheticMedia": True,
        },
    }
    uploaded = youtube.videos().insert(
        part="snippet,status",
        body=body,
        media_body=MediaFileUpload(str(path), mimetype="video/mp4", resumable=True, chunksize=8 * 1024 * 1024),
    ).execute()
    if thumbnail:
        try:
            youtube.thumbnails().set(
                videoId=uploaded["id"],
                media_body=MediaFileUpload(str(thumbnail), mimetype="image/jpeg"),
            ).execute()
        except Exception as exc:
            print("Thumbnail upload skipped:", exc, flush=True)
    print(f"UPLOAD SUCCESS ({privacy.upper()}): https://youtu.be/{uploaded['id']}", flush=True)
    return uploaded["id"]


def run_short(state):
    lang, kind, content = make_content(state)
    video_path = WORK / "devotional_short.mp4"
    build_short(content, lang, video_path)
    tags = [str(tag).strip("# ") for tag in content["hashtags"]]
    tags += ["ക്രിസ്തീയ ധ്യാനം", "ബൈബിൾ വചനം", "പ്രാർത്ഥന", "വിശ്വാസം", CHANNEL]
    hashtags = " ".join("#" + re.sub(r"\s+", "", str(tag).lstrip("#")) for tag in content["hashtags"][:4])
    description = (
        f'{content["title"]}\n\n{content["reference"]}\n\n{content["spoken"]}\n\n'
        f"യേശുക്രിസ്തുവിന്റെ സ്നേഹവും സമാധാനവും പങ്കുവയ്ക്കുന്ന ഒരു ചെറിയ ധ്യാനം.\n\n"
        f"{hashtags} #ChristianMelodyHub #Shorts"
    )
    video_id = upload_video(
        video_path, f'{content["title"]} #Shorts',
        description, tags, category="22",
    )
    state["refs"].append(content["reference"])
    state.setdefault("titles", []).append(content["title"])
    state.setdefault("scripts", []).append(content["spoken"])
    state["titles"] = state["titles"][-100:]
    state["scripts"] = state["scripts"][-50:]
    state["n"] += 1
    print(f"Devotional Short complete: {video_id}", flush=True)


def run_song(state):
    INBOX.mkdir(parents=True, exist_ok=True)
    DONE.mkdir(parents=True, exist_ok=True)
    audio_files = sorted(glob.glob(str(INBOX / "*.mp3")))
    if not audio_files:
        print("Song inbox is empty; skipping song upload.", flush=True)
        return
    mp3_path = Path(audio_files[0])
    lyrics_path = mp3_path.with_suffix(".txt")
    if not lyrics_path.exists():
        raise RuntimeError(f"Missing matching lyrics file: {lyrics_path.name}. Audio left in inbox.")
    raw_lines = lyrics_path.read_text(encoding="utf-8").strip().splitlines()
    title = raw_lines[0].strip() if raw_lines and raw_lines[0].strip() else mp3_path.stem.replace("-", " ").replace("_", " ").title()
    if not re.search(r"[\u0d00-\u0d7f]", title):
        raise RuntimeError("Malayalam-only check failed: song title must be in Malayalam script. Audio and lyrics left in inbox.")
    lyric_lines = [line.strip() for line in raw_lines[1:] if line.strip()]
    if not lyric_lines:
        raise RuntimeError("Lyrics file needs a title on line 1 and lyrics below it.")
    language_text = " ".join(lyric_lines)
    if not re.search(r"[\u0d00-\u0d7f]", language_text):
        raise RuntimeError("Malayalam-only check failed: song lyrics must contain Malayalam script. Audio and lyrics left in inbox.")
    lang = "Malayalam"
    total = media_duration(mp3_path)
    concat_dir = WORK / "song_frames"
    shutil.rmtree(concat_dir, ignore_errors=True)
    concat_dir.mkdir(parents=True)
    seconds_per_line = total / len(lyric_lines)
    manifest = []
    for index, line in enumerate(lyric_lines):
        frame = make_gradient((1920, 1080))
        draw_centered(frame, line, lang, 68, 0.46, band=True)
        draw_centered(frame, CHANNEL, "Malayalam", 34, 0.92)
        frame_path = concat_dir / f"{index:04}.jpg"
        frame.save(frame_path, quality=94)
        manifest += [f"file '{frame_path.resolve()}'", f"duration {seconds_per_line:.3f}"]
    manifest.append(f"file '{(concat_dir / f'{len(lyric_lines)-1:04}.jpg').resolve()}'")
    concat_file = concat_dir / "frames.txt"
    concat_file.write_text("\n".join(manifest), encoding="utf-8")
    video = WORK / "worship_song_lyric_video.mp4"
    run([
        "ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
        "-i", concat_file, "-i", mp3_path, "-vf", "fps=24,format=yuv420p",
        "-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac",
        "-b:a", "192k", "-shortest", video,
    ])
    thumbnail = WORK / "song_thumbnail.jpg"
    thumb = make_gradient((1280, 720))
    draw_centered(thumb, title, lang, 78, 0.48, band=True)
    draw_centered(thumb, CHANNEL, "Malayalam", 34, 0.90)
    thumb.save(thumbnail, quality=94)
    desc = (
        f"{title}\n\n" + "\n".join(lyric_lines)
        + "\n\nമലയാളം ക്രിസ്തീയ ആരാധനാഗാനം.\n"
        "#ക്രിസ്തീയഗാനം #ആരാധനാഗാനം #ChristianMelodyHub"
    )
    video_id = upload_video(
        video, f"{title} | {CHANNEL}",
        desc, ["ക്രിസ്തീയ ഗാനങ്ങൾ", "ആരാധനാഗാനങ്ങൾ", "സുവിശേഷഗാനങ്ങൾ", CHANNEL],
        category="10", thumbnail=thumbnail,
    )
    # Move the pair only after YouTube confirms the upload succeeded.
    shutil.move(str(mp3_path), str(DONE / mp3_path.name))
    shutil.move(str(lyrics_path), str(DONE / lyrics_path.name))
    state["songs"].append({"title": title, "video_id": video_id})
    print(f"Song upload and inbox cleanup complete: {video_id}", flush=True)


def run_quote_test():
    """Build a Malayalam quote Short with the existing private IndicF5 voice; never upload it."""
    content = {
        "title": "ദൈവം നിന്നെ മറന്നിട്ടില്ല",
        "reference": "",
        "spoken": (
            "നിന്റെ ജീവിതത്തിൽ എല്ലാം അവസാനിച്ചുവെന്ന് തോന്നുന്നുണ്ടോ? "
            "വിഷമിക്കേണ്ട… നിന്റെ കണ്ണുനീർ ദൈവം കാണുന്നുണ്ട്. "
            "നീ പറയാതെ പോയ പ്രാർത്ഥനകൾ പോലും അവന് അറിയാം. "
            "ഇന്ന് നിനക്ക് മറുപടി ലഭിച്ചില്ലെങ്കിലും പ്രതീക്ഷ കൈവിടരുത്. "
            "കാരണം, നിന്റെ ജീവിതത്തിൽ ദൈവത്തിന്റെ പ്രവർത്തനം അവസാനിച്ചിട്ടില്ല. "
            "വിശ്വസിക്കൂ… നല്ലൊരു നാളെ ദൈവം ഒരുക്കുന്നുണ്ട്."
        ),
        "video_query": "peaceful sunrise ocean light"
    }
    output = WORK / "christian_melody_hub_quote_test.mp4"
    build_short(content, "Malayalam", output)
    print(f"Quote test video ready (not uploaded): {output}", flush=True)


def run_quote_daily(state):
    """Generate a fresh Malayalam Christian quote Short and publish it."""
    lang, _, content = make_content(state, quote_mode=True)
    video_path = WORK / "christian_melody_hub_daily_quote.mp4"
    build_short(content, lang, video_path)
    hashtags = " ".join("#" + re.sub(r"\s+", "", str(tag).lstrip("#")) for tag in content["hashtags"][:4])
    description = (
        f'{content["title"]}\n\n{content["reference"]}\n\n{content["spoken"]}\n\n'
        "ജീവിതത്തിന് പ്രചോദനമാകുന്ന ഒരു ചെറിയ ക്രിസ്തീയ ചിന്ത. "
        "ഈ സന്ദേശം ഇഷ്ടമായെങ്കിൽ മറ്റുള്ളവരുമായി പങ്കുവയ്ക്കുക.\n\n"
        f"{hashtags} #ChristianMelodyHub #ChristianQuotes #Shorts"
    )
    tags = [str(tag).strip("# ") for tag in content["hashtags"]]
    tags += ["ക്രിസ്തീയ പ്രചോദനം", "ജീവിത ചിന്തകൾ", "വിശ്വാസം", "പ്രചോദന വാക്കുകൾ", CHANNEL]
    video_id = upload_video(
        video_path, f'{content["title"]} #Shorts',
        description, tags, category="22",
    )
    state["refs"].append(content["reference"])
    state.setdefault("titles", []).append(content["title"])
    state.setdefault("scripts", []).append(content["spoken"])
    state["titles"] = state["titles"][-100:]
    state["scripts"] = state["scripts"][-50:]
    state["n"] += 1
    print(f"Daily Christian quote Short published: https://youtu.be/{video_id}", flush=True)


def main():
    if JOB == "quote-test":
        run_quote_test()
        return
    if JOB == "voice-preview":
        run_voice_preview()
        return
    if JOB not in {"short", "song", "quote-daily"}:
        raise RuntimeError("JOB must be 'short', 'song', or 'voice-preview'")
    state = load_state()
    if JOB == "song":
        run_song(state)
    elif JOB == "quote-daily":
        run_quote_daily(state)
    else:
        run_short(state)
    save_state(state)


if __name__ == "__main__":
    main()
