import os, re, json, glob, time, random, asyncio, subprocess, urllib.parse, base64, shutil
from io import BytesIO
from pathlib import Path
import requests
from PIL import Image, ImageDraw, ImageFont
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build as yt_build
from googleapiclient.http import MediaFileUpload

CH = "Christian Melody Hub"
ROOT = Path(__file__).parent
WORK = Path("work_story"); shutil.rmtree(WORK, ignore_errors=True); WORK.mkdir()
STATE = ROOT / "chapter_state.json"
MODE = os.environ.get("MODE", "test")
ENGINE = os.environ.get("VOICE_ENGINE", "edge")
VOICE_ML = os.environ.get("VOICE_ML", "ml-IN-SobhanaNeural")
KIDS = os.environ.get("MADE_FOR_KIDS", "false").lower() == "true"
REQUIRE_CLONE = os.environ.get("REQUIRE_CLONE", "1") == "1"
REV = os.environ.get("INDICF5_REV", "fb652a96e508091045890dae5bb99fe511facbcf")
MODELS = os.environ.get("GEMINI_MODELS", "gemini-2.5-flash,gemini-3.5-flash-lite,gemini-3.8-flash").split(",")
W, H = 1920, 1080
STYLE = ("children's storybook illustration, soft watercolor, warm colors, biblical setting, ancient Middle East, "
         "gentle expressions, no text, no watermark, wide cinematic 16:9, ")
BIBLE_BOOKS = [
    ("Genesis", 50), ("Exodus", 40), ("Leviticus", 27), ("Numbers", 36), ("Deuteronomy", 34),
    ("Joshua", 24), ("Judges", 21), ("Ruth", 4), ("1 Samuel", 31), ("2 Samuel", 24),
    ("1 Kings", 22), ("2 Kings", 25), ("1 Chronicles", 29), ("2 Chronicles", 36), ("Ezra", 10),
    ("Nehemiah", 13), ("Esther", 10), ("Job", 42), ("Psalms", 150), ("Proverbs", 31),
    ("Ecclesiastes", 12), ("Song of Solomon", 8), ("Isaiah", 66), ("Jeremiah", 52),
    ("Lamentations", 5), ("Ezekiel", 48), ("Daniel", 12), ("Hosea", 14), ("Joel", 3),
    ("Amos", 9), ("Obadiah", 1), ("Jonah", 4), ("Micah", 7), ("Nahum", 3),
    ("Habakkuk", 3), ("Zephaniah", 3), ("Haggai", 2), ("Zechariah", 14), ("Malachi", 4),
    ("Matthew", 28), ("Mark", 16), ("Luke", 24), ("John", 21), ("Acts", 28),
    ("Romans", 16), ("1 Corinthians", 16), ("2 Corinthians", 13), ("Galatians", 6),
    ("Ephesians", 6), ("Philippians", 4), ("Colossians", 4), ("1 Thessalonians", 5),
    ("2 Thessalonians", 3), ("1 Timothy", 6), ("2 Timothy", 4), ("Titus", 3), ("Philemon", 1),
    ("Hebrews", 13), ("James", 5), ("1 Peter", 5), ("2 Peter", 3), ("1 John", 5),
    ("2 John", 1), ("3 John", 1), ("Jude", 1), ("Revelation", 22),
]
TOTAL_CHAPTERS = sum(chapters for _, chapters in BIBLE_BOOKS)

def chapter_at(index):
    if index < 0 or index >= TOTAL_CHAPTERS:
        return None
    for book, count in BIBLE_BOOKS:
        if index < count:
            return book, index + 1
        index -= count
    return None


def sh(cmd):
    subprocess.run([str(c) for c in cmd], check=True)

def duration(p):
    return float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)]))

def load():
    st = json.loads(STATE.read_text()) if STATE.exists() else {}
    st.setdefault("i", 0); st.setdefault("titles", [])
    return st

