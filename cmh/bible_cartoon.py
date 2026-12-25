"""Bible cartoon reels: HD 3D-cartoon style scenes with motion, Malayalam cloned-voice narration.

  python -u cmh/bible_cartoon.py                 # render only (video kept as a GitHub artifact)
  python -u cmh/bible_cartoon.py --upload public # render and upload

Each story is a list of scenes: an image prompt (English, for the picture) and the Malayalam narration.
Pictures come from Pollinations (FLUX), each scene gets its own slow camera move, scenes cross-fade,
the cloned voice reads every line and Malayalam captions follow the voice.
"""
import argparse, json, os, random, subprocess, sys, time, urllib.parse
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import weekly_content as wc  # Voice, caption(), outro(), youtube(): same voice and look as Morning Blessing

W, H, FPS = 1080, 1920, 30
WORK = Path("work_bible_cartoon"); WORK.mkdir(exist_ok=True)
STATE = HERE / "bible_cartoon_state.json"
STYLE = ("cute children's 3D cartoon movie still, kids animation film style, adorable round friendly characters with "
         "big sparkling eyes and gentle smiles, bright cheerful colors, soft warm lighting, clean simple background, "
         "highly detailed, ultra HD, vertical 9:16 composition, child-friendly biblical story, no text, no watermark, ")

STORIES = [
    {
        "id": "nativity",
        "title": "ഉണ്ണിയേശു ജനിച്ച കഥ | കുട്ടി ബൈബിൾ കഥകൾ | Kids Bible Story #Shorts",
        "label": "കുട്ടി ബൈബിൾ കഥകൾ",
        "reference": "ലൂക്കോസ് 1–2, മത്തായി 2",
        "scenes": [
            ("cute young Mary smiling in a small cozy house in Nazareth, a friendly glowing angel with soft white wings waving hello",
             "കൂട്ടുകാരേ, ഒരു ദിവസം നസറെത്തിൽ മറിയത്തിന്റെ അടുത്ത് ഒരു മാലാഖ വന്നു. നിനക്ക് ഒരു കുഞ്ഞുവാവ ജനിക്കും, അവന്റെ പേര് യേശു, എന്ന് മാലാഖ പറഞ്ഞു."),
            ("cute Joseph walking with a fluffy little donkey carrying Mary along a road toward a small town at sunset",
             "ജോസഫും മറിയവും ഒരു കുഞ്ഞിക്കഴുതയുമായി ബേത്‌ലഹേമിലേക്ക് ദൂരെ യാത്ര പോയി."),
            ("cute Joseph knocking at a busy little inn at night, a kind innkeeper pointing to a cozy stable, lanterns glowing",
             "അവിടെ എല്ലാ വീടുകളും നിറഞ്ഞിരുന്നു. അവർക്ക് ഒരു കാലിത്തൊഴുത്തിൽ ഇടം കിട്ടി."),
            ("cozy stable at night, cute Mary holding tiny baby Jesus wrapped in a soft cloth beside a wooden manger, smiling Joseph, cute sheep, cow and donkey watching, warm golden light",
             "ആ രാത്രി കുഞ്ഞുയേശു ജനിച്ചു. മറിയം വാവയെ തുണിയിൽ പൊതിഞ്ഞ് പുൽത്തൊട്ടിയിൽ കിടത്തി."),
            ("cute shepherd boys with fluffy sheep on a green hill at night, looking up surprised and happy at a friendly glowing angel in the starry sky",
             "വയലിൽ ആടുകളെ നോക്കിയിരുന്ന ഇടയന്മാർക്ക് മാലാഖ വന്ന് സന്തോഷവാർത്ത പറഞ്ഞു. പേടിക്കേണ്ട, രക്ഷകൻ ജനിച്ചിരിക്കുന്നു!"),
            ("many cute little angels singing happily in the night sky above a small town, golden sparkles and stars",
             "അപ്പോൾ ആകാശം നിറയെ മാലാഖമാർ വന്ന് പാട്ടുപാടി. ദൈവത്തിന് മഹത്വം, ഭൂമിയിൽ സമാധാനം!"),
            ("three cute wise men in colorful robes riding friendly camels, following a big bright star across the desert at night",
             "ദൂരെ നിന്ന് ജ്ഞാനികൾ ഒരു വലിയ നക്ഷത്രത്തെ നോക്കി യാത്ര ചെയ്ത് യേശുവിനെ കാണാൻ വന്നു."),
            ("three cute wise men kneeling and giving shiny gifts of gold, frankincense and myrrh to little Jesus on Mary's lap, everyone smiling, warm light",
             "അവർ യേശുവിന് പൊന്നും കുന്തുരുക്കവും മീറയും സമ്മാനമായി കൊടുത്തു. കൂട്ടുകാരേ, യേശു നമ്മളെ എല്ലാവരെയും സ്നേഹിക്കുന്നു. ആമേൻ എന്ന് കമന്റ് ചെയ്യൂ."),
        ],
    },
]


