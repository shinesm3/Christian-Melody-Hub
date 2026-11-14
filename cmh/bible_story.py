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
STATE = ROOT / "story_state.json"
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
STORIES = [
 "Creation of the world (Genesis 1-2)", "Adam and Eve in the garden (Genesis 2-3)", "Cain and Abel (Genesis 4)",
 "Noah and the ark (Genesis 6-9)", "The Tower of Babel (Genesis 11)", "God calls Abraham (Genesis 12)",
 "Abraham and Isaac (Genesis 22)", "Jacob and Esau (Genesis 25-33)", "Joseph and his coat of many colors (Genesis 37-45)",
 "Baby Moses (Exodus 2)", "Moses and the burning bush (Exodus 3-4)", "The ten plagues and the Passover (Exodus 7-12)",
 "Crossing the Red Sea (Exodus 14)", "Manna and water in the desert (Exodus 16-17)", "The Ten Commandments (Exodus 19-20)",
 "The walls of Jericho (Joshua 6)", "Gideon and the 300 men (Judges 6-7)", "Samson (Judges 13-16)", "Ruth and Naomi (Ruth 1-4)",
 "Hannah and little Samuel (1 Samuel 1-3)", "David is chosen as king (1 Samuel 16)", "David and Goliath (1 Samuel 17)",
 "David and Jonathan (1 Samuel 18-20)", "Solomon asks for wisdom (1 Kings 3)", "Elijah and the ravens (1 Kings 17)",
 "Elijah on Mount Carmel (1 Kings 18)", "Elisha and the widow's oil (2 Kings 4)", "Naaman is healed (2 Kings 5)",
 "Jonah and the big fish (Jonah 1-4)", "Daniel in the lions' den (Daniel 6)", "Shadrach, Meshach and Abednego (Daniel 3)",
 "Queen Esther (Esther 1-10)", "The birth of Jesus (Luke 2)", "The wise men (Matthew 2)", "The boy Jesus in the temple (Luke 2)",
 "The baptism of Jesus (Matthew 3)", "Jesus calls the first disciples (Luke 5)", "Jesus turns water into wine (John 2)",
 "Jesus calms the storm (Mark 4)", "Jesus feeds five thousand (John 6)", "Jesus walks on water (Matthew 14)",
 "The Good Samaritan (Luke 10)", "The lost sheep (Luke 15)", "The prodigal son (Luke 15)", "Zacchaeus (Luke 19)",
 "Blind Bartimaeus (Mark 10)", "Jairus' daughter (Mark 5)", "Lazarus (John 11)", "Palm Sunday (Matthew 21)",
 "The Last Supper (Luke 22)", "The crucifixion (Luke 23)", "The resurrection (Luke 24)", "The road to Emmaus (Luke 24)",
 "Pentecost (Acts 2)", "Paul's conversion (Acts 9)", "Peter's escape from prison (Acts 12)", "Paul and Silas in prison (Acts 16)"]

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
        try:
            r = requests.post("https://api.groq.com/openai/v1/chat/completions",
                              headers={"Authorization": f"Bearer {gk}"},
                              json={"model": os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile"),
                                    "messages": [{"role": "user", "content": prompt}],
                                    "response_format": {"type": "json_object"}}, timeout=120)
            r.raise_for_status()
            return json.loads(r.json()["choices"][0]["message"]["content"])
        except Exception as e:
            print("Groq error:", e)
    raise SystemExit("All text models failed, try again later")

def make_story(story, cycle):
    extra = "" if cycle == 1 else (f"This story was told before. Tell it again from a different character's point of view "
                                   f"and with a different lesson (round {cycle}).")
    for _ in range(3):
        c = llm(f"""You write Bible story videos for the YouTube channel {CH}, for families, in simple warm Malayalam (Malayalam script).
Story: {story}. {extra}
Retell it in your own words, faithful to the Bible, gentle and suitable for children. Do not copy any published Bible translation.
Return JSON: {{"title_en": "English title, max 60 characters", "title_ml": "Malayalam title, max 40 characters",
"reference": "Bible reference", "summary": "2 sentences in English", "lesson": "one sentence in Malayalam",
"scenes": [{{"narration": "30 to 40 words in Malayalam", "image": "English description of the picture, no text, no close-up faces"}}],
"hashtags": ["4 relevant words without #"]}}
Exactly 5 scenes. The first scene introduces the story and the last gives the lesson.""")
        sc = c.get("scenes", [])
        if len(sc) == 5 and all(
            len(str(scene.get("narration", "")).split()) >= 15
            and re.search(r"[\u0d00-\u0d7f]", str(scene.get("narration", "")))
            and str(scene.get("image", "")).strip()
            for scene in sc
        ) and c.get("title_en") and c.get("title_ml") and re.search(r"[\u0d00-\u0d7f]", c["title_ml"]):
            c["scenes"] = sc[:5]
            return c
        print("Story output was too thin, retrying")
    raise SystemExit("Could not write the story. Nothing uploaded.")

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
    f = font("Malayalam", 92); lines = wrap(d, title_ml, f, 1150); y = 560 - 55 * (len(lines) - 1)
    for ln in lines:
        w = d.textlength(ln, font=f)
        d.text(((1280 - w) // 2, y), ln, font=f, fill=(255, 248, 230), stroke_width=6, stroke_fill=(0, 0, 0))
        y += 112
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
    youtube()                                   # fail fast on a wrong channel before spending time rendering
    st = load(); i = st["i"]
    story = STORIES[i % len(STORIES)]; cycle = i // len(STORIES) + 1
    print("Story:", story, "| round", cycle, "| voice engine:", ENGINE)
    c = make_story(story, cycle)
    if len(c.get("scenes", [])) != 5:
        raise RuntimeError("Story must contain exactly 5 validated scenes. Nothing uploaded.")
    imgs = [fetch_image(s["image"], WORK / f"img{k}.png") for k, s in enumerate(c["scenes"])]
    nar = Narrator(); auds = []
    for k, s in enumerate(c["scenes"]):
        wav = WORK / f"aud{k}.wav"; auds.append((wav, nar.speak(s["narration"], wav)))
        print(f"Scene {k + 1}/{len(c['scenes'])} voiced ({auds[-1][1]:.1f}s)")
    out = WORK / "story.mp4"
    assemble(c["scenes"], auds, imgs, out)
    th = WORK / "thumb.jpg"; thumbnail(imgs[0], c["title_ml"], th)
    tags = [t for t in c.get("hashtags", [])] + ["Bible stories", "Malayalam Bible story", "Christian", c["reference"], CH]
    hashtags = " ".join("#" + re.sub(r"\W", "", t) for t in c.get("hashtags", [])[:3]) + " #BibleStory #Malayalam #ChristianMelodyHub"
    desc = (f'{c["title_en"]}\n{c["reference"]}\n\n{c["summary"]}\n\n{c.get("lesson", "")}\n\n'
            f"Retold in our own words. Narration and illustrations are AI-assisted.\n\n{hashtags}")
    upload_retry(out, f'{c["title_en"]} | Malayalam Bible Story | {c["title_ml"]}', desc, tags, th)
    st["titles"].append(c["title_en"]); st["i"] = i + 1
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()