# ---------- script ----------
def llm(prompt):
    key = os.environ.get("GEMINI_API_KEY")
    for m in MODELS:
        for _ in range(2):
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{m.strip()}:generateContent",
                    params={"key": key},
                    json={"contents": [{"parts": [{"text": prompt}]}],
                          "generationConfig": {"responseMimeType": "application/json", "temperature": 0.9}},
                    timeout=120)
                if r.status_code == 200:
                    d = json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
                    return d[0] if isinstance(d, list) else d
                print("Gemini", m, r.status_code)
            except Exception as e:
                print("Gemini", m, "error:", e)
            time.sleep(8)
    gk = os.environ.get("GROQ_API_KEY")
    if gk:
        groq_model = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
        for attempt in range(1, 4):
            try:
                r = requests.post("https://api.groq.com/openai/v1/chat/completions",
                                  headers={"Authorization": f"Bearer {gk}"},
                                  json={"model": groq_model,
                                        "messages": [{"role": "user", "content": prompt}],
                                        "response_format": {"type": "json_object"}}, timeout=120)
                if r.status_code != 200:
                    print("Groq", groq_model, r.status_code, r.text[:500], flush=True)
                    if r.status_code not in (408, 429, 500, 502, 503, 504):
                        break
                    if attempt < 3:
                        time.sleep(5 * attempt)
                        continue
                    break
                return json.loads(r.json()["choices"][0]["message"]["content"])
            except Exception as e:
                print("Groq attempt %d/3 error:" % attempt, e, flush=True)
                if attempt < 3:
                    time.sleep(5 * attempt)
    raise SystemExit("All text models failed, try again later")

def make_story(book, chapter, episode):
    reference = f"{book} {chapter}"
    for _ in range(3):
        c = llm(f"""You are a careful Bible storyteller creating a chapter-by-chapter Malayalam series for {CH}.
This is episode {episode:04d} of a complete 66-book Bible journey.
Exact passage to cover: {reference} ONLY. Do not retell a neighboring chapter or combine chapters.
Explain the entire chapter faithfully, in your own words, in natural, simple Malayalam script that a beginner, child, or adult can understand.
Be detailed but clear. Cover the chapter's important events, people, teachings, commands, promises, warnings, prayers, and changes in the passage. For poetry, wisdom, prophecy, genealogies, laws, or letters, explain the structure and meaning in plain language rather than inventing a dramatic story.
Do not skip difficult or less familiar parts; explain names, customs, and context briefly when needed. Distinguish what the text says from explanation. Do not add events, dialogue, motives, or doctrine that are not supported by this chapter. If a chapter is mainly a list or law, make it understandable and explain why its parts matter.
Do not copy any published Bible translation.
Return valid JSON only with: title_en (clear English title, max 60 characters), title_ml (natural Malayalam title, max 55 characters), reference (exactly "{reference}"), summary (2-3 clear English sentences), lesson (2-3 simple Malayalam sentences), scenes (exactly 7 objects, each with narration and image), hashtags (4 relevant words without #).
Each scene narration must be approximately 45-60 Malayalam words, substantial and explanatory. Across the seven scenes, cover the chapter from beginning to end in the correct order, without repeating points to fill space. Scene 1 introduces the chapter and context; scene 7 gives a faithful takeaway and transition where appropriate.
Each image is an English visual description for a respectful, family-friendly biblical illustration, no text, no watermark, no close-up faces. For non-narrative chapters, use meaningful symbolic or contextual visuals.""")
        sc = c.get("scenes", [])
        if len(sc) == 7 and all(
            len(str(scene.get("narration", "")).split()) >= 25
            and re.search(r"[\u0d00-\u0d7f]", str(scene.get("narration", "")))
            and str(scene.get("image", "")).strip()
            for scene in sc
        ) and c.get("title_en") and c.get("title_ml") and re.search(r"[\u0d00-\u0d7f]", c["title_ml"]):
            c["scenes"] = sc[:7]
            c["reference"] = reference
            return c
        print("Chapter output was incomplete or too brief; retrying")
    raise SystemExit(f"Could not create a complete explanation for {reference}. Nothing uploaded.")


# ---------- images ----------
def cover(im, size):
    w, h = size; r = max(w / im.width, h / im.height)
    im = im.resize((int(im.width * r) + 1, int(im.height * r) + 1))
    l, t = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((l, t, l + w, t + h))