def run(cmd):
    subprocess.run([str(c) for c in cmd], check=True)


def duration(path):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                          "-of", "csv=p=0", str(path)]))


def fetch_picture(prompt, out):
    key = os.environ.get("POLLINATIONS_API_KEY", "").strip()
    headers = {"Authorization": "Bearer " + key} if key else {}
    url = "https://image.pollinations.ai/prompt/" + urllib.parse.quote(STYLE + prompt)
    for attempt in range(1, 5):
        try:
            r = requests.get(url, params={"width": 1080, "height": 1920, "seed": random.randint(1, 10**7),
                                          "nologo": "true", "model": "flux", "enhance": "true"},
                             headers=headers, timeout=240)
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("image"):
                im = Image.open(BytesIO(r.content)).convert("RGB")
                if im.width >= 700:
                    s = max(W / im.width, H / im.height)
                    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
                    l, t = (im.width - W) // 2, (im.height - H) // 2
                    im.crop((l, t, l + W, t + H)).save(out, quality=95)
                    return out
            print(f"Picture attempt {attempt}: HTTP {r.status_code}", flush=True)
        except Exception as exc:
            print(f"Picture attempt {attempt} failed: {exc}", flush=True)
        time.sleep(10 * attempt)
    raise RuntimeError("Could not generate the scene picture: " + prompt[:60])