def fetch_image(prompt, out):
    data = None
    for attempt in range(3):
        try:
            url = "https://image.pollinations.ai/prompt/" + urllib.parse.quote(STYLE + prompt)
            headers = {}
            if os.environ.get("POLLINATIONS_API_KEY"):
                headers["Authorization"] = "Bearer " + os.environ["POLLINATIONS_API_KEY"]
            r = requests.get(url, params={"width": W, "height": H, "seed": random.randint(1, 10**6),
                                          "nologo": "true", "model": "flux"}, headers=headers, timeout=180)
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("image"):
                data = r.content; break
            print("Pollinations", r.status_code, flush=True)
            if r.status_code in (401, 402, 403):
                print("Pollinations access unavailable; switching to Pixabay fallback.", flush=True)
                break
        except Exception as e:
            print("Pollinations error:", e)
        time.sleep(6 * (attempt + 1))
    if data is None and os.environ.get("PIXABAY_API_KEY"):
        try:
            j = requests.get("https://pixabay.com/api/", params={
                "key": os.environ["PIXABAY_API_KEY"], "q": "bible landscape sunrise", "image_type": "photo",
                "orientation": "horizontal", "per_page": 20, "safesearch": "true"}, timeout=30).json()
            if j.get("hits"):
                data = requests.get(random.choice(j["hits"])["largeImageURL"], timeout=60).content
        except Exception as e:
            print("Pixabay error:", e)
    if data:
        try:
            cover(Image.open(BytesIO(data)).convert("RGB"), (W, H)).save(out)
            return out
        except Exception as e:
            print("Image decode error:", e)
    img = Image.new("RGB", (W, H)); d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H; d.line([(0, y), (W, y)], fill=(int(30 + 200 * t), int(35 + 110 * t), int(80 + 10 * t)))
    img.save(out)
    return out

# ---------- text overlay ----------
_F = {}
def font(lang, size):
    k = (lang, size)
    if k not in _F:
        fam = "Noto Sans Malayalam" if lang == "Malayalam" else "Noto Sans"
        path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        try:
            p = subprocess.check_output(["fc-match", "-f", "%{file}", f"{fam}:bold"], text=True).strip()
            if p and Path(p).exists():
                path = p
        except Exception:
            pass
        try:
            _F[k] = ImageFont.truetype(path, size, layout_engine=ImageFont.Layout.RAQM)
        except Exception:
            _F[k] = ImageFont.load_default()
    return _F[k]

def wrap(d, text, f, maxw):
    out, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= maxw or not cur:
            cur = t
        else:
            out.append(cur); cur = w
    return out + [cur]

def caption_png(text, path):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    for y in range(780, H):
        d.line([(0, y), (W, y)], fill=(0, 0, 0, int(190 * (y - 780) / (H - 780))))
    f = font("Malayalam", 54); lines = wrap(d, text, f, 1600); y = 900 - 30 * (len(lines) - 1)
    for ln in lines:
        w = d.textlength(ln, font=f)
        d.text(((W - w) // 2, y), ln, font=f, fill=(255, 255, 255, 255), stroke_width=4, stroke_fill=(0, 0, 0, 255))
        y += 78
    img.save(path)

def thumbnail(img_path, title_ml, out):
    im = Image.open(img_path).convert("RGB").resize((1280, 720)); d = ImageDraw.Draw(im, "RGBA")
    for y in range(380, 720):
        d.line([(0, y), (1280, y)], fill=(0, 0, 0, int(210 * (y - 380) / 340)))
    # Shrink the title until it fits in at most 3 lines above the channel name (no text cut off).
    for size in (92, 84, 76, 68, 60, 54):
        f = font("Malayalam", size); lines = wrap(d, title_ml, f, 1180); step = int(size * 1.22)
        if len(lines) <= 2 or (len(lines) <= 3 and size <= 76):
            break
    lines = lines[:3]
    y = 640 - step * len(lines)
    for ln in lines:
        w = d.textlength(ln, font=f)
        d.text(((1280 - w) // 2, y), ln, font=f, fill=(255, 248, 230), stroke_width=6, stroke_fill=(0, 0, 0))
        y += step
    f2 = font("English", 40); w = d.textlength(CH, font=f2)
    d.text(((1280 - w) // 2, 660), CH, font=f2, fill=(255, 226, 160), stroke_width=3, stroke_fill=(0, 0, 0))
    im.save(out, quality=90)

# ---------- voice ----------
async def _tts(text, voice, out):
    import edge_tts
    await edge_tts.Communicate(text, voice, rate="-12%").save(out)

class Narrator:
    def __init__(self):
        self.use_clone = ENGINE == "indicf5"; self.model = None
        if self.use_clone:
            try:
                self._load()
            except Exception as e:
                if REQUIRE_CLONE:
                    raise SystemExit(f"Voice clone unavailable and no other voice is allowed. Nothing uploaded: {e}") from e
                print("Voice clone unavailable, using the standard voice:", e, flush=True)
                self.use_clone = False
        elif ENGINE == "edge":
            if REQUIRE_CLONE:
                raise SystemExit("Clone-only mode is enabled, but VOICE_ENGINE is not indicf5. Nothing uploaded.")
            print("Using Edge Malayalam neural voice because REQUIRE_CLONE=0.", flush=True)
        else:
            raise RuntimeError(f"Unsupported VOICE_ENGINE: {ENGINE}")

    def _load(self):
        from huggingface_hub import login
        from transformers import AutoModel
        raw = os.environ.get("VOICE_REFERENCE_BASE64", "") + os.environ.get("VOICE_REFERENCE_BASE64_2", "")
        b64 = "".join(raw.split()); b64 += "=" * (-len(b64) % 4)
        (WORK / "ref_src.bin").write_bytes(base64.b64decode(b64))
        self.ref = str(WORK / "ref.wav")
        sh(["ffmpeg", "-y", "-loglevel", "error", "-i", WORK / "ref_src.bin", "-ac", "1", "-ar", "24000",
            "-af", "dynaudnorm", self.ref])
        self.ref_text = os.environ.get("VOICE_REFERENCE_TEXT", "").strip()
        if not self.ref_text:
            raise RuntimeError("VOICE_REFERENCE_TEXT is empty")
        login(token=os.environ["HF_TOKEN"])
        self.model = AutoModel.from_pretrained("ai4bharat/IndicF5", trust_remote_code=True, revision=REV)

        # IndicF5 defaults to 32 denoising steps. Allow a controlled lower-step
        # test while keeping the same model, reference recording and transcript.
        import inspect
        forward = inspect.unwrap(type(self.model).forward)
        module_globals = forward.__globals__
        original_infer_process = module_globals.get("infer_process")
        if not callable(original_infer_process):
            raise RuntimeError("Could not locate IndicF5 infer_process; refusing to claim NFE tuning is active.")
        nfe_steps = int(os.environ.get("NFE_STEPS", "16"))
        if nfe_steps < 1:
            raise ValueError("NFE_STEPS must be a positive integer")

        def tuned_infer_process(*args, **kwargs):
            kwargs["nfe_step"] = nfe_steps
            return original_infer_process(*args, **kwargs)

        module_globals["infer_process"] = tuned_infer_process
        print(f"IndicF5 inference steps set to {nfe_steps} (default is 32).", flush=True)

    def speak(self, text, out):
        if self.use_clone:
            try:
                import numpy as np, soundfile as sf
                a = self.model(text, ref_audio_path=self.ref, ref_text=self.ref_text)
                if getattr(a, "dtype", None) == np.int16:
                    a = a.astype(np.float32) / 32768.0
                sf.write(str(WORK / "tmp.wav"), np.array(a, dtype=np.float32).flatten(), 24000)
                sh(["ffmpeg", "-y", "-loglevel", "error", "-i", WORK / "tmp.wav", "-ac", "1", "-ar", "24000",
                    "-c:a", "pcm_s16le", out])
                d = duration(out)
                if 3 < d < 150:
                    return d
                raise RuntimeError(f"cloned audio length looked wrong ({d:.1f}s)")
            except Exception as e:
                if REQUIRE_CLONE:
                    raise SystemExit(f"Voice clone failed and no other voice is allowed. Nothing uploaded: {e}") from e
                print("Clone failed for this scene, using the standard voice:", e, flush=True)
        mp3 = WORK / "edge.mp3"
        asyncio.run(_tts(text, VOICE_ML, str(mp3)))
        sh(["ffmpeg", "-y", "-loglevel", "error", "-i", mp3, "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", out])
        return duration(out)

def make_music(total, out):
    fade = f"afade=t=in:d=3,afade=t=out:st={max(total - 3, 0):.2f}:d=3"
    tracks = glob.glob(str(ROOT / "assets/music/*.mp3"))
    if tracks:
        sh(["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", random.choice(tracks),
            "-t", f"{total:.2f}", "-af", fade, out])
        return out
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    for fr in (130.81, 196.0, 261.63, 329.63):
        cmd += ["-f", "lavfi", "-t", f"{total:.2f}", "-i", f"sine=frequency={fr}:sample_rate=44100"]
    cmd += ["-filter_complex", "[0:a][1:a][2:a][3:a]amix=inputs=4:normalize=0,volume=0.5,lowpass=f=1200,"
            "tremolo=f=0.2:d=0.5,aecho=0.8:0.8:700|1100:0.3|0.2," + fade, out]
    sh(cmd)
    return out

# ---------- video ----------
GAP = 0.8

def scene_clip(i, img, text, adur, out):
    dur = adur + GAP
    words = text.split(); chunks = [" ".join(words[j:j + 6]) for j in range(0, len(words), 6)]
    tot = sum(len(c) for c in chunks); t = 0.2; avail = adur - 0.2; segs = []
    for c in chunks:
        d = avail * len(c) / tot; segs.append((t, t + d, c)); t += d
    segs[-1] = (segs[-1][0], dur - 0.4, segs[-1][2])
    pngs = []
    for j, (a, b, c) in enumerate(segs):
        p = WORK / f"cap{i}_{j}.png"; caption_png(c, p); pngs.append(p)
    fr = int(dur * 25)
    z = "z='min(zoom+0.0006,1.15)'" if i % 2 == 0 else "z='if(eq(on,1),1.15,max(zoom-0.0006,1.0))'"
    fc = (f"[0:v]scale=2400:1350,zoompan={z}:d={fr}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
          f"s={W}x{H}:fps=25,setsar=1[v0]")
    for j, (a, b, c) in enumerate(segs):
        fc += f";[v{j}][{1 + j}:v]overlay=enable='between(t,{a:.2f},{b:.2f})'[v{j + 1}]"
    fc += f";[v{len(segs)}]fade=t=in:st=0:d=0.5,fade=t=out:st={dur - 0.5:.2f}:d=0.5[vout]"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", img]
    for p in pngs:
        cmd += ["-i", p]
    cmd += ["-filter_complex", fc, "-map", "[vout]", "-t", f"{dur:.2f}", "-c:v", "libx264", "-preset", "veryfast",
            "-pix_fmt", "yuv420p", "-r", "25", out]
    sh(cmd)

def assemble(scenes, auds, imgs, out):
    clips = []
    for i, (s, ad, im) in enumerate(zip(scenes, auds, imgs)):
        c = WORK / f"scene{i}.mp4"; scene_clip(i, im, s["narration"], ad[1], c); clips.append(c)
    (WORK / "v.txt").write_text("\n".join(f"file '{c.resolve()}'" for c in clips))
    sh(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", WORK / "v.txt", "-c", "copy",
        WORK / "video.mp4"])
    sh(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", str(GAP),
        "-c:a", "pcm_s16le", WORK / "gap.wav"])
    lines = []
    for ad in auds:
        lines += [f"file '{Path(ad[0]).resolve()}'", f"file '{(WORK / 'gap.wav').resolve()}'"]
    (WORK / "a.txt").write_text("\n".join(lines))
    sh(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", WORK / "a.txt", "-c", "copy",
        WORK / "narr.wav"])
    total = duration(WORK / "narr.wav") + 1
    music = make_music(total, str(WORK / "music.mp3"))
    sh(["ffmpeg", "-y", "-loglevel", "error", "-i", WORK / "video.mp4", "-i", WORK / "narr.wav", "-i", music,
        "-filter_complex", "[2:a]volume=0.14[m];[1:a][m]amix=inputs=2:duration=first:normalize=0[a]",
        "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", out])

# ---------- YouTube ----------
def youtube():
    c = Credentials(None, refresh_token=os.environ["CMH_YOUTUBE_REFRESH_TOKEN"],
                    token_uri="https://oauth2.googleapis.com/token",
                    client_id=os.environ["GOOGLE_OAUTH_CLIENT_ID"],
                    client_secret=os.environ["GOOGLE_OAUTH_CLIENT_SECRET"])
    yt = yt_build("youtube", "v3", credentials=c)
    want = os.environ["CMH_YOUTUBE_CHANNEL_ID"].strip()
    items = yt.channels().list(part="id,snippet", mine=True).execute().get("items", [])
    if want not in [i["id"] for i in items]:
        raise SystemExit("WRONG CHANNEL: token belongs to "
                         f"{[(i['id'], i['snippet']['title']) for i in items]}, expected {want}. Nothing uploaded.")
    return yt

def upload(yt, path, title, desc, tags, thumb):
    privacy = "public" if MODE == "live" else "unlisted"
    body = {"snippet": {"title": title[:100], "description": desc[:4900], "tags": tags[:15], "categoryId": "27"},
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": KIDS, "containsSyntheticMedia": True}}
    r = yt.videos().insert(part="snippet,status", body=body,
                           media_body=MediaFileUpload(str(path), resumable=True, chunksize=8 * 1024 * 1024)).execute(num_retries=5)
    try:
        yt.thumbnails().set(videoId=r["id"], media_body=MediaFileUpload(str(thumb))).execute()
    except Exception as e:
        print("Thumbnail skipped:", e)
    print("Uploaded:", f"https://youtu.be/{r['id']}", f"({privacy})")

def upload_retry(path, title, desc, tags, thumb):
    last_error = None
    for attempt in range(1, 4):
        try:
            print("Refreshing YouTube connection for upload attempt %d/3." % attempt, flush=True)
            fresh_yt = youtube()
            return upload(fresh_yt, path, title, desc, tags, thumb)
        except Exception as e:
            last_error = e
            print("Upload attempt %d/3 failed: %s: %s" % (attempt, type(e).__name__, e), flush=True)
            if attempt < 3:
                time.sleep(20)
    raise RuntimeError("Upload failed after 3 attempts. Video remains at %s: %s" % (path, last_error)) from last_error


def main():
    st = load()
    i = int(st.get("i", 0))
    selected = chapter_at(i)
    if selected is None:
        print("The complete 66-book Bible series is finished. No duplicate episode will be uploaded.")
        return
    book, chapter = selected
    episode = i + 1
    print(f"Episode {episode:04d}/{TOTAL_CHAPTERS}: {book} {chapter} | voice engine: {ENGINE}", flush=True)
    youtube()                                   # fail fast on a wrong channel before spending time rendering
    c = make_story(book, chapter, episode)
    if len(c.get("scenes", [])) != 7:
        raise RuntimeError("Chapter episode must contain exactly 7 validated scenes. Nothing uploaded.")
    imgs = [fetch_image(s["image"], WORK / f"img{k}.png") for k, s in enumerate(c["scenes"])]
    nar = Narrator(); auds = []
    for k, s in enumerate(c["scenes"]):
        wav = WORK / f"aud{k}.wav"; auds.append((wav, nar.speak(s["narration"], wav)))
        print(f"Scene {k + 1}/{len(c['scenes'])} voiced ({auds[-1][1]:.1f}s)")
    out = WORK / "story.mp4"
    assemble(c["scenes"], auds, imgs, out)
    th = WORK / "thumb.jpg"; thumbnail(imgs[0], c["title_ml"], th)
    tags = [t for t in c.get("hashtags", [])] + ["Bible stories", "Malayalam Bible explanation", "Christian", c["reference"], CH]
    hashtags = " ".join("#" + re.sub(r"\W", "", t) for t in c.get("hashtags", [])[:3]) + " #BibleChapter #Malayalam #ChristianMelodyHub"
    desc = (f'Episode {episode:04d} of {TOTAL_CHAPTERS}\n{c["title_en"]}\n{c["reference"]}\n\n'
            f'{c["summary"]}\n\n{c.get("lesson", "")}\n\n'
            "A clear, chapter-by-chapter explanation in simple Malayalam. "
            "Retold in our own words. Narration and illustrations are AI-assisted.\n\n" + hashtags)
    upload_retry(out, f'Episode {episode:04d} | {c["reference"]} | {c["title_en"]}', desc, tags, th)
    st["series"] = "Complete 66-book Bible, chapter by chapter"
    st["i"] = i + 1
    st["last_reference"] = c["reference"]
    st["last_episode"] = episode
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()