def scene_clip(img, seconds, index, out):
    """Slow camera move over a 2x-scaled picture: alternate push-in, pull-out and pans."""
    frames = int(seconds * FPS)
    moves = [
        ("1.0+0.12*on/{f}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
        ("1.12-0.10*on/{f}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
        ("1.10", "(iw-iw/zoom)*on/{f}", "ih/2-(ih/zoom/2)"),
        ("1.10", "(iw-iw/zoom)*(1-on/{f})", "ih/2-(ih/zoom/2)"),
    ]
    z, x, y = (m.format(f=frames) for m in moves[index % len(moves)])
    vf = (f"scale={W*2}:{H*2},zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={W}x{H}:fps={FPS},"
          f"eq=saturation=1.08:contrast=1.03,setsar=1")
    run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", img, "-vf", vf, "-frames:v", frames,
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", out])


def story_voice(speed):
    """The same cloned voice, generated at a slower storytelling pace (not stretched afterwards)."""
    import inspect
    wc.NFE = int(os.getenv("CARTOON_NFE", "32"))        # finer quality than the daily Shorts
    voice = wc.Voice()
    g = inspect.unwrap(type(voice.model).forward).__globals__
    inner = g["infer_process"]
    def slower(*args, **kwargs):
        kwargs["speed"] = speed
        return inner(*args, **kwargs)
    g["infer_process"] = slower
    return voice


def say(voice, text, wav):
    import numpy as np, soundfile as sf
    a = np.asarray(voice.model(text, ref_audio_path=str(voice.ref), ref_text=voice.ref_text))
    a = (a.astype(np.float32) / 32768.0 if a.dtype == np.int16 else a.astype(np.float32)).flatten()
    loud = np.where(np.abs(a) > 0.02 * np.abs(a).max())[0]      # trim silent edges
    a = a[max(0, loud[0] - 1200): loud[-1] + 2400]
    a = a * min(0.1 / (np.sqrt(np.mean(a ** 2)) + 1e-9), 0.95 / np.abs(a).max())   # even loudness
    sf.write(str(wav), a, 24000)
    return len(a) / 24000


def build(story):
    """Animated cartoon: the cloned voice tells the story and the whole timeline follows the voice."""
    import cartoon_nativity as cn
    speed = float(os.getenv("CARTOON_VOICE_SPEED", "0.72"))
    voice = story_voice(speed)
    lengths, files = [], []
    for i, (_, phrases, _) in enumerate(cn.STORY):
        row = []
        for k, text in enumerate(phrases):
            wav = WORK / f"voice_{i}_{k}.wav"; d = say(voice, text, wav)
            if d < 0.8:
                raise RuntimeError(f"Voice came out empty for: {text}")
            letters = sum(1 for ch in text if "\u0d05" <= ch <= "\u0d39" or "\u0d7a" <= ch <= "\u0d7f")
            print(f"Scene {i+1}.{k+1}: {d:.1f}s, {letters / d:.1f} letters/s", flush=True)
            row.append(d); files.append((i, k, wav))
        lengths.append(row)
    cn.set_voice(lengths)
    cmd, mix = ["ffmpeg", "-y", "-loglevel", "error"], ""
    for j, (i, k, wav) in enumerate(files):
        ms = int((cn.STARTS[i] + cn.TIMES[i][k][0]) * 1000)
        cmd += ["-i", wav]; mix += f"[{j}:a]aresample=44100,adelay={ms}[a{j}];"
    narr = WORK / "narration.wav"
    mix += "".join(f"[a{j}]" for j in range(len(files))) + f"amix=inputs={len(files)}:normalize=0,apad[out]"
    run(cmd + ["-filter_complex", mix, "-map", "[out]", "-t", f"{cn.DUR:.2f}", narr])
    music = WORK / "music.wav"; cn.music(str(music))
    out = WORK / "bible_cartoon.mp4"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{cn.W}x{cn.H}",
           "-r", str(cn.FPS), "-i", "-", "-i", str(narr), "-i", str(music), "-filter_complex",
           "[2:a]volume=0.35[m];[1:a][m]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-15:TP=-1.5[a]",
           "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-ar", "44100", "-b:a", "160k", "-t", f"{cn.DUR:.2f}", str(out)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for k in range(int(cn.DUR * cn.FPS)):
        p.stdin.write(cn.frame_at(k / cn.FPS).tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError("ffmpeg failed while encoding the cartoon")
    print(f"VIDEO READY: {out} ({cn.DUR:.1f}s)", flush=True)
    return out


def upload(story, video, privacy):
    yt = wc.youtube()
    desc = (f"{story['title']}\n\nബൈബിൾ ഭാഗം: {story['reference']}\n\n"
            "Original Malayalam Bible cartoon. Narration and artwork are AI-assisted.\n"
            "#Shorts #BibleStory #MalayalamChristian #ChristianMelodyHub")
    body = {"snippet": {"title": story["title"][:100], "description": desc, "categoryId": "22",
                        "tags": ["Kids Bible Story", "കുട്ടി ബൈബിൾ കഥകൾ", "Malayalam Bible Story", "Bible Cartoon", "Christian Melody Hub", "Shorts"]},
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True}}
    from googleapiclient.http import MediaFileUpload
    for attempt in range(1, 4):
        try:
            res = yt.videos().insert(part="snippet,status", body=body, media_body=MediaFileUpload(
                str(video), mimetype="video/mp4", resumable=True, chunksize=8 * 1024 * 1024)).execute(num_retries=3)
            break
        except (BrokenPipeError, ConnectionError, OSError) as exc:
            print(f"Upload connection problem (attempt {attempt}/3): {exc}", flush=True)
            if attempt == 3: raise
            time.sleep(20 * attempt); yt = wc.youtube()
    print(f"UPLOADED {privacy.upper()}: https://youtu.be/{res['id']}", flush=True)
    return res["id"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--upload", choices=["no", "unlisted", "public"], default="no")
    args = ap.parse_args()
    state = json.loads(STATE.read_text()) if STATE.exists() else {"done": []}
    story = next((s for s in STORIES if s["id"] not in state["done"]), None)
    if story is None:
        print("All Bible cartoon stories are already uploaded; add a new one to STORIES.")
        return
    video = build(story)
    if args.upload != "no":
        upload(story, video, args.upload)
        state["done"].append(story["id"])
        STATE.write_text(json.dumps(state, indent=2) + "\n")


if __name__ == "__main__":
    main()
